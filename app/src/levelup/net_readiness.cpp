#include "levelup/net_readiness.hpp"

#include "levelup/exit_guard.hpp"

#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <thread>

#if defined(__SWITCH__) && !defined(LEVELUP_HOST_TEST)
#include <switch.h>
#endif

namespace levelup {

namespace {

std::string formatIpv4Nbo(uint32_t ipNbo) {
    uint8_t octets[4]{};
    std::memcpy(octets, &ipNbo, sizeof(octets));
    char buf[32];
    std::snprintf(buf,
                  sizeof(buf),
                  "%u.%u.%u.%u",
                  static_cast<unsigned>(octets[0]),
                  static_cast<unsigned>(octets[1]),
                  static_cast<unsigned>(octets[2]),
                  static_cast<unsigned>(octets[3]));
    return std::string(buf);
}

bool containsCaseInsensitive(std::string_view haystack, std::string_view needle) {
    if (needle.empty()) {
        return true;
    }
    if (haystack.size() < needle.size()) {
        return false;
    }
    for (size_t i = 0; i <= haystack.size() - needle.size(); ++i) {
        bool match = true;
        for (size_t j = 0; j < needle.size(); ++j) {
            if (std::tolower(static_cast<unsigned char>(haystack[i + j])) !=
                std::tolower(static_cast<unsigned char>(needle[j]))) {
                match = false;
                break;
            }
        }
        if (match) {
            return true;
        }
    }
    return false;
}

} // namespace

int64_t steadyMillisNow() {
    using namespace std::chrono;
    return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

NetSnapshot queryNetworkStatus() {
    NetSnapshot snap;
#if defined(__SWITCH__) && !defined(LEVELUP_HOST_TEST)
    NifmInternetConnectionType connType = NifmInternetConnectionType_WiFi;
    u32 wifiStrength = 0;
    NifmInternetConnectionStatus connStatus = NifmInternetConnectionStatus_ConnectingUnknown1;
    const Result rc = nifmGetInternetConnectionStatus(&connType, &wifiStrength, &connStatus);

    u32 ip = 0;
    const Result ipRc = nifmGetCurrentIpAddress(&ip);

    snap.wifiStrength = wifiStrength;
    snap.ipv4 = R_SUCCEEDED(ipRc) ? ip : 0;

    if (R_FAILED(rc)) {
        snap.state = NetConnState::Offline;
        snap.rawStatus = -1;
        snap.rawResult = rc;
        return snap;
    }

    snap.rawStatus = static_cast<int>(connStatus);
    snap.rawResult = 0;
    if (connStatus == NifmInternetConnectionStatus_Connected && R_SUCCEEDED(ipRc) && ip != 0) {
        snap.state = NetConnState::Connected;
    } else {
        snap.state = NetConnState::Connecting;
    }
#else
    snap.state = NetConnState::Connected;
    snap.rawStatus = 4;
    snap.ipv4 = 0x0100007F; // 127.0.0.1 in little-endian struct in_addr layout
    snap.wifiStrength = 3;
    snap.rawResult = 0;
#endif
    return snap;
}

bool isNetworkReady() {
    return queryNetworkStatus().state == NetConnState::Connected;
}

std::string describeNetworkSnapshot(const NetSnapshot& snap) {
    const char* stateStr = "unknown";
    switch (snap.state) {
    case NetConnState::Offline:
        stateStr = "offline";
        break;
    case NetConnState::Connecting:
        stateStr = "connecting";
        break;
    case NetConnState::Connected:
        stateStr = "connected";
        break;
    }
    char hexRc[16];
    std::snprintf(hexRc, sizeof(hexRc), "0x%x", static_cast<unsigned>(snap.rawResult));
    return std::string(stateStr) + "(raw=" + std::to_string(snap.rawStatus) +
           ",ip=" + formatIpv4Nbo(snap.ipv4) +
           ",sig=" + std::to_string(snap.wifiStrength) +
           ",rc=" + hexRc + ")";
}

WaitNetworkStatus waitForNetworkReady(const WaitNetworkPolicy& policy,
                                      const std::atomic<bool>* cancel,
                                      WaitProgressCallback onWait,
                                      NetSnapshot* lastSnapOut,
                                      const WaitNetworkHooks* hooks) {
    auto isCancelled = [cancel]() -> bool {
        return isExiting() || (cancel && cancel->load(std::memory_order_relaxed));
    };
    if (isCancelled()) {
        return WaitNetworkStatus::Cancelled;
    }

    const auto probeFn = (hooks && hooks->probe) ? hooks->probe : queryNetworkStatus;
    const auto nowFn = (hooks && hooks->nowSteadyMs) ? hooks->nowSteadyMs : steadyMillisNow;
    const auto sleepFn = (hooks && hooks->sleepMs)
                             ? hooks->sleepMs
                             : [](int ms) {
                                   if (ms > 0) {
                                       std::this_thread::sleep_for(std::chrono::milliseconds(ms));
                                   }
                               };

    auto sleepCancelable = [&](int totalMs) -> bool {
        int remaining = totalMs;
        while (remaining > 0) {
            if (isCancelled()) {
                return false;
            }
            const int step = std::min(remaining, 100);
            sleepFn(step);
            remaining -= step;
            if (isCancelled()) {
                return false;
            }
        }
        return true;
    };

    const int64_t startMs = nowFn();
    const int64_t deadlineMs = startMs + std::max(0, policy.maxWaitMs);
    const int64_t sinceResume = msSinceLastResume(startMs);
    const bool recentlyResumed =
        (sinceResume >= 0 && sinceResume < policy.postResumeGuardWindowMs);
    const int requiredStable =
        recentlyResumed ? std::max(1, policy.requiredStablePollsAfterResume) : 1;

    // Right after Horizon OnResume, nifm can temporarily report stale pre-sleep Connected
    // state for a few hundred ms before Wi-Fi re-association begins; settle briefly first.
    if (recentlyResumed && policy.postResumeSettleMs > 0 && sinceResume < policy.postResumeSettleMs) {
        const int settleWant = static_cast<int>(policy.postResumeSettleMs - sinceResume);
        const int settleBounded = std::min(settleWant, std::max(0, policy.maxWaitMs));
        if (settleBounded > 0) {
            if (onWait) {
                NetSnapshot pendingSnap;
                pendingSnap.state = NetConnState::Connecting;
                pendingSnap.rawStatus = 0;
                onWait(pendingSnap, 0);
                if (isCancelled()) {
                    return WaitNetworkStatus::Cancelled;
                }
            }
            if (!sleepCancelable(settleBounded)) {
                return WaitNetworkStatus::Cancelled;
            }
        }
    }

    int stableCount = 0;
    const int pollInterval = std::max(1, policy.pollIntervalMs);

    while (true) {
        if (isCancelled()) {
            return WaitNetworkStatus::Cancelled;
        }
        const NetSnapshot snap = probeFn();
        if (lastSnapOut) {
            *lastSnapOut = snap;
        }
        const int64_t curMs = nowFn();
        const int elapsed = static_cast<int>(std::max<int64_t>(0, curMs - startMs));

        if (snap.state == NetConnState::Connected) {
            ++stableCount;
            if (stableCount >= requiredStable) {
                return WaitNetworkStatus::Ready;
            }
        } else {
            stableCount = 0;
        }

        if (onWait) {
            onWait(snap, elapsed);
            if (isCancelled()) {
                return WaitNetworkStatus::Cancelled;
            }
        }

        if (curMs >= deadlineMs) {
            return WaitNetworkStatus::TimedOut;
        }

        const int64_t rem = deadlineMs - curMs;
        const int step = static_cast<int>(std::min<int64_t>(pollInterval, rem));
        if (!sleepCancelable(step)) {
            return WaitNetworkStatus::Cancelled;
        }
    }
}

bool isLikelyTransientNetworkError(std::string_view err) {
    if (err.empty()) {
        return false;
    }
    static constexpr std::string_view kPatterns[] = {
        "could not resolve",
        "couldn't resolve",
        "couldn't connect",
        "failed to connect",
        "timed out",
        "timeout",
        "ssl connect",
        "recv failure",
        "send failure",
        "connection reset",
        "empty reply",
        "network is unreachable",
        "no route to host",
        "socket",
        "peer certificate",
        "connection refused",
        "ssl_connect",
    };
    for (const auto pat : kPatterns) {
        if (containsCaseInsensitive(err, pat)) {
            return true;
        }
    }
    return false;
}

} // namespace levelup
