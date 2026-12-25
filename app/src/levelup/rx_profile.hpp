#pragma once

#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <cstdint>

namespace levelup::rx {

// userAppInit() runs inside __appInit before __libc_init_array(), when C++ static
// objects such as brls::Logger::logOut are still zero-initialized. constinit keeps
// this gate free of runtime constructors so link wrappers can read it safely then.
inline constinit std::atomic<bool> probesReady{false};

inline bool probesEnabled() {
    return probesReady.load(std::memory_order_relaxed);
}

inline void setProbesReady(bool ready) {
    probesReady.store(ready, std::memory_order_relaxed);
}

// Powers of two in microseconds. Each sample updates one counter, without
// locking or allocating on a media thread. A concurrent drain can attribute
// samples near the interval boundary to either window, but never loses them.
struct Distribution {
    struct Window {
        uint64_t count = 0;
        uint64_t totalUs = 0;
        uint32_t p95 = 0, p99 = 0;
    };
    std::array<std::atomic<uint32_t>, 32> bins{};
    std::atomic<uint64_t> totalUs{0};

    void add(uint32_t us) {
        const unsigned i = std::bit_width(us > 0 ? us - 1 : 0u);
        bins[std::min(i, 31u)].fetch_add(1, std::memory_order_relaxed);
        totalUs.fetch_add(us, std::memory_order_relaxed);
    }

