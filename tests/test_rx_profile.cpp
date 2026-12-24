#include "levelup/rx_profile.hpp"

#include <cassert>
#include <iostream>
#include <thread>

int main() {
    levelup::rx::ArrivalClock clock;
    assert(clock.advance(100) == 0);
    assert(clock.advance(150) == 50);
    assert(clock.advance(130) == 0);
    assert(clock.advance(150) == 0);
    assert(clock.advance(151) == 1);
    const uint64_t big = uint64_t{1} << 35;
    assert(clock.advance(big) == big - 151);
    assert(clock.advance(big + 20) == 20);

    levelup::rx::Distribution dist;
    assert(dist.drain().count == 0);
    for (int i = 0; i < 95; ++i) dist.add(8);
    for (int i = 0; i < 4; ++i) dist.add(9);
    dist.add(1000000);
    const auto w = dist.drain();
    assert(w.count == 100 && w.p95 == 8 && w.p99 == 16);
    assert(dist.drain().p99 == 0);
    dist.add(0);
    assert(dist.drain().p99 == 1);
    dist.add(UINT32_MAX);
    assert(dist.drain().p99 == UINT32_MAX);

    levelup::rx::NackWindow nacks;
    for (uint16_t seq : {0, 63, 64, 65535, 0, 65535}) nacks.mark(seq);
    assert(nacks.drain() == 2);
    nacks.mark(0);
    assert(nacks.drain() == 0);

    levelup::rx::Peak peak;
    std::thread writer([&] {
        for (unsigned i = 0; i < 100000; ++i) {
            dist.add(i);
            peak.add(i);
        }
    });
    uint64_t total = 0;
    for (int i = 0; i < 1000; ++i) total += dist.drain().count;
    writer.join();
    assert(total + dist.drain().count == 100000);
    assert(peak.drain() == 99999 && peak.drain() == 0);
    std::cout << "test_rx_profile: ALL PASSED\n";
}
