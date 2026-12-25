#include "levelup/srtp_guard.hpp"
#include "streaming/av_pacing.hpp"

#include <cassert>
#include <iostream>
#include <string>

using levelup::av::EagerDropPolicy;
using levelup::av::LlMode;
using levelup::av::LlPolicy;

int main() {
    // 1. Default stays 9018 capped: 17000 us cap, applied at queue >= 2.
    {
        const LlPolicy p = levelup::av::selectLlPolicy(false, false, false, false, false, false);
        assert(p.mode == LlMode::Capped);
        assert(p.maxAgeUs == 17000);
        assert(p.minQueue == 2);
        assert(std::string(levelup::av::llModeName(p.mode)) == "capped");
    }

    // 2. Tuning flags only vary the cap; priority legacy > hold > eager > cap28 > cap24 > q3 > capped.
    {
        const LlPolicy cap24 = levelup::av::selectLlPolicy(false, false, false, true, false, false);
        assert(cap24.mode == LlMode::Capped && cap24.maxAgeUs == 24000 && cap24.minQueue == 2);
        const LlPolicy cap28 = levelup::av::selectLlPolicy(false, false, false, false, true, false);
        assert(cap28.mode == LlMode::Capped && cap28.maxAgeUs == 28000 && cap28.minQueue == 2);
        const LlPolicy q3 = levelup::av::selectLlPolicy(false, false, false, false, false, true);
        assert(q3.mode == LlMode::Capped && q3.maxAgeUs == 17000 && q3.minQueue == 3);

        const LlPolicy cap28Wins = levelup::av::selectLlPolicy(false, false, false, true, true, true);
        assert(cap28Wins.maxAgeUs == 28000 && cap28Wins.minQueue == 2);
        const LlPolicy cap24Wins = levelup::av::selectLlPolicy(false, false, false, true, false, true);
        assert(cap24Wins.maxAgeUs == 24000 && cap24Wins.minQueue == 2);

        assert(levelup::av::selectLlPolicy(false, false, true, true, true, true).mode == LlMode::Eager);
        assert(levelup::av::selectLlPolicy(false, true, true, true, true, true).mode == LlMode::Reserve);
        assert(levelup::av::selectLlPolicy(true, true, true, true, true, true).mode == LlMode::Legacy);

        // selectLlMode stays consistent with the 3-flag path used by 9017/9018 tests.
        assert(levelup::av::selectLlMode(false, false, false) == LlMode::Capped);
        assert(levelup::av::selectLlMode(false, false, true) == LlMode::Eager);
    }

    // 3. Age gate honours the per-policy cap and minimum queue.
    {
        assert(!levelup::av::shouldDropStaleFront(2, 23000, 24000, 2));
        assert(levelup::av::shouldDropStaleFront(2, 24000, 24000, 2));
        assert(!levelup::av::shouldDropStaleFront(2, 27000, 28000, 2));
        assert(levelup::av::shouldDropStaleFront(3, 28000, 28000, 2));

        // q3: a 2-deep queue is never dropped; 3+ with a stale front drops down to 2.
        assert(!levelup::av::shouldDropStaleFront(2, 40000, 17000, 3));
        assert(!levelup::av::shouldDropStaleFront(3, 16999, 17000, 3));
        assert(levelup::av::shouldDropStaleFront(3, 17000, 17000, 3));
        assert(levelup::av::shouldDropStaleFront(4, 17000, 17000, 3));

        // Defaults unchanged for 9018 callers.
        assert(!levelup::av::shouldDropStaleFront(2, 16999));
        assert(levelup::av::shouldDropStaleFront(2, 17000));
    }

    // 4. Depth drop rule unchanged and replay guard unaffected.
    {
        EagerDropPolicy d;
        assert(d.excessToDrop(2) == 0);
        assert(d.excessToDrop(3) == 0);
        assert(d.excessToDrop(4) == 2);

        levelup::rtt::SrtpReplayGuard g;
        assert(!g.onFailure(0x5678, 26, 2000));
        for (int i = 0; i < 30; ++i) g.onFailure(0x5678, 26, 2000 + i);
        assert(g.onFailure(0x5678, 26, 2031));
    }

    std::cout << "test_rx_9019: ALL PASSED\n";
    return 0;
}
