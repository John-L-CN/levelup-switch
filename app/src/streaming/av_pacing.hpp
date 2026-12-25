#pragma once

#include <cstddef>

namespace levelup::av {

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
