#include <cassert>
#include <cstdint>

#include "streaming/av_pacing.hpp"

int main() {
    using levelup::av::EagerDropPolicy;

    EagerDropPolicy policy;
    assert(!policy.ageEnabled);
    assert(!policy.dropAged(2, 16667));
    assert(!policy.dropAged(2, 100000));

    policy.ageEnabled = true;
    assert(!policy.dropAged(0, 16667));
    assert(!policy.dropAged(1, 16667));
    assert(!policy.dropAged(2, 16666));
    assert(!policy.dropAged(2, 16667));
    assert(!policy.dropAged(2, 16668));
    assert(!policy.dropAged(2, 100000));
    assert(!policy.dropAged(3, 16666));
    assert(policy.dropAged(3, 16667));
    assert(policy.dropAged(3, 16668));
    assert(policy.dropAged(4, 16667));

    policy.ageEnabled = false;
    assert(!policy.dropAged(3, 16667));

    return 0;
}
