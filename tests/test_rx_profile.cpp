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
    assert(w.totalUs == 95u * 8u + 4u * 9u + 1000000u);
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

    // First-loss ring: buckets rotate once per second, snapshot keeps the
    // seconds before the first evidence, and only the first trigger is kept.
    {
        using namespace levelup::rx;
        LossRing ring;
        ring.reset();
        const uint64_t s = 1'000'000;
        ring.notePacket(s, 1000, 10, 20);
        ring.notePacket(s + 100'000'000, 500, 5, 30);
        ring.noteEagain(s + 200'000'000);
        ring.noteBatch(s + 300'000'000, 2, false);
        ring.noteNack(s + 400'000'000, 1, 3);
        ring.noteVideoCallback(s + 500'000'000, 7, 9);
        ring.noteTrackCallback(s + 600'000'000, 11);
        ring.noteFionRead(s + 700'000'000, 4096);

        const uint64_t s1 = s + LossRing::kSecondNs;
        ring.notePacket(s1 + 10, 1200, 50, 70);
        ring.notePollWait(s1 + 20, 100, false);
        const uint64_t s2 = s + 2 * LossRing::kSecondNs;
        ring.notePacket(s2 + 10, 1300, 80, 90);
        ring.noteBatch(s2 + 20, 1, true);

        LossSnapshot snap;
        assert(!ring.takeSnapshot(snap));
        ring.markEvidence(s2 + 30);
        // A second trigger must not replace the captured snapshot.
        ring.markEvidence(s2 + 40);
        ring.markEvidence(s2 + 50);
        // takeSnapshot returns the last captured snapshot once.
        assert(ring.takeSnapshot(snap));
        assert(snap.count == 3);
        assert(snap.buckets[0].packets == 2 && snap.buckets[0].bytes == 1500);
        assert(snap.buckets[0].eagain == 1 && snap.buckets[0].batches == 1);
        assert(snap.buckets[0].nackCalls == 1 && snap.buckets[0].nackSeqs == 3);
        assert(snap.buckets[0].lockWaitMaxUs == 7 && snap.buckets[0].videoCbMaxUs == 9);
        assert(snap.buckets[0].trackCbMaxUs == 11 && snap.buckets[0].fionReadBytes == 4096);
        assert(snap.buckets[1].packets == 1 && snap.buckets[1].pollRounds == 1);
        assert(snap.buckets[2].packets == 1 && snap.buckets[2].capHits == 1);
        assert(snap.triggerNs == s2 + 30);
        assert(!ring.takeSnapshot(snap));

        ring.reset();
        ring.markEvidence(s + 3 * LossRing::kSecondNs);
        assert(ring.takeSnapshot(snap));
        assert(snap.count == 1);
        assert(snap.buckets[0].packets == 0);
    }

    std::cout << "test_rx_profile: ALL PASSED\n";
}