    Window drain() {
        Window result;
        std::array<uint32_t, 32> samples{};
        result.totalUs = totalUs.exchange(0, std::memory_order_relaxed);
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

// One approximately one-second bucket kept by the receive (libjuice poll)
// thread. It exists to preserve the seconds just before the first loss
// evidence without formatting or writing to storage on the receive path.
struct SecondBucket {
    uint64_t startNs = 0;
    uint64_t bytes = 0;
    uint32_t packets = 0;
    uint32_t eagain = 0;
    uint32_t batches = 0;
    uint32_t capHits = 0;
    uint32_t pollRounds = 0;
    uint32_t pollTimeouts = 0;
    uint32_t recvMaxUs = 0;
    uint32_t agentMaxUs = 0;
    uint32_t videoCbMaxUs = 0;
    uint32_t lockWaitMaxUs = 0;
    uint32_t trackCbMaxUs = 0;
    uint32_t pollWaitMaxUs = 0;
    uint32_t roundBusyMaxUs = 0;
    uint32_t batchPktsMax = 0;
    uint32_t roundPktsMax = 0;
    uint32_t nackCalls = 0;
    uint32_t nackSeqs = 0;
    uint32_t fionReadBytes = 0;
};

struct LossSnapshot {
    std::array<SecondBucket, 8> buckets{}; // chronological, oldest first
    uint8_t count = 0;
    uint64_t triggerNs = 0;
};

// Single-writer (receive thread) ring. The first loss evidence copies the
// ring into a pending snapshot; a non-receive thread drains it to the log.
class LossRing {
  public:
    static constexpr size_t kSlots = 8;
    static constexpr uint64_t kSecondNs = 1000000000ULL;

    void reset() {
        for (auto& b : m_ring) b = SecondBucket{};
        for (auto& b : m_snapshot) b = SecondBucket{};
        m_head = 0;
        m_curStartNs = 0;
        m_snapshotCount = 0;
        m_snapshotNs = 0;
        m_triggered = false;
        m_ready.store(false, std::memory_order_relaxed);
    }

    void touch(uint64_t nowNs) {
        if (m_curStartNs == 0) {
            m_curStartNs = nowNs;
            m_ring[0] = SecondBucket{};
            m_ring[0].startNs = nowNs;
            return;
        }
        if (nowNs < m_curStartNs) return;
        const uint64_t elapsed = nowNs - m_curStartNs;
        if (elapsed < kSecondNs) return;
        const uint64_t steps = elapsed / kSecondNs;
        if (steps >= kSlots) {
            for (auto& b : m_ring) b = SecondBucket{};
            m_head = 0;
            m_curStartNs = nowNs;
            m_ring[0].startNs = nowNs;
            return;
        }
        for (uint64_t i = 0; i < steps; ++i) {
            m_curStartNs += kSecondNs;
            m_head = static_cast<uint8_t>((m_head + 1) % kSlots);
            m_ring[m_head] = SecondBucket{};
            m_ring[m_head].startNs = m_curStartNs;
        }
    }

    void notePacket(uint64_t nowNs, uint32_t bytes, uint32_t recvUs, uint32_t agentUs) {
        touch(nowNs);
        auto& b = current();
        b.packets++;
        b.bytes += bytes;
        if (recvUs > b.recvMaxUs) b.recvMaxUs = recvUs;
        if (agentUs > b.agentMaxUs) b.agentMaxUs = agentUs;
    }

    void noteEagain(uint64_t nowNs) {
        touch(nowNs);
        current().eagain++;
    }

    void noteBatch(uint64_t nowNs, uint32_t packets, bool capHit) {
        touch(nowNs);
        auto& b = current();
        b.batches++;
        if (capHit) b.capHits++;
        if (packets > b.batchPktsMax) b.batchPktsMax = packets;
    }

    void notePollWait(uint64_t nowNs, uint32_t waitUs, bool timeout) {
        touch(nowNs);
        auto& b = current();
        b.pollRounds++;
        if (timeout) b.pollTimeouts++;
        if (waitUs > b.pollWaitMaxUs) b.pollWaitMaxUs = waitUs;
    }

    void noteRoundBusy(uint64_t nowNs, uint32_t busyUs, uint32_t roundPackets) {
        touch(nowNs);
        auto& b = current();
        if (busyUs > b.roundBusyMaxUs) b.roundBusyMaxUs = busyUs;
        if (roundPackets > b.roundPktsMax) b.roundPktsMax = roundPackets;
    }

    void noteTrackCallback(uint64_t nowNs, uint32_t us) {
        touch(nowNs);
        if (us > current().trackCbMaxUs) current().trackCbMaxUs = us;
    }

    void noteVideoCallback(uint64_t nowNs, uint32_t lockWaitUs, uint32_t inLockUs) {
        touch(nowNs);
        auto& b = current();
        if (lockWaitUs > b.lockWaitMaxUs) b.lockWaitMaxUs = lockWaitUs;
        if (inLockUs > b.videoCbMaxUs) b.videoCbMaxUs = inLockUs;
    }

    void noteFionRead(uint64_t nowNs, uint32_t bytes) {
        touch(nowNs);
        if (bytes > current().fionReadBytes) current().fionReadBytes = bytes;
    }

    void noteNack(uint64_t nowNs, uint32_t calls, uint32_t seqs) {
        touch(nowNs);
        auto& b = current();
        b.nackCalls += calls;
        b.nackSeqs += seqs;
    }

    void markEvidence(uint64_t nowNs) {
        touch(nowNs);
        if (m_triggered) return;
        uint8_t n = 0;
        for (size_t i = 0; i < kSlots; ++i) {
            const auto& b = m_ring[(m_head + 1 + i) % kSlots];
            if (b.startNs == 0) continue;
            m_snapshot[n++] = b;
        }
        m_snapshotCount = n;
        m_snapshotNs = nowNs;
        m_triggered = true;
        m_ready.store(true, std::memory_order_release);
    }

    bool takeSnapshot(LossSnapshot& out) {
        if (!m_ready.exchange(false, std::memory_order_acq_rel)) return false;
        out.buckets = m_snapshot;
        out.count = m_snapshotCount;
        out.triggerNs = m_snapshotNs;
        return true;
    }

  private:
    SecondBucket& current() { return m_ring[m_head]; }
    std::array<SecondBucket, kSlots> m_ring{};
    uint8_t m_head = 0;
    uint64_t m_curStartNs = 0;
    bool m_triggered = false;
    std::array<SecondBucket, kSlots> m_snapshot{};
    uint8_t m_snapshotCount = 0;
    uint64_t m_snapshotNs = 0;
    std::atomic<bool> m_ready{false};
};

#ifdef LEVELUP_RX_PROFILE
extern NackWindow nacks;
extern Peak recoveryMs;
extern Distribution udp, srtp, callback, decode, queue;
extern Distribution lockWait, depack, trackCb, nackSend, rrSend;
extern Distribution pollWait, roundBusy, batchPackets, roundPackets, pktInterval, agentRecv, recvMedia;
extern Peak udpGap, videoGap, pending;
extern Peak maxLockWait, maxAgentRecv, maxTrackCb, maxPollWait, maxRoundBusy;
extern ArrivalClock udpClock, videoClock;
extern LossRing lossRing;

uint64_t nowNs();
void noteNackStat(uint64_t nowNs, uint32_t seqs);
void noteFeedbackStat(bool remb);
void maybeLogFirstLoss();
void report();
#endif

} // namespace levelup::rx
