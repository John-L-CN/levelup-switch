#include "levelup/rx_profile.hpp"
#include "levelup/rx_mmsg_wire.h"

#include <cassert>
#include <cstring>
#include <iostream>
#include <thread>
#include <vector>

int main() {
    assert(!levelup::rx::probesEnabled());
    levelup::rx::setProbesReady(true);
    assert(levelup::rx::probesEnabled());
    levelup::rx::setProbesReady(false);
    assert(!levelup::rx::probesEnabled());

    levelup::rx::ArrivalClock clock;
    assert(clock.advance(100) == 0);
    assert(clock.advance(150) == 50);
    assert(clock.advance(130) == 0);
    assert(clock.advance(150) == 0);
    assert(clock.advance(151) == 1);
    const uint64_t big = uint64_t{1} << 35;
    assert(clock.advance(big) == big - 151);
    assert(clock.advance(big + 20) == 20);

    levelup::rx::Distribution dist;
    assert(dist.drain().count == 0);
    for (int i = 0; i < 95; ++i) dist.add(8);
    for (int i = 0; i < 4; ++i) dist.add(9);
    dist.add(1000000);
    const auto w = dist.drain();
    assert(w.count == 100 && w.p95 == 8 && w.p99 == 16);
    assert(w.totalUs == 95u * 8u + 4u * 9u + 1000000u);
    assert(dist.drain().p99 == 0);
    dist.add(0);
    assert(dist.drain().p99 == 1);
    dist.add(UINT32_MAX);
    assert(dist.drain().p99 == UINT32_MAX);

    levelup::rx::NackWindow nacks;
    for (uint16_t seq : {0, 63, 64, 65535, 0, 65535}) nacks.mark(seq);
    assert(nacks.drain() == 2);
    nacks.mark(0);
    assert(nacks.drain() == 0);

    levelup::rx::Peak peak;
    std::thread writer([&] {
        for (unsigned i = 0; i < 100000; ++i) {
            dist.add(i);
            peak.add(i);
        }
    });
    uint64_t total = 0;
    for (int i = 0; i < 1000; ++i) total += dist.drain().count;
    writer.join();
    assert(total + dist.drain().count == 100000);
    assert(peak.drain() == 99999 && peak.drain() == 0);

    // First-loss ring: buckets rotate once per second, snapshot keeps the
    // seconds before the first evidence, and only the first trigger is kept.
    {
        using namespace levelup::rx;
        LossRing ring;
        ring.reset();
        const uint64_t s = 1'000'000;
        ring.notePacket(s, 1000, 10, 20);
        ring.notePacket(s + 100'000'000, 500, 5, 30);
        ring.noteEagain(s + 200'000'000);
        ring.noteBatch(s + 300'000'000, 2, false);
        ring.noteNack(s + 400'000'000, 1, 3);
        ring.noteVideoCallback(s + 500'000'000, 7, 9);
        ring.noteTrackCallback(s + 600'000'000, 11);
        ring.noteFionRead(s + 700'000'000, 4096);

        const uint64_t s1 = s + LossRing::kSecondNs;
        ring.notePacket(s1 + 10, 1200, 50, 70);
        ring.notePollWait(s1 + 20, 100, false);
        const uint64_t s2 = s + 2 * LossRing::kSecondNs;
        ring.notePacket(s2 + 10, 1300, 80, 90);
        ring.noteBatch(s2 + 20, 1, true);

        LossSnapshot snap;
        assert(!ring.takeSnapshot(snap));
        ring.markEvidence(s2 + 30);
        // A second trigger must not replace the captured snapshot.
        ring.markEvidence(s2 + 40);
        ring.markEvidence(s2 + 50);
        // takeSnapshot returns the last captured snapshot once.
        assert(ring.takeSnapshot(snap));
        assert(snap.count == 3);
        assert(snap.buckets[0].packets == 2 && snap.buckets[0].bytes == 1500);
        assert(snap.buckets[0].eagain == 1 && snap.buckets[0].batches == 1);
        assert(snap.buckets[0].nackCalls == 1 && snap.buckets[0].nackSeqs == 3);
        assert(snap.buckets[0].lockWaitMaxUs == 7 && snap.buckets[0].videoCbMaxUs == 9);
        assert(snap.buckets[0].trackCbMaxUs == 11 && snap.buckets[0].fionReadBytes == 4096);
        assert(snap.buckets[1].packets == 1 && snap.buckets[1].pollRounds == 1);
        assert(snap.buckets[2].packets == 1 && snap.buckets[2].capHits == 1);
        assert(snap.triggerNs == s2 + 30);
        assert(!ring.takeSnapshot(snap));

        ring.reset();
        ring.markEvidence(s + 3 * LossRing::kSecondNs);
        assert(ring.takeSnapshot(snap));
        assert(snap.count == 1);
        assert(snap.buckets[0].packets == 0);
    }

    // Direct bsdRecvMMsg wire format packer/parser (9007).
    {
        std::vector<uint8_t> wire(RX_MMSG_WIRE_SIZE, 0xAA);
        assert(RX_MMSG_WIRE_SIZE % 4096 == 0);
        assert(RX_MMSG_IOV_CAP <= 512u * 1024u / RX_MMSG_MAX_VLEN);
        assert(!rx_mmsg_pack_request(wire.data(), RX_MMSG_WIRE_SIZE, 0));
        assert(!rx_mmsg_pack_request(wire.data(), RX_MMSG_WIRE_SIZE, RX_MMSG_MAX_VLEN + 1));
        assert(!rx_mmsg_pack_request(wire.data(), RX_MMSG_SLOT_RESERVE, 2));
        assert(rx_mmsg_pack_request(wire.data(), RX_MMSG_WIRE_SIZE, RX_MMSG_MAX_VLEN));
        assert(wire[0] == 8);
        const size_t slotStride = RX_MMSG_SLOT_RESERVE;
        const size_t lastSlot = 1 + (RX_MMSG_MAX_VLEN - 1) * slotStride;
        assert(lastSlot + slotStride == 1 + RX_MMSG_MAX_VLEN * slotStride);
        auto rd32 = [](const uint8_t* p) { uint32_t v; std::memcpy(&v, p, 4); return v; };
        auto rd64 = [](const uint8_t* p) { uint64_t v; std::memcpy(&v, p, 8); return v; };
        assert(rd32(wire.data() + 1) == RX_MMSG_NAME_CAP);
        assert(rd32(wire.data() + 5 + RX_MMSG_NAME_CAP) == 1);
        assert(rd64(wire.data() + 9 + RX_MMSG_NAME_CAP) == RX_MMSG_IOV_CAP);
        assert(rx_mmsg_effective_data_len(1180, 1180) == 1180);
        assert(rx_mmsg_effective_data_len(4096, 1180) == 1180);
        assert(rx_mmsg_effective_data_len(1180, 4096) == 1180);
        assert(rx_mmsg_effective_data_len(4096, 0) == 4096);
        assert(rx_mmsg_effective_data_len(1180, 0) == 1180);
        assert(rx_mmsg_effective_data_len(0, 4096) == 0);

        // Build a synthetic response: mix IPv4(16B)/IPv6(28B) addresses, packet
        // lengths, a zero-length datagram, multi-iov and ancillary control bytes.
        std::vector<uint8_t> resp(RX_MMSG_WIRE_SIZE, 0);
        resp[0] = 8;
        size_t w = 1;
        auto put32 = [&](uint32_t v) { std::memcpy(resp.data() + w, &v, 4); w += 4; };
        auto put64 = [&](uint64_t v) { std::memcpy(resp.data() + w, &v, 8); w += 8; };
        auto putBytes = [&](const uint8_t* p, size_t n) {
            std::memcpy(resp.data() + w, p, n);
            w += n;
        };
        std::vector<std::vector<uint8_t>> payloads;
        struct Expect { size_t len; size_t nameLen; } expects[] = {
            {1150, 16}, {0, 16}, {64, 28}, {1500, 16}, {23, 16}
        };
        for (size_t idx = 0; idx < 5; ++idx) {
            const auto& e = expects[idx];
            put32(static_cast<uint32_t>(e.nameLen));
            std::vector<uint8_t> name(e.nameLen, static_cast<uint8_t>(0x10 + idx));
            name[1] = (idx == 2) ? 28 : 2; // sa_family offset in Horizon sockaddr
            putBytes(name.data(), name.size());
            if (idx == 3) {
                // Two iovecs for packet index 3 (split payload).
                put32(2);
                std::vector<uint8_t> part(e.len, static_cast<uint8_t>(0x40 + idx));
                put64(600);
                putBytes(part.data(), 600);
                put64(part.size() - 600);
                putBytes(part.data() + 600, part.size() - 600);
                payloads.push_back(part);
            } else {
                put32(1);
                std::vector<uint8_t> part(e.len, static_cast<uint8_t>(0x40 + idx));
                put64(e.len);
                if (e.len) putBytes(part.data(), part.size());
                payloads.push_back(part);
            }
            put32(idx == 4 ? 4u : 0u); // control length
            if (idx == 4) {
                const uint8_t ctrl[4] = {1, 2, 3, 4};
                putBytes(ctrl, 4);
            }
            put32(0x80u + static_cast<uint32_t>(idx)); // flags
            put32(static_cast<uint32_t>(e.len));      // msg_len
        }

        struct rx_mmsg_view views[RX_MMSG_MAX_VLEN]{};
        const size_t fullUsed = w;
        assert(rx_mmsg_parse_response(resp.data(), RX_MMSG_WIRE_SIZE, 5, views, RX_MMSG_MAX_VLEN) == 5);
        for (size_t i = 0; i < 5; ++i) {
            const size_t expectedViewLen = (i == 3) ? 600 : expects[i].len;
            assert(views[i].len == expectedViewLen);
            assert(views[i].nameLen == expects[i].nameLen);
            assert(views[i].flags == 0x80u + i);
            assert(views[i].msgLen == static_cast<int32_t>(expects[i].len));
            if (expectedViewLen > 0) {
                assert(views[i].data != nullptr);
                assert(views[i].data[0] == static_cast<uint8_t>(0x40 + i));
            }
        }
        // Single-iov packets must match full payload byte-for-byte.
        for (size_t i : {0u, 2u, 4u}) {
            assert(views[i].len == payloads[i].size());
            assert(std::memcmp(views[i].data, payloads[i].data(), payloads[i].size()) == 0);
        }

        // count == 0 must not require valid trailing records.
        assert(rx_mmsg_parse_response(resp.data(), RX_MMSG_WIRE_SIZE, 0, views, RX_MMSG_MAX_VLEN) == 0);
        assert(rx_mmsg_parse_response(resp.data(), 0, 0, views, RX_MMSG_MAX_VLEN) == 0);
        assert(rx_mmsg_parse_response(resp.data(), 1, 1, views, RX_MMSG_MAX_VLEN) == -1);

        // Exact end-of-stream must succeed, and every single-byte truncation
        // inside any record must fail cleanly without out-of-bounds reads.
        std::vector<uint8_t> tight(resp.begin(), resp.begin() + fullUsed);
        assert(rx_mmsg_parse_response(tight.data(), tight.size(), 5, views, RX_MMSG_MAX_VLEN) == 5);
        for (size_t cut = 0; cut < tight.size(); ++cut) {
            assert(rx_mmsg_parse_response(tight.data(), cut, 5, views, RX_MMSG_MAX_VLEN) == -1);
        }

        // Deterministic fuzz: corrupt fields in fixed-capacity buffer with guard
        // bytes after it; parser must never return success on impossible counts
        // and never touch guard bytes.
        uint32_t seed = 0x12345678u;
        auto rnd = [&]() { seed = seed * 1664525u + 1013904223u; return seed; };
        for (int iter = 0; iter < 20000; ++iter) {
            std::vector<uint8_t> fuzz = tight;
            fuzz.resize(fullUsed + 64, 0x5A);
            const unsigned writes = 1 + rnd() % 6;
            for (unsigned k = 0; k < writes; ++k)
                fuzz[rnd() % fullUsed] = static_cast<uint8_t>(rnd());
            const int rc = rx_mmsg_parse_response(fuzz.data(), fuzz.size(), 5, views, RX_MMSG_MAX_VLEN);
            if (rc == 5) {
                for (int i = 0; i < 5; ++i) {
                    assert(views[i].len <= fuzz.size());
                    assert(views[i].name >= fuzz.data());
                    assert(static_cast<size_t>(fuzz.data() + fuzz.size() - views[i].name) >= views[i].nameLen);
                    if (views[i].data) {
                        assert(views[i].data >= fuzz.data());
                        assert(static_cast<size_t>(fuzz.data() + fuzz.size() - views[i].data) >= views[i].len);
                    }
                }
            } else {
                assert(rc == -1);
            }
            for (size_t g = fullUsed; g < fuzz.size(); ++g) assert(fuzz[g] == 0x5A);
        }
    }

    std::cout << "test_rx_profile: ALL PASSED\n";
}
