#pragma once
// Included only by rtc_session.cpp in profile builds. No logging in socket callbacks.
#include <sys/socket.h>
#include <atomic>
#include <string>
#include <switch.h>

namespace levelup::rtt {
inline constinit std::atomic<bool> enabled{false};
inline constinit std::atomic<uint64_t> packets{0}, recvUs{0}, maxRecvUs{0};

inline void peak(std::atomic<uint64_t>& dest, uint64_t value) {
    auto prior = dest.load(std::memory_order_relaxed);
    while (prior < value && !dest.compare_exchange_weak(prior, value, std::memory_order_relaxed)) {}
}

inline uint64_t elapsedUs(uint64_t tick) {
    return armTicksToNs(armGetSystemTick() - tick) / 1000;
}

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

struct Window {
    std::atomic<uint64_t> hbMaxUs{0}, hbLagMs{0}, echoMaxMs{0}, echoes{0}, nackCalls{0}, nackUs{0};
    std::atomic<int64_t> lastEcho{-1};
    std::string sample(int64_t now) {
        const auto n = packets.exchange(0);
        const auto total = recvUs.exchange(0);
        const auto last = lastEcho.load();
        return "[RttPath] MHz=" + clocks() + " media=" + std::to_string(n) +
               " recvTotalUs=" + std::to_string(total) +
               " recvAvgUs=" + std::to_string(n ? total / n : 0) +
               " recvMaxUs=" + std::to_string(maxRecvUs.exchange(0)) +
               " hbPreMs=" + std::to_string(hbLagMs.exchange(0)) +
               " hbSendUs=" + std::to_string(hbMaxUs.exchange(0)) +
               " echoes=" + std::to_string(echoes.exchange(0)) +
               " echoMaxMs=" + std::to_string(echoMaxMs.exchange(0)) +
               " echoAgeMs=" + std::to_string(last < 0 ? -1 : std::max<int64_t>(0, now - last)) +
               " nackCalls=" + std::to_string(nackCalls.exchange(0)) +
               " nackUs=" + std::to_string(nackUs.exchange(0));
    }
};
} // namespace levelup::rtt

extern "C" {
decltype(recvfrom) __real_recvfrom;
ssize_t __wrap_recvfrom(int fd, void* buf, size_t len, int flags, sockaddr* addr, socklen_t* size) {
    using namespace levelup::rtt;
    if (!enabled.load(std::memory_order_relaxed))
        return __real_recvfrom(fd, buf, len, flags, addr, size);
    const auto tick = armGetSystemTick();
    const auto result = __real_recvfrom(fd, buf, len, flags, addr, size);
    // RTP/RTCP version bits exclude STUN and DTLS. Do not inspect payloads.
    if (result >= 12 && len >= 12 && buf && (static_cast<const unsigned char*>(buf)[0] >> 6) == 2) {
        const auto us = elapsedUs(tick);
        recvUs.fetch_add(us, std::memory_order_relaxed);
        packets.fetch_add(1, std::memory_order_relaxed);
        peak(maxRecvUs, us);
    }
    return result;
}
}
