#ifdef LEVELUP_RX_PROFILE
#include "levelup/rx_profile.hpp"
#include "levelup/log.hpp"
#include <switch.h>
#include <sys/socket.h>
#include <cerrno>
#include <cstring>

namespace levelup::rx {
Distribution udp, srtp, callback, decode, queue;
Peak udpGap, videoGap, pending, recoveryMs;
NackWindow nacks;
static std::atomic<uint32_t> failures{0}, emptyReads{0}, readErrors{0};

static std::string clocks() {
    if (!hosversionAtLeast(8, 0, 0) || R_FAILED(clkrstInitialize())) return "unavailable";
    std::string out;
    for (auto id : {PcvModuleId_CpuBus, PcvModuleId_GPU, PcvModuleId_EMC}) {
        ClkrstSession session{};
        u32 hz = 0;
        if (R_SUCCEEDED(clkrstOpenSession(&session, id, 3))) {
            if (R_FAILED(clkrstGetClockRate(&session, &hz))) hz = 0;
            clkrstCloseSession(&session);
        }
        if (!out.empty()) out += "/";
        out += hz ? std::to_string(hz / 1000000) : "?";
    }
    clkrstExit();
    return out;
}

static std::string summary(Distribution& d) {
    const auto w = d.drain();
    return std::to_string(w.count) + "/" + std::to_string(w.p95) + "/" + std::to_string(w.p99);
}

void report() {
    logInfo("[RX] cpu/gpu/emcMHz=" + clocks() +
            " n/p95us/p99us udp=" + summary(udp) + " srtp=" + summary(srtp) +
            " videoCb=" + summary(callback) + " decode=" + summary(decode) +
            " decodeQ=" + summary(queue) +
            " maxGapUs(udp/video)=" + std::to_string(udpGap.drain()) + "/" + std::to_string(videoGap.drain()) +
            " reorderPeak=" + std::to_string(pending.drain()) +
            " repeatedNack=" + std::to_string(nacks.drain()) +
            " recoveryMaxMs=" + std::to_string(recoveryMs.drain()) +
            " empty=" + std::to_string(emptyReads.exchange(0)) +
            " recvErr=" + std::to_string(readErrors.exchange(0)) +
            " srtpErr=" + std::to_string(failures.exchange(0)));
}
} // namespace levelup::rx

// Link-time probes for the static Switch dependencies. Do not log packet data.
// The UDP and SRTP windows cover all sockets/streams in the process.
extern "C" {
struct srtp_ctx_t_;
int __real_srtp_unprotect(srtp_ctx_t_*, void*, int*);
int __wrap_srtp_unprotect(srtp_ctx_t_* ctx, void* data, int* len) {
    const auto start = armGetSystemTick();
    const int rc = __real_srtp_unprotect(ctx, data, len);
    levelup::rx::srtp.add(armTicksToNs(armGetSystemTick() - start) / 1000);
    if (rc) levelup::rx::failures.fetch_add(1, std::memory_order_relaxed);
    return rc;
}

decltype(recvfrom) __real_recvfrom;
ssize_t __wrap_recvfrom(int fd, void* buf, size_t len, int flags, sockaddr* addr, socklen_t* size) {
    using namespace levelup::rx;
    const auto start = armGetSystemTick();
    const auto rc = __real_recvfrom(fd, buf, len, flags, addr, size);
    const auto end = armGetSystemTick();
    if (rc > 0) {
        static thread_local uint64_t last = 0;
        if (last) udpGap.add(armTicksToNs(end - last) / 1000);
        last = end;
        udp.add(armTicksToNs(end - start) / 1000);
    } else if (rc < 0) {
        if (errno == EAGAIN || errno == EWOULDBLOCK) emptyReads.fetch_add(1, std::memory_order_relaxed);
        else readErrors.fetch_add(1, std::memory_order_relaxed);
    }
    return rc;
}

decltype(setsockopt) __real_setsockopt;
int __wrap_setsockopt(int fd, int level, int opt, const void* data, socklen_t len) {
    const int rc = __real_setsockopt(fd, level, opt, data, len);
    if (level == SOL_SOCKET && opt == SO_RCVBUF && data && len == sizeof(int)) {
        const int saved = errno;
        int wanted = 0, actual = -1, type = -1;
        std::memcpy(&wanted, data, sizeof(wanted));
        socklen_t n = sizeof(type);
        if (getsockopt(fd, SOL_SOCKET, SO_TYPE, &type, &n) == 0 && type == SOCK_DGRAM) {
            n = sizeof(actual);
            const int readRc = getsockopt(fd, SOL_SOCKET, SO_RCVBUF, &actual, &n);
            levelup::logInfo("[RX] udp rcvbuf requested=" + std::to_string(wanted) +
                             " actual=" + std::to_string(readRc ? -1 : actual) +
                             " setErr=" + std::to_string(rc ? saved : 0));
        }
        errno = saved;
    }
    return rc;
}
}
#endif
