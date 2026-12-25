#pragma once

#include <cstddef>
#include <cstdint>

namespace levelup::av {

enum class LlMode { Legacy = 0, Reserve = 1, Eager = 2, Adaptive = 3 };

// RX ON (9020) defaults to Adaptive: eager zero-reserve consumption while
// decode cadence is stable, a temporary 1-frame reserve during repeated short
// shortages, gradual release once cadence recovers, and bounded backlog
// catch-up that never empties the queue. rx-pace-eager.flag restores the 9017
// Eager policy for same-binary A/B; rx-pace-hold.flag restores the 9016
// Reserve policy; rx-pace-legacy.flag restores 9015 zero-buffer Legacy.
// Release (OFF) builds remain on Eager.
inline LlMode selectLlMode(bool legacyFlag, bool holdFlag, bool eagerFlag) {
    if (legacyFlag) return LlMode::Legacy;
    if (holdFlag) return LlMode::Reserve;
    if (eagerFlag) return LlMode::Eager;
    return LlMode::Adaptive;
}

inline const char* llModeName(LlMode mode) {
    switch (mode) {
        case LlMode::Legacy: return "legacy";
        case LlMode::Reserve: return "hold";
        case LlMode::Eager: return "eager";
        default: return "adaptive";
    }
}

struct EagerDropPolicy {
    static constexpr size_t kDropThreshold = 4;
    static constexpr size_t kKeepBeforePop = 2;

    size_t excessToDrop(size_t queueSize) const {
        return queueSize >= kDropThreshold ? (queueSize - kKeepBeforePop) : 0;
    }
};

// Pure state machine for the 9020 adaptive presentation reserve. All times
// are monotonic microseconds supplied by the caller so host tests need no
// sleeping. Reserve target is 0 (eager) or 1 frame. Releasing the reserve never
// drops or burst-pops queued frames: the policy simply stops holding at depth 1
// so normal consumption drains the extra frame over the next draws.
struct AdaptivePacingPolicy {
    static constexpr unsigned kMaxHoldPops = 2;
    static constexpr size_t kDropThreshold = 4;
    static constexpr size_t kKeepBeforeDrop = 2;
    static constexpr size_t kMinQueueForAgeDrop = 3;
    static constexpr int64_t kMaxBacklogAgeUs = 33000;
    static constexpr int64_t kMissWindowUs = 500000;
    static constexpr unsigned kMissThreshold = 2;
    static constexpr int64_t kStableConsumeGapUs = 25000;
    static constexpr unsigned kReleaseCleanFrames = 30;
    static constexpr int64_t kMinReserveUs = 500000;

    enum class Action { Stale, Hold, Consume };

    Action next(size_t queueSize, bool hasBufferFrame, int64_t nowUs) {
        if (queueSize == 0) {
            holdPops = 0;
            cleanConsumes = 0;
            if (hasBufferFrame) {
                if (lastMissUs < 0 || nowUs - lastMissUs > kMissWindowUs) missCount = 0;
                lastMissUs = nowUs;
                if (missCount < 1000000u) ++missCount;
                if (!active && missCount >= kMissThreshold) {
                    active = true;
                    ++buildsStat;
                    enteredReserveUs = nowUs;
                    holdPops = 0;
                    missCount = 0;
                }
            }
            return Action::Stale;
        }

        if (lastMissUs >= 0 && nowUs - lastMissUs > kMissWindowUs) missCount = 0;

        if (!hasBufferFrame || !active) {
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

    void onConsumed(int64_t nowUs) {
        if (lastConsumeUs >= 0 && nowUs - lastConsumeUs <= kStableConsumeGapUs) {
            if (cleanConsumes < 1000000u) ++cleanConsumes;
        } else {
            cleanConsumes = 1;
        }
        lastConsumeUs = nowUs;

        if (active && cleanConsumes >= kReleaseCleanFrames &&
            enteredReserveUs >= 0 && nowUs - enteredReserveUs >= kMinReserveUs) {
            active = false;
            ++releasesStat;
            holdPops = 0;
            cleanConsumes = 0;
            missCount = 0;
        }
    }

    size_t excessToDrop(size_t queueSize, int64_t frontAgeUs) const {
        if (queueSize >= kDropThreshold) return queueSize - kKeepBeforeDrop;
        if (queueSize >= kMinQueueForAgeDrop && frontAgeUs >= kMaxBacklogAgeUs) {
            return queueSize - kKeepBeforeDrop;
        }
        return 0;
    }

    bool reserveActive() const { return active; }
    size_t builds() const { return buildsStat; }
    size_t releases() const { return releasesStat; }

    void reset() {
        active = false;
        holdPops = 0;
        missCount = 0;
        lastMissUs = -1;
        enteredReserveUs = -1;
        cleanConsumes = 0;
        lastConsumeUs = -1;
        buildsStat = 0;
        releasesStat = 0;
    }

private:
    bool active = false;
    unsigned holdPops = 0;
    unsigned missCount = 0;
    int64_t lastMissUs = -1;
    int64_t enteredReserveUs = -1;
    unsigned cleanConsumes = 0;
    int64_t lastConsumeUs = -1;
    size_t buildsStat = 0;
    size_t releasesStat = 0;
};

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
