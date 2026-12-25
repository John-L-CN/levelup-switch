#include "streaming/av_pacing.hpp"

#include <cassert>
#include <iostream>
#include <string>

using levelup::av::EagerDropPolicy;
using levelup::av::LlMode;

int main() {
    // 1. 9018 default is Capped; flags restore the older policies.
    {
        assert(levelup::av::selectLlMode(false, false, false) == LlMode::Capped);
        assert(levelup::av::selectLlMode(false, false, true) == LlMode::Eager);
        assert(levelup::av::selectLlMode(false, true, false) == LlMode::Reserve);
        assert(levelup::av::selectLlMode(true, false, false) == LlMode::Legacy);
        assert(std::string(levelup::av::llModeName(LlMode::Capped)) == "capped");
    }

    // 2. Age cap is one 60 Hz frame period and only applies while 2+ frames are queued.
    {
        assert(EagerDropPolicy::kMaxQueueAgeUs == 17000);
        assert(!levelup::av::shouldDropStaleFront(0, 20000));
        assert(!levelup::av::shouldDropStaleFront(1, 20000));
        assert(!levelup::av::shouldDropStaleFront(2, 0));
        assert(!levelup::av::shouldDropStaleFront(2, 16999));
        assert(levelup::av::shouldDropStaleFront(2, 17000));
        assert(levelup::av::shouldDropStaleFront(3, 25000));
        assert(levelup::av::shouldDropStaleFront(4, 33000));
    }

    // 3. Depth cap still applies after age drops (excessToDrop on 4 -> 2, on >=4).
    {
        EagerDropPolicy p;
        assert(p.excessToDrop(1) == 0);
        assert(p.excessToDrop(3) == 0);
        assert(p.excessToDrop(4) == 2);
    }

    std::cout << "test_rx_9018: ALL PASSED\n";
    return 0;
}
