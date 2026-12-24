#pragma once

#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <cstdint>

namespace levelup::rx {

// Powers of two in microseconds. Each sample updates one counter, without
// locking or allocating on a media thread. A concurrent drain can attribute
// samples near the interval boundary to either window, but never loses them.
struct Distribution {
    struct Window {
        uint64_t count = 0;
        uint32_t p95 = 0, p99 = 0;
    };
    std::array<std::atomic<uint32_t>, 32> bins{};

    void add(uint32_t us) {
        const unsigned i = std::bit_width(us > 0 ? us - 1 : 0u);
        bins[std::min(i, 31u)].fetch_add(1, std::memory_order_relaxed);
    }

    Window drain() {
        Window result;
        std::array<uint32_t, 32> samples{};
        for (unsigned i = 0; i < bins.size(); ++i) {
            samples[i] = bins[i].exchange(0, std::memory_order_relaxed);
            result.count += samples[i];
        }
        if (!result.count) return result;
        uint64_t sum = 0;
        for (unsigned i = 0; i < samples.size(); ++i) {
            sum += samples[i];
            const auto bound = i == 31 ? UINT32_MAX : 1u << i;
            if (!result.p95 && sum * 100 >= result.count * 95) result.p95 = bound;
            if (sum * 100 >= result.count * 99) {
                result.p99 = bound;
                break;
            }
        }
        return result;
    }
};

struct Peak {
    std::atomic<uint32_t> value{0};
    void add(uint32_t sample) {
        auto old = value.load(std::memory_order_relaxed);
        while (sample > old && !value.compare_exchange_weak(old, sample, std::memory_order_relaxed)) {}
    }
    uint32_t drain() { return value.exchange(0, std::memory_order_relaxed); }
};

// One monotonic timeline per probe, including callbacks that migrate across
// threads. Ignore late samples instead of counting an unsigned wrap as a stall.
struct ArrivalClock {
    std::atomic<uint64_t> last{0};

    uint64_t advance(uint64_t now) {
        auto prev = last.load(std::memory_order_relaxed);
        while (now > prev) {
            if (last.compare_exchange_weak(prev, now, std::memory_order_relaxed))
                return prev ? now - prev : 0;
        }
        return 0;
    }
};

// Count repeated 16-bit NACK sequence IDs within one reporting window.
struct NackWindow {
    std::array<std::atomic<uint64_t>, 1024> seen{};
    std::atomic<uint32_t> repeated{0};
    void mark(uint16_t seq) {
        const uint64_t mask = uint64_t{1} << (seq & 63);
        if (seen[seq >> 6].fetch_or(mask, std::memory_order_relaxed) & mask)
            repeated.fetch_add(1, std::memory_order_relaxed);
    }
    uint32_t drain() {
        for (auto& word : seen) word.store(0, std::memory_order_relaxed);
        return repeated.exchange(0, std::memory_order_relaxed);
    }
};

#ifdef LEVELUP_RX_PROFILE
extern NackWindow nacks;
extern Peak recoveryMs;
extern Distribution udp, srtp, callback, decode, queue;
extern Peak udpGap, videoGap, pending;
extern ArrivalClock udpClock, videoClock;
void report();
#endif

} // namespace levelup::rx
