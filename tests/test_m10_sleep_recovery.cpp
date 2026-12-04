// M10: 休眠唤醒后网络就绪探测、去抖、打断与瞬时错误判定单元测试
//
// 编译（host，Linux）：
//   g++ -std=c++20 -Wall -Wextra -Werror -DLEVELUP_HOST_TEST -DLEVELUP_NO_CURL -DLEVELUP_NO_RTC -Iapp/src tests/test_m10_sleep_recovery.cpp app/src/levelup/net_readiness.cpp -o t_m10

#include "levelup/exit_guard.hpp"
#include "levelup/net_readiness.hpp"

#include <atomic>
#include <cassert>
#include <cstdint>
#include <iostream>
#include <string>
#include <vector>

using namespace levelup;

namespace {

NetSnapshot makeSnap(NetConnState st, int raw = 4, uint32_t ip = 0x0A0000C0U) {
    NetSnapshot s;
    s.state = st;
    s.rawStatus = raw;
    s.ipv4 = (st == NetConnState::Connected) ? ip : 0;
    s.wifiStrength = (st == NetConnState::Connected) ? 3U : 0U;
    s.rawResult = (st == NetConnState::Offline) ? 0xD46EDU : 0U;
    return s;
}

} // namespace

int main() {
    // 1. No recent resume + already connected -> immediate Ready, 1 probe, 0 sleep, 0 wait callback.
    {
        resetSystemResumeStateForTest();
        int64_t fakeNow = 10000;
        int probeCount = 0;
        int sleepCount = 0;
        int waitCbCount = 0;

        WaitNetworkHooks hooks;
        hooks.nowSteadyMs = [&]() { return fakeNow; };
        hooks.sleepMs = [&](int ms) {
            ++sleepCount;
            fakeNow += ms;
        };
        hooks.probe = [&]() {
            ++probeCount;
            return makeSnap(NetConnState::Connected);
        };

        NetSnapshot last;
        WaitNetworkPolicy policy;
        const WaitNetworkStatus st = waitForNetworkReady(
            policy,
            nullptr,
            [&](const NetSnapshot&, int) { ++waitCbCount; },
            &last,
            &hooks);
        assert(st == WaitNetworkStatus::Ready);
        assert(probeCount == 1);
        assert(sleepCount == 0);
        assert(waitCbCount == 0);
        assert(last.state == NetConnState::Connected);
    }

    // 2. Offline -> Connecting -> Connected polling recovery.
    {
        resetSystemResumeStateForTest();
        int64_t fakeNow = 20000;
        int idx = 0;
        int sleepMsTotal = 0;
        int waitCbCount = 0;
        const std::vector<NetSnapshot> seq = {
            makeSnap(NetConnState::Offline, -1),
            makeSnap(NetConnState::Connecting, 2),
            makeSnap(NetConnState::Connected, 4),
        };

        WaitNetworkHooks hooks;
        hooks.nowSteadyMs = [&]() { return fakeNow; };
        hooks.sleepMs = [&](int ms) {
            sleepMsTotal += ms;
            fakeNow += ms;
        };
        hooks.probe = [&]() {
            const NetSnapshot s = seq[std::min<size_t>(seq.size() - 1, static_cast<size_t>(idx))];
            ++idx;
            return s;
        };

        NetSnapshot last;
        WaitNetworkPolicy policy;
        policy.pollIntervalMs = 200;
        const WaitNetworkStatus st = waitForNetworkReady(
            policy,
            nullptr,
            [&](const NetSnapshot&, int) { ++waitCbCount; },
            &last,
            &hooks);
        assert(st == WaitNetworkStatus::Ready);
        assert(idx == 3);
        assert(sleepMsTotal == 400);
        assert(waitCbCount == 2);
        assert(last.state == NetConnState::Connected);
    }

    // 3. Post-OnResume stale-connected window: settle + drop + 2 consecutive Connected polls required.
    {
        resetSystemResumeStateForTest();
        int64_t fakeNow = 50000;
        recordSystemResume(fakeNow);
        assert(resumeEpoch() == 1);
        assert(lastResumeSteadyMs() == 50000);
        assert(msSinceLastResume(50250) == 250);

        // Stale pre-sleep Connected -> drops Offline -> Connecting -> single Connected (not enough)
        // -> transient drop -> Connected -> Connected (2 consecutive required -> Ready!)
        const std::vector<NetSnapshot> seq = {
            makeSnap(NetConnState::Connected, 4),
            makeSnap(NetConnState::Offline, -1),
            makeSnap(NetConnState::Connecting, 1),
            makeSnap(NetConnState::Connected, 4),
            makeSnap(NetConnState::Connecting, 2),
            makeSnap(NetConnState::Connected, 4),
            makeSnap(NetConnState::Connected, 4),
        };
        int idx = 0;
        int64_t firstProbeTime = -1;
        int waitCbCount = 0;

        WaitNetworkHooks hooks;
        hooks.nowSteadyMs = [&]() { return fakeNow; };
        hooks.sleepMs = [&](int ms) { fakeNow += ms; };
        hooks.probe = [&]() {
            if (firstProbeTime < 0) {
                firstProbeTime = fakeNow;
            }
            const NetSnapshot s = seq[std::min<size_t>(seq.size() - 1, static_cast<size_t>(idx))];
            ++idx;
            return s;
        };

        WaitNetworkPolicy policy;
        policy.maxWaitMs = 12000;
        policy.pollIntervalMs = 200;
        policy.postResumeGuardWindowMs = 1500;
        policy.postResumeSettleMs = 400;
        policy.requiredStablePollsAfterResume = 2;

        NetSnapshot last;
        const WaitNetworkStatus st = waitForNetworkReady(
            policy,
            nullptr,
            [&](const NetSnapshot&, int) { ++waitCbCount; },
            &last,
            &hooks);
        assert(st == WaitNetworkStatus::Ready);
        assert(firstProbeTime >= 50400); // settle completed before first probe
        assert(idx == 7);
        assert(waitCbCount >= 1);
        assert(last.state == NetConnState::Connected);
    }

    // 4. Mid-wait cancellation returns Cancelled immediately.
    {
        resetSystemResumeStateForTest();
        int64_t fakeNow = 70000;
        std::atomic<bool> cancel{false};
        int probes = 0;

        WaitNetworkHooks hooks;
        hooks.nowSteadyMs = [&]() { return fakeNow; };
        hooks.sleepMs = [&](int ms) { fakeNow += ms; };
        hooks.probe = [&]() {
            ++probes;
            if (probes == 2) {
                cancel.store(true);
            }
            return makeSnap(NetConnState::Offline, -1);
        };

        WaitNetworkPolicy policy;
        policy.maxWaitMs = 12000;
        policy.pollIntervalMs = 200;
        const WaitNetworkStatus st =
            waitForNetworkReady(policy, &cancel, nullptr, nullptr, &hooks);
        assert(st == WaitNetworkStatus::Cancelled);
        assert(probes == 2);
    }

    // 5. Prolonged offline returns TimedOut.
    {
        resetSystemResumeStateForTest();
        int64_t fakeNow = 90000;
        int probes = 0;

        WaitNetworkHooks hooks;
        hooks.nowSteadyMs = [&]() { return fakeNow; };
        hooks.sleepMs = [&](int ms) { fakeNow += ms; };
        hooks.probe = [&]() {
            ++probes;
            return makeSnap(NetConnState::Connecting, 1);
        };

        WaitNetworkPolicy policy;
        policy.maxWaitMs = 1000;
        policy.pollIntervalMs = 200;
        NetSnapshot last;
        const WaitNetworkStatus st =
            waitForNetworkReady(policy, nullptr, nullptr, &last, &hooks);
        assert(st == WaitNetworkStatus::TimedOut);
        assert(probes == 6); // t=0,200,400,600,800,1000
        assert(last.state == NetConnState::Connecting);
    }

    // 6. Transient network error classification.
    {
        assert(isLikelyTransientNetworkError("Could not resolve host: client-api.yunshungame.com"));
        assert(isLikelyTransientNetworkError("SSL connect error"));
        assert(isLikelyTransientNetworkError("Operation timed out after 10001 milliseconds"));
        assert(isLikelyTransientNetworkError("Failed to connect to 1.2.3.4: Network is unreachable"));
        assert(isLikelyTransientNetworkError("Recv failure: Connection reset by peer"));
        assert(isLikelyTransientNetworkError("Empty reply from server"));
        assert(!isLikelyTransientNetworkError(""));
        assert(!isLikelyTransientNetworkError("code=1001 其他游戏运行中"));
        assert(!isLikelyTransientNetworkError("HTTP 400: bad parameter"));
        assert(!isLikelyTransientNetworkError("edge /launch JSON error: parse error"));
    }

    std::cout << "test_m10_sleep_recovery: ALL PASSED\n";
    return 0;
}
