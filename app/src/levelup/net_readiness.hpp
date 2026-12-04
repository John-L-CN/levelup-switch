#pragma once

#include <atomic>
#include <cstdint>
#include <functional>
#include <string>
#include <string_view>

namespace levelup {

enum class NetConnState {
    Offline,
    Connecting,
    Connected,
};

struct NetSnapshot {
    NetConnState state = NetConnState::Connected;
    int rawStatus = 4;
    uint32_t ipv4 = 0;        // network byte order (struct in_addr layout)
    uint32_t wifiStrength = 0; // 0..3 bars
    uint32_t rawResult = 0;   // libnx Result when nifm call fails
};

enum class WaitNetworkStatus {
    Ready,
    Cancelled,
    TimedOut,
};

struct WaitNetworkPolicy {
    int maxWaitMs = 12000;
    int pollIntervalMs = 200;
    int postResumeGuardWindowMs = 1500;
    int postResumeSettleMs = 400;
    int requiredStablePollsAfterResume = 2;
};

struct WaitNetworkHooks {
    std::function<NetSnapshot()> probe;
    std::function<int64_t()> nowSteadyMs;
    std::function<void(int)> sleepMs;
};

using WaitProgressCallback = std::function<void(const NetSnapshot& snap, int elapsedMs)>;

int64_t steadyMillisNow();
NetSnapshot queryNetworkStatus();
bool isNetworkReady();
std::string describeNetworkSnapshot(const NetSnapshot& snap);

WaitNetworkStatus waitForNetworkReady(const WaitNetworkPolicy& policy,
                                      const std::atomic<bool>* cancel = nullptr,
                                      WaitProgressCallback onWait = nullptr,
                                      NetSnapshot* lastSnapOut = nullptr,
                                      const WaitNetworkHooks* hooks = nullptr);

bool isLikelyTransientNetworkError(std::string_view err);

} // namespace levelup
