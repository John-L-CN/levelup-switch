#pragma once

#include <cstddef>
#include <cstdint>

namespace levelup::av {

enum class LlMode { Legacy = 0, Reserve = 1, Eager = 2, Capped = 3 };

struct LlPolicy {
    LlMode mode = LlMode::Capped;
    int64_t maxAgeUs = 17000;  // Capped only: front age that may be dropped
    size_t minQueue = 2;       // Capped only: minimum depth before age drops apply
};

// RX ON defaults to Capped (eager consume plus an age cap: while 2+ frames are
// queued, a front frame older than one frame period is dropped so its latency
// cannot accumulate). Tuning flags for the 9019 A/B keep the same Capped
// consume path and only vary the cap: rx-pace-cap24.flag / rx-pace-cap28.flag
// raise the age cap to 24/28 ms, rx-pace-q3.flag keeps 17 ms but only drops
// when 3+ frames are queued (so a drop still leaves two frames to consume).
// rx-pace-eager.flag restores the 9017 Eager policy (no age cap),
// rx-pace-hold.flag restores the 9016 Reserve policy, rx-pace-legacy.flag
// restores the 9015 zero-buffer Legacy policy. Priority:
// legacy > hold > eager > cap28 > cap24 > q3 > capped(17 ms, queue >= 2).
inline LlPolicy selectLlPolicy(bool legacyFlag, bool holdFlag, bool eagerFlag,
                               bool cap24Flag, bool cap28Flag, bool q3Flag) {
    if (legacyFlag) return {LlMode::Legacy, 0, 0};
    if (holdFlag) return {LlMode::Reserve, 0, 0};
    if (eagerFlag) return {LlMode::Eager, 0, 0};
    if (cap28Flag) return {LlMode::Capped, 28000, 2};
    if (cap24Flag) return {LlMode::Capped, 24000, 2};
    if (q3Flag) return {LlMode::Capped, 17000, 3};
    return {LlMode::Capped, 17000, 2};
}

inline LlMode selectLlMode(bool legacyFlag, bool holdFlag, bool eagerFlag) {
    return selectLlPolicy(legacyFlag, holdFlag, eagerFlag, false, false, false).mode;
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

inline bool shouldDropStaleFront(size_t queueSize, int64_t frontAgeUs,
                                 int64_t maxAgeUs = EagerDropPolicy::kMaxQueueAgeUs,
                                 size_t minQueue = 2) {
    return queueSize >= minQueue && frontAgeUs >= maxAgeUs;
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
