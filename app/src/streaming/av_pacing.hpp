#pragma once

#include <cstddef>
#include <cstdint>

namespace levelup::av {

enum class LlMode { Legacy = 0, Reserve = 1, Eager = 2, Capped = 3 };

// RX ON defaults to Capped (eager consume plus an age cap: while 2+ frames are
// queued, a front frame older than one frame period is dropped so its latency
// cannot accumulate). rx-pace-eager.flag restores the 9017 Eager policy
// (no age cap), rx-pace-hold.flag restores the 9016 Reserve policy,
// rx-pace-legacy.flag restores the 9015 zero-buffer Legacy policy.
inline LlMode selectLlMode(bool legacyFlag, bool holdFlag, bool eagerFlag) {
    if (legacyFlag) return LlMode::Legacy;
    if (holdFlag) return LlMode::Reserve;
    if (eagerFlag) return LlMode::Eager;
    return LlMode::Capped;
}

inline const char* llModeName(LlMode mode) {
    switch (mode) {
        case LlMode::Legacy: return "legacy";
        case LlMode::Reserve: return "hold";
        case LlMode::Eager: return "eager";
        default: return "capped";
    }
}

struct EagerDropPolicy {
    static constexpr size_t kDropThreshold = 4;
    static constexpr size_t kKeepBeforePop = 2;
    static constexpr int64_t kMaxQueueAgeUs = 17000;  // one 60 Hz frame period

    size_t excessToDrop(size_t queueSize) const {
        return queueSize >= kDropThreshold ? (queueSize - kKeepBeforePop) : 0;
    }
};

inline bool shouldDropStaleFront(size_t queueSize, int64_t frontAgeUs) {
    return queueSize >= 2 && frontAgeUs >= EagerDropPolicy::kMaxQueueAgeUs;
}

// Pure decision logic for the experimental 1-frame jitter reserve in the
// low-latency latest-wins frame queue. Header-only so host tests can cover it
// without FFmpeg or AVFrame.
//
// Legacy latest-wins keeps depth 0: a single late decode output empties the
// queue (stale draw) and the following decoder burst is dropped to latest,
// which losses ~30% of fresh draws at 1020 MHz. The reserve mode keeps one
// frame in hand: present only when a second frame is already queued, hold the
// previous frame for at most kMaxHoldPops draws when the source is slower than
// the draw loop, and only drop when depth reaches kDropThreshold.
struct LlReservePolicy {
    static constexpr unsigned kMaxHoldPops = 2;
    static constexpr size_t kDropThreshold = 4;
    static constexpr size_t kKeepBeforePop = 2;

    enum class Action { Stale, Hold, Consume };

    unsigned holdPops = 0;

    void reset() { holdPops = 0; }

    Action next(size_t queueSize, bool hasBufferFrame) {
        if (queueSize == 0) {
            holdPops = 0;
            return Action::Stale;
        }
        if (!hasBufferFrame) {
            holdPops = 0;
            return Action::Consume;
        }
        if (queueSize >= 2) {
            holdPops = 0;
            return Action::Consume;
        }
        if (holdPops < kMaxHoldPops) {
            ++holdPops;
            return Action::Hold;
        }
        holdPops = 0;
        return Action::Consume;
    }

    size_t excessToDrop(size_t queueSize) const {
        return queueSize >= kDropThreshold ? (queueSize - kKeepBeforePop) : 0;
    }
};

} // namespace levelup::av
