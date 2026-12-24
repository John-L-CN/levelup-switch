#pragma once
// Pure C99 wire packer/parser for libnx's direct bsdRecvMMsg() service call.
//
// Reference: libnx services/bsd.c bsdRecvMMsg (MPL-2.0 / ISC-style libnx license,
// https://github.com/switchbrew/libnx) and socket.c _serializeMmsg/_deserializeMmsg
// (BSD-3-Clause newlib devoptab wrapper). Only the wire layout is reimplemented
// here so the receive loop can reuse one preallocated 4 KiB-aligned buffer with
// zero per-batch heap allocation, memset of whole pages, or payload copy-back.
//
// Wire layout (verified against libnx aarch64 disassembly):
//   byte 0: format marker 8
//   per message:
//     u32 nameLen, u8 name[nameLen]
//     u32 iovCount, repeated iovCount times: { u64 dataLen, u8 data[dataLen] }
//     u32 ctrlLen, u8 ctrl[ctrlLen]
//     u32 msgFlags, u32 msgLen
// On request (recv), name bytes and data bytes are reserved capacity only.

#include <stddef.h>
#include <stdint.h>
#include <string.h>

#ifdef __cplusplus
extern "C" {
#endif

#define RX_MMSG_MAX_VLEN 32u
#define RX_MMSG_NAME_CAP 128u
#define RX_MMSG_IOV_CAP 4096u
#define RX_MMSG_RECORD_FIXED 28u
#define RX_MMSG_SLOT_RESERVE (RX_MMSG_NAME_CAP + RX_MMSG_IOV_CAP + RX_MMSG_RECORD_FIXED)
#define RX_MMSG_WIRE_SIZE (((1u + RX_MMSG_MAX_VLEN * RX_MMSG_SLOT_RESERVE) + 4095u) & ~4095u)

struct rx_mmsg_view {
    const uint8_t *data;
    uint32_t len;
    const uint8_t *name;
    uint32_t nameLen;
    uint32_t flags;
    int32_t msgLen;
};

static inline uint32_t rx_mmsg_rd_u32(const uint8_t *p) {
    uint32_t v;
    memcpy(&v, p, sizeof(v));
    return v;
}

static inline uint64_t rx_mmsg_rd_u64(const uint8_t *p) {
    uint64_t v;
    memcpy(&v, p, sizeof(v));
    return v;
}

static inline void rx_mmsg_wr_u32(uint8_t *p, uint32_t v) {
    memcpy(p, &v, sizeof(v));
}

static inline void rx_mmsg_wr_u64(uint8_t *p, uint64_t v) {
    memcpy(p, &v, sizeof(v));
}

// Rebuild the fixed receive headers before every bsdRecvMMsg call so fields the
// server overwrote on the previous response cannot accumulate state.
// Returns 1 on success, 0 on invalid arguments.
static inline int rx_mmsg_pack_request(uint8_t *buf, size_t bufSize, unsigned vlen) {
    const size_t needed = 1u + (size_t)vlen * (size_t)RX_MMSG_SLOT_RESERVE;
    if (!buf || vlen == 0 || vlen > RX_MMSG_MAX_VLEN || bufSize < needed)
        return 0;
    size_t off = 1;
    buf[0] = 8;
    for (unsigned i = 0; i < vlen; ++i) {
        rx_mmsg_wr_u32(buf + off, RX_MMSG_NAME_CAP);
        off += 4u + RX_MMSG_NAME_CAP;
        rx_mmsg_wr_u32(buf + off, 1u); // one iovec per slot
        off += 4u;
        rx_mmsg_wr_u64(buf + off, RX_MMSG_IOV_CAP);
        off += 8u + RX_MMSG_IOV_CAP;
        rx_mmsg_wr_u32(buf + off, 0u); // msg_controllen = 0
        off += 4u;
        rx_mmsg_wr_u32(buf + off, 0u); // msg_flags
        off += 4u;
        rx_mmsg_wr_u32(buf + off, RX_MMSG_IOV_CAP); // initial msg_len
        off += 4u;
    }
    return off == needed ? 1 : 0;
}

static inline int rx_mmsg_take(const uint8_t **cur, const uint8_t *end, size_t n,
                               const uint8_t **out) {
    if (*cur > end || (size_t)(end - *cur) < n)
        return 0;
    *out = *cur;
    *cur += n;
    return 1;
}

// Parse `count` response records starting after the leading format byte.
// Writes `count` views to `out` and returns `count`, or returns -1 without
// reading past `buf + bufSize` if any record is truncated or malformed.
// Zero-length datagrams yield len == 0 views (caller skips them).
static inline int rx_mmsg_parse_response(const uint8_t *buf, size_t bufSize, int count,
                                         struct rx_mmsg_view *out, unsigned maxOut) {
    if (!buf || !out || count < 0 || (unsigned)count > maxOut || (unsigned)count > RX_MMSG_MAX_VLEN)
        return -1;
    if (bufSize < 1 || count == 0)
        return count == 0 ? 0 : -1;

    const uint8_t *cur = buf + 1;
    const uint8_t *end = buf + bufSize;
    for (int i = 0; i < count; ++i) {
        const uint8_t *field = NULL;
        if (!rx_mmsg_take(&cur, end, 4, &field))
            return -1;
        const uint32_t nameLen = rx_mmsg_rd_u32(field);
        const uint8_t *namePtr = NULL;
        if (!rx_mmsg_take(&cur, end, nameLen, &namePtr))
            return -1;

        if (!rx_mmsg_take(&cur, end, 4, &field))
            return -1;
        const uint32_t iovCount = rx_mmsg_rd_u32(field);
        const uint8_t *pktData = NULL;
        uint32_t pktLen = 0;
        for (uint32_t j = 0; j < iovCount; ++j) {
            if (!rx_mmsg_take(&cur, end, 8, &field))
                return -1;
            const uint64_t dataLen64 = rx_mmsg_rd_u64(field);
            if (dataLen64 > (uint64_t)(end - cur))
                return -1;
            const uint8_t *chunk = NULL;
            if (!rx_mmsg_take(&cur, end, (size_t)dataLen64, &chunk))
                return -1;
            if (j == 0) {
                pktData = chunk;
                pktLen = (uint32_t)dataLen64;
            }
        }

        if (!rx_mmsg_take(&cur, end, 4, &field))
            return -1;
        const uint32_t ctrlLen = rx_mmsg_rd_u32(field);
        if (!rx_mmsg_take(&cur, end, ctrlLen, &field))
            return -1;
        if (!rx_mmsg_take(&cur, end, 4, &field))
            return -1;
        const uint32_t flags = rx_mmsg_rd_u32(field);
        if (!rx_mmsg_take(&cur, end, 4, &field))
            return -1;
        const int32_t msgLen = (int32_t)rx_mmsg_rd_u32(field);

        out[i].data = pktData;
        out[i].len = pktLen;
        out[i].name = namePtr;
        out[i].nameLen = nameLen;
        out[i].flags = flags;
        out[i].msgLen = msgLen;
    }
    return count;
}

// Pick the actual datagram byte count when a server writes back only iov dataLen
// or only trailing msg_len (leaving the other field at our initial capacity).
// Never let a 0 msg_len zero out a positive payload length (RTP/STUN/DTLS datagrams
// are non-empty); real empty datagrams with dataLen == 0 stay 0 and are skipped.
static inline uint32_t rx_mmsg_effective_data_len(uint32_t dataLen, int32_t msgLen) {
    if (msgLen > 0 && (uint32_t)msgLen < dataLen)
        return (uint32_t)msgLen;
    return dataLen;
}

#ifdef __cplusplus
} // extern "C"
#endif
