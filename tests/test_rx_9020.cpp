#include "streaming/av_pacing.hpp"

#include <cassert>
#include <iostream>
#include <string>

using levelup::av::AdaptivePacingPolicy;
using levelup::av::EagerDropPolicy;
using levelup::av::LlMode;
using levelup::av::LlReservePolicy;
using Action = AdaptivePacingPolicy::Action;

namespace {
constexpr int64_t kFrameUs = 16667;

void stepConsume(AdaptivePacingPolicy& p, size_t depth, int64_t nowUs) {
    assert(p.next(depth, true, nowUs) == Action::Consume);
    p.onConsumed(nowUs);
}
} // namespace

int main() {
    // 1. RX ON default is Adaptive; flags restore 9017 eager / 9016 hold / 9015 legacy.
    {
        assert(levelup::av::selectLlMode(false, false, false) == LlMode::Adaptive);
        assert(levelup::av::selectLlMode(false, false, true) == LlMode::Eager);
        assert(levelup::av::selectLlMode(false, true, false) == LlMode::Reserve);
        assert(levelup::av::selectLlMode(true, false, false) == LlMode::Legacy);
        assert(levelup::av::selectLlMode(true, true, true) == LlMode::Legacy);
        assert(levelup::av::selectLlMode(false, true, true) == LlMode::Reserve);
        assert(std::string(levelup::av::llModeName(LlMode::Adaptive)) == "adaptive");
        assert(std::string(levelup::av::llModeName(LlMode::Eager)) == "eager");
        assert(std::string(levelup::av::llModeName(LlMode::Reserve)) == "hold");
        assert(std::string(levelup::av::llModeName(LlMode::Legacy)) == "legacy");
    }

    // 2. 9017 Eager policy and Reserve policy remain unchanged for same-binary A/B flags.
    {
        EagerDropPolicy eager;
        assert(eager.excessToDrop(3) == 0);
        assert(eager.excessToDrop(4) == 2);
        assert(eager.excessToDrop(6) == 4);
        LlReservePolicy hold;
        assert(hold.next(1, true) == LlReservePolicy::Action::Hold);
    }

    // 3. Stable decode starts in zero-reserve eager mode: a single queued frame is consumed at once.
    {
        AdaptivePacingPolicy p;
        assert(!p.reserveActive());
        for (int i = 0; i < 120; ++i) {
            const int64_t t = 1000000 + i * kFrameUs;
            assert(p.next(1, true, t) == Action::Consume);
            p.onConsumed(t);
            assert(!p.reserveActive());
        }
        assert(p.builds() == 0 && p.releases() == 0);
        assert(p.excessToDrop(3, 18000) == 0);
    }

    // 4. One isolated shortage does not build reserve; shortages spaced >500 ms apart do not either.
    {
        AdaptivePacingPolicy p;
        assert(p.next(0, true, 1000000) == Action::Stale);
        assert(!p.reserveActive());
        assert(p.next(1, true, 1016667) == Action::Consume);
        p.onConsumed(1016667);
        assert(p.next(0, true, 1600001) == Action::Stale);
        assert(!p.reserveActive() && p.builds() == 0);
        assert(p.next(0, false, 1700000) == Action::Stale); // startup: no previous frame
        assert(!p.reserveActive());
    }

    // 5. Two short shortages within 500 ms build 1-frame reserve; depth 1 holds at most 2 draws.
    {
        AdaptivePacingPolicy p;
        assert(p.next(0, true, 1000000) == Action::Stale);
        assert(p.next(1, true, 1016667) == Action::Consume);
        p.onConsumed(1016667);
        assert(p.next(0, true, 1050000) == Action::Stale);
        assert(p.reserveActive() && p.builds() == 1);

        assert(p.next(1, true, 1066667) == Action::Hold);
        assert(p.next(1, true, 1083334) == Action::Hold);
        assert(p.next(1, true, 1100001) == Action::Consume);
        p.onConsumed(1100001);
        assert(p.next(2, true, 1116668) == Action::Consume);
        p.onConsumed(1116668);
        assert(p.reserveActive());
    }

    // 6. Gradual release after >=30 clean consumes and >=500 ms: no drop flush, back to depth-1 eager.
    {
        AdaptivePacingPolicy p;
        p.next(0, true, 1000000);
        p.next(0, true, 1050000); // builds reserve at t = 1,050,000
        assert(p.reserveActive());

        int64_t t = 1050000;
        for (int i = 0; i < 20; ++i) {
            t += kFrameUs;
            stepConsume(p, 2, t);
        }
        assert(p.reserveActive()); // < 500 ms in reserve and < 30 clean frames

        // A 40 ms gap breaks the clean cadence streak (not released early).
        t += 40000;
        stepConsume(p, 2, t);
        assert(p.reserveActive());
        for (int i = 0; i < 28; ++i) {
            t += kFrameUs;
            stepConsume(p, 2, t);
        }
        assert(p.reserveActive());

        // 30th clean consume lands after 500 ms in reserve -> releases once.
        t += kFrameUs;
        stepConsume(p, 2, t);
        assert(!p.reserveActive() && p.builds() == 1 && p.releases() == 1);
        assert(p.next(1, true, t + kFrameUs) == Action::Consume);
        assert(p.excessToDrop(2, 40000) == 0); // reserve is drained by consumption, never dumped
        assert(p.excessToDrop(3, 18000) == 0);

        // Further clean frames stay eager (no release/build churn).
        for (int i = 0; i < 60; ++i) {
            t += kFrameUs;
            stepConsume(p, 1, t);
        }
        assert(p.builds() == 1 && p.releases() == 1);
    }

    // 7. Backlog catch-up caps age/depth while always leaving >=1 queued frame after consuming 1.
    {
        AdaptivePacingPolicy p;
        assert(p.excessToDrop(0, 999999) == 0);
        assert(p.excessToDrop(1, 999999) == 0);
        assert(p.excessToDrop(2, 999999) == 0); // never age-drop down from 2
        assert(p.excessToDrop(3, 32999) == 0);
        assert(p.excessToDrop(3, 33000) == 1);  // 3 -> 2 before pop (NOT 9018's 3 -> 1 or 2 -> 1)
        assert(p.excessToDrop(4, 0) == 2);
        assert(p.excessToDrop(5, 50000) == 3);
        for (size_t q = 1; q <= 12; ++q) {
            for (int64_t age = 0; age <= 100000; age += 1000) {
                const size_t afterDrop = q - p.excessToDrop(q, age);
                assert(afterDrop >= 1);
                if (q >= 2) assert(afterDrop >= 2);
            }
        }
    }

    // 8. Repeated jitter episodes: bounded reserve builds/releases, recovers each time.
    {
        AdaptivePacingPolicy p;
        int64_t t = 0;
        for (int ep = 0; ep < 5; ++ep) {
            p.next(0, true, t); p.onConsumed(t);
            t += 30000;
            p.next(0, true, t); p.onConsumed(t);
            assert(p.reserveActive());
            for (int i = 0; i < 45; ++i) {
                t += kFrameUs;
                stepConsume(p, 2, t);
            }
            assert(!p.reserveActive());
        }
        assert(p.builds() == 5 && p.releases() == 5);
        p.reset();
        assert(!p.reserveActive() && p.builds() == 0 && p.releases() == 0);
    }

    std::cout << "test_rx_9020: ALL PASSED\n";
    return 0;
}
