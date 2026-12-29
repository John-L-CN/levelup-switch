// Read-only HTTP server that exposes a single log file to the local network.
//
// Only clients in private IPv4 ranges (10/8, 172.16/12, 192.168/16) or
// loopback are served, and the server only starts when a dedicated key file
// holds a 64 digit hex key.  See log_http.cpp for the full behaviour.
#pragma once

#include <pthread.h>
#include <cstdio>

#include <atomic>
#include <cstddef>
#include <string>

namespace levelup {

class LogHttp {
public:
    // Length of the hex key stored in the key file.
    static constexpr size_t kKeyLen = 64;

    LogHttp() = default;
    ~LogHttp();

    LogHttp(const LogHttp&) = delete;
    LogHttp& operator=(const LogHttp&) = delete;

    // Starts the background server on TCP 18080.
    // Returns false and leaves the server stopped when:
    //   * keyPath is missing or does not contain a 64 digit hex key
    //     (one trailing "\n" / "\r\n" is tolerated),
    //   * the listening socket cannot be created,
    //   * the worker thread cannot be created.
    // Meant to be called from the control thread; never call start() and stop()
    // concurrently.
    // Borrow the writer's update stream until stop() has joined the worker.
    bool start(FILE* log, const char* keyPath);

    // Stops the server and joins the worker thread.  Idempotent.
    void stop();

    // Frees the listening socket while a stream owns the client's limited
    // socket buffers, then restores the same listener afterwards.
    void suspendForStream();
    bool resumeAfterStream();

    bool running() const { return running_.load(std::memory_order_acquire); }
#ifdef LEVELUP_RX_PROFILE
    const char* takeFailure();
#endif
    const char* startStatus() const { return started_ && !running() ? "listener stopped" : status_; }

private:
    static void* threadEntry(void* self);
    void serve();

    pthread_t thread_{};
    const char* status_ = "levelup.log unavailable";
    FILE* log_ = nullptr;
    int listenFd_ = -1;
    char key_[kKeyLen + 1] = {0};  // normalized lowercase hex, never logged
    std::atomic<bool> running_{false};
    bool started_ = false;         // touched by the control thread only
    bool suspended_ = false;
    FILE* resumeLog_ = nullptr;
    std::string keyPath_;
};

void suspendLogHttpForStream();
void resumeLogHttpAfterStream();

}  // namespace levelup
