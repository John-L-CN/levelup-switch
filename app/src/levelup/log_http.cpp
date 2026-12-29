// LevelUp log downloads and opt-in RX package uploads.
//
// Design notes:
//   * Single background thread (pthread_create, no exceptions needed anywhere).
//   * Non-blocking sockets + poll(); every wait is bounded by a deadline and
//     re-checks running_ so stop() joins promptly.
//   * SIGPIPE never kills the process (MSG_NOSIGNAL / SO_NOSIGPIPE and a
//     per-thread SIGPIPE block).
//   * The bearer key is read once in start(), compared in constant time and
//     never written to any log or output.
//   * GET snapshots the active log stream without reopening the SD file.
#include "log_http.hpp"
#include "lan_update.hpp"
#include "levelup/log.hpp"

#include <arpa/inet.h>
#include <errno.h>
#include <limits.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#ifdef __SWITCH__
#include <sys/ioctl.h>
#include <sys/lock.h>
#endif
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

#ifndef O_CLOEXEC
#define O_CLOEXEC 0
#endif

// Only this file path is ever served, regardless of what the request asks for.
namespace levelup {
namespace {

constexpr uint16_t kPort = 18080;
constexpr int kListenBacklog = 8;
constexpr int kPollSliceMs = 100;        // upper bound on stop() latency
constexpr int kRequestTimeoutMs = 5000;  // request head must arrive by then
constexpr int kSendTimeoutMs = 15000;    // response must be on the wire by then
constexpr size_t kMaxRequestBytes = 4096;
constexpr size_t kMaxHeaderCount = 32;
constexpr size_t kIoChunk = 8192;
constexpr char kLogTarget[] = "/levelup.log";

// libnx does not reliably support O_CLOEXEC, so the Switch build opens the key
// and log files with a bare O_RDONLY.
#if defined(__SWITCH__)
constexpr int kOpenReadFlags = O_RDONLY;
#else
constexpr int kOpenReadFlags = O_RDONLY | O_CLOEXEC;
#endif

#ifdef MSG_DONTWAIT
constexpr int kRecvFlags = MSG_DONTWAIT;
#else
constexpr int kRecvFlags = 0;
#endif
#if defined(MSG_NOSIGNAL) && !defined(__SWITCH__)
constexpr int kSendFlags = MSG_NOSIGNAL | kRecvFlags;
#else
constexpr int kSendFlags = kRecvFlags;
#endif

#ifdef LEVELUP_RX_PROFILE
std::atomic<const char*> lastFailure{nullptr};
#endif

void noteHttpFailure(const char* stage) {
#ifdef LEVELUP_RX_PROFILE
    lastFailure.store(stage, std::memory_order_relaxed);
#else
    (void)stage;
#endif
}

// ------------------------------------------------------------------ helpers

int64_t monotonicMs() {
    struct timespec ts;
    ts.tv_sec = 0;
    ts.tv_nsec = 0;
    ::clock_gettime(CLOCK_MONOTONIC, &ts);
    return static_cast<int64_t>(ts.tv_sec) * 1000 +
           static_cast<int64_t>(ts.tv_nsec / 1000000);
}

void secureZero(void* data, size_t len) {
    volatile unsigned char* p = static_cast<volatile unsigned char*>(data);
    for (size_t i = 0; i < len; ++i) p[i] = 0;
}

char lowerAscii(char c) {
    return (c >= 'A' && c <= 'Z') ? static_cast<char>(c - 'A' + 'a') : c;
}

bool isHexDigit(char c) {
    return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
}

bool isTchar(char c) {
    if ((c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')) {
        return true;
    }
    switch (c) {
        case '!': case '#': case '$': case '%': case '&': case '\'': case '*':
        case '+': case '-': case '.': case '^': case '_': case '`': case '|':
        case '~':
            return true;
        default:
            return false;
    }
}

// Case-insensitive (ASCII) comparison of text[0..len) against a lowercase
// literal; true only when the literal has exactly that length.
bool equalsLiteral(const char* text, size_t len, const char* literal) {
    for (size_t i = 0; i < len; ++i) {
        if (literal[i] == '\0') return false;
        if (lowerAscii(text[i]) != literal[i]) return false;
    }
    return literal[len] == '\0';
}

bool setNonBlocking(int fd) {
#ifdef __SWITCH__
    int enable = 1;
    if (::ioctl(fd, FIONBIO, &enable) == 0) return true;
#endif
    const int flags = ::fcntl(fd, F_GETFL, 0);
    if (flags < 0) return false;
    return ::fcntl(fd, F_SETFL, flags | O_NONBLOCK) == 0;
}

// Only loopback and RFC1918 private peers are served.
bool isPrivatePeer(const struct sockaddr_in& peer) {
    const uint32_t ip = ntohl(static_cast<uint32_t>(peer.sin_addr.s_addr));
    if ((ip >> 24) == 127u) return true;    // 127.0.0.0/8   loopback
    if ((ip >> 24) == 10u) return true;     // 10.0.0.0/8
    if ((ip >> 20) == 0xAC1u) return true;  // 172.16.0.0/12
    if ((ip >> 16) == 0xC0A8u) return true; // 192.168.0.0/16
    return false;
}

// Reads keyPath into `out` (LogHttp::kKeyLen lowercase hex digits + NUL).
// The file must hold exactly 64 hex digits, optionally followed by one
// "\n" or "\r\n".
bool loadKey(const char* keyPath, char* out) {
    if (keyPath == nullptr || keyPath[0] == '\0') return false;
    const int fd = ::open(keyPath, kOpenReadFlags);
    if (fd < 0) return false;

    // One spare byte beyond "64 digits + \r\n" so that a key file holding
    // 64 hex digits, a CRLF and any trailing garbage is rejected instead of
    // being silently truncated to the accepted prefix.
    char buf[LogHttp::kKeyLen + 3];
    size_t used = 0;
    bool readOk = true;
    while (used < sizeof(buf)) {
        const ssize_t n = ::read(fd, buf + used, sizeof(buf) - used);
        if (n < 0) {
            if (errno == EINTR) continue;
            readOk = false;
            break;
        }
        if (n == 0) break;
        used += static_cast<size_t>(n);
    }
    ::close(fd);
    if (!readOk) return false;

    if (used > 0 && buf[used - 1] == '\n') {
        --used;
        if (used > 0 && buf[used - 1] == '\r') --used;
    }
    if (used != LogHttp::kKeyLen) return false;
    for (size_t i = 0; i < used; ++i) {
        if (!isHexDigit(buf[i])) return false;
        out[i] = lowerAscii(buf[i]);
    }
    out[used] = '\0';
    secureZero(buf, sizeof(buf));
    return true;
}

// ------------------------------------------------------------ socket waiting

// Waits for `events` on fd until untilMs, in kPollSliceMs slices.
// Returns false on timeout, error or when the server is being stopped.
bool waitEvent(const std::atomic<bool>& running, int fd, short events, int64_t untilMs) {
    for (;;) {
        if (!running.load(std::memory_order_acquire)) return false;
        const int64_t now = monotonicMs();
        if (now >= untilMs) return false;
        int slice = static_cast<int>(untilMs - now);
        if (slice > kPollSliceMs) slice = kPollSliceMs;

        struct pollfd pfd;
        pfd.fd = fd;
        pfd.events = events;
        pfd.revents = 0;
        const int rc = ::poll(&pfd, 1, slice);
        if (rc > 0) return (pfd.revents & (events | POLLERR | POLLHUP)) != 0;
        if (rc == 0) continue;          // slice elapsed: re-check deadline/state
        if (errno == EINTR) continue;
        return false;
    }
}

bool sendAll(int fd, const char* data, size_t len, int64_t deadlineMs,
             const std::atomic<bool>& running) {
    size_t sent = 0;
    while (sent < len) {
        if (!running.load(std::memory_order_acquire)) return false;
        if (monotonicMs() >= deadlineMs) return false;
        const ssize_t n = ::send(fd, data + sent, len - sent, kSendFlags);
        if (n > 0) {
            sent += static_cast<size_t>(n);
            continue;
        }
        if (n < 0 && errno == EINTR) continue;
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            if (!waitEvent(running, fd, POLLOUT, deadlineMs)) return false;
            continue;
        }
        noteHttpFailure("send");
        return false;  // peer gone or hard error
    }
    return true;
}

bool sendChunk(int fd, const char* data, size_t len, int64_t deadlineMs,
               const std::atomic<bool>& running) {
    char prefix[32];
    const int n = ::snprintf(prefix, sizeof(prefix), "%zx\r\n", len);
    if (n <= 0 || static_cast<size_t>(n) >= sizeof(prefix)) return false;
    if (!sendAll(fd, prefix, static_cast<size_t>(n), deadlineMs, running)) return false;
    if (!sendAll(fd, data, len, deadlineMs, running)) return false;
    return sendAll(fd, "\r\n", 2, deadlineMs, running);
}

// Empty-body response with the fixed security headers (no CORS, no caching).
bool sendStatus(int fd, int status, const char* reason, const char* extraHeaders,
                int64_t deadlineMs, const std::atomic<bool>& running) {
    char head[512];
    const int n = ::snprintf(head, sizeof(head),
                             "HTTP/1.1 %d %s\r\n"
                             "Content-Length: 0\r\n"
                             "%s"
                             "Cache-Control: no-store\r\n"
                             "X-Content-Type-Options: nosniff\r\n"
                             "Connection: close\r\n"
                             "\r\n",
                             status, reason, extraHeaders);
    if (n <= 0 || static_cast<size_t>(n) >= sizeof(head)) return false;
    return sendAll(fd, head, static_cast<size_t>(n), deadlineMs, running);
}

// Half-close and drop whatever the client still sent, so the kernel does not
// reset the connection before the response is delivered.
void closeGracefully(int fd) {
    ::shutdown(fd, SHUT_WR);
    char sink[256];
    for (int i = 0; i < 4; ++i) {
        const ssize_t n = ::recv(fd, sink, sizeof(sink), kRecvFlags);
        if (n > 0) continue;
        if (n < 0 && errno == EINTR) continue;
        break;  // EOF, EAGAIN (nothing pending) or error
    }
}

// ------------------------------------------------------------ request parsing

struct RequestInfo {
#if defined(LEVELUP_RX_PROFILE) || defined(LEVELUP_LAN_TEST)
    bool isUpload = false;
    UploadHeaders upload;
#endif
    bool authSeen = false;
    bool authOk = false;
    bool rangeSeen = false;
    bool rangeBad = false;
    bool methodIsGet = false;
    bool pathIsLog = false;
    uint64_t rangeStart = 0;
};

// Returns 0 when the head parsed cleanly, otherwise the HTTP status to answer.
int parseHead(const char* head, size_t headLen, const char* key, RequestInfo* out);

// Constant-time comparison against the stored key.  Every early exit depends on
// client supplied bytes only, never on the secret.
bool checkBearer(const char* value, size_t len, const char* key) {
    constexpr size_t kScheme = 6;  // "bearer"
    if (len <= kScheme + 1) return false;
    if (!equalsLiteral(value, kScheme, "bearer")) return false;
    if (value[kScheme] != ' ') return false;

    const char* token = value + kScheme + 1;
    const size_t tokenLen = len - kScheme - 1;
    if (tokenLen != LogHttp::kKeyLen) return false;

    char normalized[LogHttp::kKeyLen];
    for (size_t i = 0; i < tokenLen; ++i) {
        if (!isHexDigit(token[i])) return false;
        normalized[i] = lowerAscii(token[i]);
    }
    volatile unsigned char diff = 0;
    for (size_t i = 0; i < tokenLen; ++i) {
        diff = static_cast<unsigned char>(
            diff | static_cast<unsigned char>(normalized[i] ^ key[i]));
    }
    const bool ok = (diff == 0);
    secureZero(normalized, sizeof(normalized));
    return ok;
}

// Accepts exactly "bytes=N-".  Anything else is reported as bad so that the
// caller answers 416 with "Content-Range: bytes */<size>".
bool parseRange(const char* value, size_t len, uint64_t* start) {
    if (len < 8) return false;
    if (!equalsLiteral(value, 5, "bytes") || value[5] != '=') return false;
    if (value[len - 1] != '-') return false;
    const size_t digits = len - 7;
    if (digits == 0 || digits > 18) return false;  // 18 digits cannot overflow
    uint64_t n = 0;
    for (size_t i = 0; i < digits; ++i) {
        const char c = value[6 + i];
        if (c < '0' || c > '9') return false;
        n = n * 10u + static_cast<uint64_t>(c - '0');
    }
    *start = n;
    return true;
}

// METHOD SP TARGET SP HTTP/1.1 -- strict, no room for smuggling.
bool parseRequestLine(const char* line, size_t len, RequestInfo* out) {
    size_t sp1 = 0;
    while (sp1 < len && line[sp1] != ' ') ++sp1;
    if (sp1 == 0 || sp1 >= len) return false;
    size_t sp2 = sp1 + 1;
    while (sp2 < len && line[sp2] != ' ') ++sp2;
    if (sp2 >= len || sp2 == sp1 + 1) return false;

    for (size_t i = 0; i < sp1; ++i) {
        if (!isTchar(line[i])) return false;
    }
    const char* target = line + sp1 + 1;
    const size_t targetLen = sp2 - sp1 - 1;
    const char* version = line + sp2 + 1;
    const size_t versionLen = len - sp2 - 1;
    if (versionLen != 8 || !equalsLiteral(version, versionLen, "http/1.1")) return false;

    out->methodIsGet = equalsLiteral(line, sp1, "get");
#if defined(LEVELUP_RX_PROFILE) || defined(LEVELUP_LAN_TEST)
    constexpr char put[] = "PUT /update HTTP/1.1";
    out->isUpload = len == sizeof(put) - 1 && ::memcmp(line, put, len) == 0;
#endif
    const size_t logLen = sizeof(kLogTarget) - 1;
    out->pathIsLog = (targetLen == logLen) && (::memcmp(target, kLogTarget, logLen) == 0);
    return true;
}

int parseHead(const char* head, size_t headLen, const char* key, RequestInfo* out) {
    size_t pos = 0;
    bool wantRequestLine = true;
    size_t headerCount = 0;

    while (pos < headLen) {
        const size_t remaining = headLen - pos;
        size_t lineLen = 0;
        while (lineLen + 1 < remaining &&
               !(head[pos + lineLen] == '\r' && head[pos + lineLen + 1] == '\n')) {
            ++lineLen;
        }
        if (lineLen + 1 >= remaining) return 400;  // unterminated line

        const char* line = head + pos;
        pos += lineLen + 2;
        for (size_t i = 0; i < lineLen; ++i) {
            if (line[i] == '\r' || line[i] == '\n') return 400;  // bare CR/LF
        }

        if (wantRequestLine) {
            wantRequestLine = false;
            if (!parseRequestLine(line, lineLen, out)) return 400;
            continue;
        }
        if (lineLen == 0) return 0;  // blank line ends the header block
        if (++headerCount > kMaxHeaderCount) return 431;

        // name ":" OWS value OWS, with no whitespace allowed before the colon.
        size_t colon = 0;
        while (colon < lineLen && line[colon] != ':') ++colon;
        if (colon == 0 || colon == lineLen) return 400;
        for (size_t i = 0; i < colon; ++i) {
            if (!isTchar(line[i])) return 400;
        }
        const char* value = line + colon + 1;
        size_t valueLen = lineLen - colon - 1;
        while (valueLen > 0 && (value[0] == ' ' || value[0] == '\t')) {
            ++value;
            --valueLen;
        }
        while (valueLen > 0 && (value[valueLen - 1] == ' ' || value[valueLen - 1] == '\t')) {
            --valueLen;
        }

        if (equalsLiteral(line, colon, "authorization")) {
            if (out->authSeen) return 400;  // duplicated header
            out->authSeen = true;
            out->authOk = checkBearer(value, valueLen, key);
        } else if (equalsLiteral(line, colon, "range")) {
            if (out->rangeSeen) return 400;  // duplicated header
            out->rangeSeen = true;
            out->rangeBad = !parseRange(value, valueLen, &out->rangeStart);
#if defined(LEVELUP_RX_PROFILE) || defined(LEVELUP_LAN_TEST)
        } else if (out->isUpload) {
            if (equalsLiteral(line, colon, "transfer-encoding")) return 400;
            std::string* field = nullptr;
            if (equalsLiteral(line, colon, "content-length")) field = &out->upload.length;
            if (equalsLiteral(line, colon, "x-version")) field = &out->upload.version;
            if (equalsLiteral(line, colon, "x-sha256")) field = &out->upload.sha;
            if (equalsLiteral(line, colon, "x-signature")) field = &out->upload.signature;
            if (field) {
                if (!field->empty() || !valueLen) return 400;
                field->assign(value, valueLen);
            }
#endif
        }
    }
    return 400;
}

// Returns the length of the head including the final "\r\n\r\n", or 0.
size_t findHeadEnd(const char* buf, size_t used) {
    for (size_t i = 0; i + 3 < used; ++i) {
        if (buf[i] == '\r' && buf[i + 1] == '\n' && buf[i + 2] == '\r' &&
            buf[i + 3] == '\n') {
            return i + 4;
        }
    }
    return 0;
}

// --------------------------------------------------------------- connection

struct LiveLogLock {
    FILE* f;
    explicit LiveLogLock(FILE* p) : f(p) {
#ifdef __SWITCH__
        // devkitA64 newlib exposes the recursive stdio lock but no flockfile symbol.
        __lock_acquire_recursive(f->_lock);
#else
        flockfile(f);
#endif
    }
    ~LiveLogLock() {
#ifdef __SWITCH__
        __lock_release_recursive(f->_lock);
#else
        funlockfile(f);
#endif
    }
    LiveLogLock(const LiveLogLock&) = delete;
    LiveLogLock& operator=(const LiveLogLock&) = delete;
};

bool liveLogSize(FILE* log, uint64_t& size) {
    if (log == nullptr) return false;
    LiveLogLock lock(log);

    if (fflush(log) != 0) {
        clearerr(log);
        return false;
    }
    if (fseek(log, 0, SEEK_END) != 0) {
        clearerr(log);
        return false;
    }

    const long pos = ftell(log);
    if (pos < 0) {
        clearerr(log);
        return false;
    }

    size = static_cast<uint64_t>(pos);
    return true;
}

ssize_t readLiveLog(FILE* log, uint64_t offset, char* dst, size_t count) {
    if (log == nullptr) return -1;
    if (count == 0) return 0;
    if (dst == nullptr) return -1;
    if (count > kIoChunk) return -1;

    LiveLogLock lock(log);

    if (offset > static_cast<uint64_t>(LONG_MAX)) {
        clearerr(log);
        return -1;
    }

    if (fflush(log) != 0) {
        clearerr(log);
        return -1;
    }

    if (fseek(log, static_cast<long>(offset), SEEK_SET) != 0) {
        (void)fseek(log, 0, SEEK_END);
        clearerr(log);
        return -1;
    }

    const size_t got = fread(dst, 1, count, log);
    const bool read_failed = (ferror(log) != 0);
    if (read_failed) clearerr(log);

    if (fseek(log, 0, SEEK_END) != 0) {
        clearerr(log);
        return -1;
    }
    if (read_failed) {
        clearerr(log);
        return -1;
    }

    return static_cast<ssize_t>(got);
}

void handleConnection(int fd, FILE* log, const char* key,
                      const std::atomic<bool>& running) {
#ifndef MSG_DONTWAIT
    if (!setNonBlocking(fd)) {
        noteHttpFailure("nonblock");
        return;
    }
#endif
#if defined(SO_NOSIGPIPE)
    const int one = 1;
    ::setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
#endif

    // One buffer, reused: the request head is read into it first (strictly
    // capped at kMaxRequestBytes) and the file body is read into it after.
    char io[kIoChunk];
    static_assert(sizeof(io) >= kMaxRequestBytes, "I/O buffer smaller than the head cap");
    constexpr size_t kHeadCap = kMaxRequestBytes;

    size_t used = 0;
    size_t headLen = 0;
    const int64_t requestDeadline = monotonicMs() + kRequestTimeoutMs;
    while (used < kHeadCap) {
        if (!running.load(std::memory_order_acquire)) return;
        if (monotonicMs() >= requestDeadline) return;
        if (!waitEvent(running, fd, POLLIN, requestDeadline)) {
            noteHttpFailure("poll");
            return;
        }
        const ssize_t n = ::recv(fd, io + used, kHeadCap - used, kRecvFlags);
        if (n > 0) {
            used += static_cast<size_t>(n);
            headLen = findHeadEnd(io, used);
            if (headLen != 0) break;
            continue;
        }
        if (n == 0) return;  // client closed
        if (errno == EINTR) continue;
        if (errno == EAGAIN || errno == EWOULDBLOCK) continue;
        noteHttpFailure("recv");
        return;
    }

    const int64_t sendDeadline = monotonicMs() + kSendTimeoutMs;
    if (headLen == 0) {
        if (used == kHeadCap) {
            sendStatus(fd, 431, "Request Header Fields Too Large", "", sendDeadline, running);
        }
        return;
    }

    RequestInfo info;
    const int status = parseHead(io, headLen, key, &info);
    if (status != 0) {
        const char* reason = (status == 431) ? "Request Header Fields Too Large"
                                             : "Bad Request";
        sendStatus(fd, status, reason, "", sendDeadline, running);
        return;
    }
    if (!info.authSeen || !info.authOk) {
        sendStatus(fd, 401, "Unauthorized", "WWW-Authenticate: Bearer realm=\"levelup\"\r\n",
                   sendDeadline, running);
        return;
    }
#if defined(LEVELUP_RX_PROFILE) || defined(LEVELUP_LAN_TEST)
    if (info.isUpload) {
        if (info.rangeSeen) {
            sendStatus(fd, 400, "Bad Request", "", sendDeadline, running);
            return;
        }
        char updateKey[65] = {};
        if (!loadKey("sdmc:/switch/levelup-nx/lan-update.key", updateKey) ||
            ::strcmp(updateKey, key) == 0) {
            secureZero(updateKey, sizeof(updateKey));
            sendStatus(fd, 403, "Forbidden", "", sendDeadline, running);
            return;
        }
        const size_t residualLen = used - headLen;
        size_t residualPos = 0;
        const int64_t totalDeadline = monotonicMs() + 90000;
        int64_t idleDeadline = monotonicMs() + 5000;

        levelup::Reader reader = [&](uint8_t* dst, size_t max) -> int {
            if (max == 0) return 0;
            for (;;) {
                if (!running.load(std::memory_order_acquire)) return -1;
                if (monotonicMs() >= totalDeadline || monotonicMs() >= idleDeadline) return -1;
                if (residualPos < residualLen) {
                    const size_t left = residualLen - residualPos;
                    const size_t n = max < left ? max : left;
                    memcpy(dst, io + headLen + residualPos, n);
                    residualPos += n;
                    idleDeadline = monotonicMs() + 5000;
                    return static_cast<int>(n);
                }
                const ssize_t n = ::recv(fd, dst, max, kRecvFlags);
                if (n > 0) {
                    idleDeadline = monotonicMs() + 5000;
                    return static_cast<int>(n);
                }
                if (n == 0) return 0;
                if (errno == EINTR) continue;
                if (errno != EAGAIN && errno != EWOULDBLOCK) return -1;
                const int64_t now = monotonicMs();
                const int64_t deadline =
                    totalDeadline < idleDeadline ? totalDeadline : idleDeadline;
                if (now >= deadline) return -1;
                if (!waitEvent(running, fd, POLLIN, deadline)) return -1;
            }
        };

        int installStatus =
            levelup::installLanUpdate(info.upload, updateKey, reader);
        secureZero(updateKey, sizeof(updateKey));
        sendStatus(fd, installStatus, installStatus == 201 ? "Created" : "Update rejected",
                   "", monotonicMs() + kSendTimeoutMs, running);
        return;
    }
#endif
    if (!info.methodIsGet) {
        sendStatus(fd, 405, "Method Not Allowed", "Allow: GET\r\n", sendDeadline, running);
        return;
    }
    if (!info.pathIsLog) {
        sendStatus(fd, 404, "Not Found", "", sendDeadline, running);
        return;
    }

    // Fixed snapshot of the log file; the request never chooses the path.
    uint64_t total = 0;
    if (!liveLogSize(log, total)) {
        noteHttpFailure("log size");
        sendStatus(fd, 503, "Service Unavailable", "", sendDeadline, running);
        return;
    }

    uint64_t start = 0;
    bool partial = false;
    if (info.rangeSeen) {
        if (info.rangeBad || info.rangeStart >= total) {
            char extra[64];
            const int n = ::snprintf(extra, sizeof(extra), "Content-Range: bytes */%llu\r\n",
                                     static_cast<unsigned long long>(total));
            sendStatus(fd, 416, "Range Not Satisfiable",
                       (n > 0 && static_cast<size_t>(n) < sizeof(extra)) ? extra : "",
                       sendDeadline, running);
            return;
        }
        start = info.rangeStart;
        partial = true;
    }
    const uint64_t length = total - start;  // frozen for this response

    char header[512];
    int hn = 0;
    if (partial) {
        const uint64_t end = total - 1;
        hn = ::snprintf(header, sizeof(header),
                        "HTTP/1.1 206 Partial Content\r\n"
                        "Content-Type: text/plain; charset=utf-8\r\n"
                        "Accept-Ranges: bytes\r\n"
                        "Content-Range: bytes %llu-%llu/%llu\r\n"
                        "Transfer-Encoding: chunked\r\n"
                        "Cache-Control: no-store\r\n"
                        "X-Content-Type-Options: nosniff\r\n"
                        "Connection: close\r\n"
                        "\r\n",
                        static_cast<unsigned long long>(start),
                        static_cast<unsigned long long>(end),
                        static_cast<unsigned long long>(total));
    } else {
        hn = ::snprintf(header, sizeof(header),
                        "HTTP/1.1 200 OK\r\n"
                        "Content-Type: text/plain; charset=utf-8\r\n"
                        "Accept-Ranges: bytes\r\n"
                        "Transfer-Encoding: chunked\r\n"
                        "Cache-Control: no-store\r\n"
                        "X-Content-Type-Options: nosniff\r\n"
                        "Connection: close\r\n"
                        "\r\n");
    }

    if (hn <= 0 || static_cast<size_t>(hn) >= sizeof(header) ||
        !sendAll(fd, header, static_cast<size_t>(hn), sendDeadline, running)) {
        return;
    }

    bool ok = true;
    uint64_t remaining = length;
    while (ok && remaining > 0) {
        const size_t want =
            (remaining < sizeof(io)) ? static_cast<size_t>(remaining) : sizeof(io);
        const ssize_t r = readLiveLog(log, total - remaining, io, want);
        if (r < 0) {
            noteHttpFailure("log read");
            ok = false;
            break;
        }
        if (r == 0) {  // file shrank: close without the final chunk so the
            ok = false;  // client notices the truncation
            break;
        }
        ok = sendChunk(fd, io, static_cast<size_t>(r), sendDeadline, running);
        remaining -= static_cast<uint64_t>(r);
    }
    if (ok) {
        sendAll(fd, "0\r\n\r\n", 5, sendDeadline, running);
        closeGracefully(fd);
    }
}

int createListener(const char*& stage) {
    stage = "socket";
    const int fd = ::socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) return -1;
    const int one = 1;
    ::setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
#if defined(SO_NOSIGPIPE)
    ::setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
#endif

    struct sockaddr_in addr;
    ::memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons(kPort);
    addr.sin_addr.s_addr = htonl(INADDR_ANY);

    stage = "bind :18080";
    if (::bind(fd, reinterpret_cast<struct sockaddr*>(&addr), sizeof(addr)) == 0) {
        stage = "listen";
        if (::listen(fd, kListenBacklog) == 0) {
            stage = "nonblocking";
            if (setNonBlocking(fd)) return fd;
        }
    }
    ::close(fd);
    return -1;
}

}  // namespace

// --------------------------------------------------------------- LogHttp

namespace {
LogHttp* g_controlInstance = nullptr;
}

LogHttp::~LogHttp() {
    stop();
    if (g_controlInstance == this) g_controlInstance = nullptr;
}

#ifdef LEVELUP_RX_PROFILE
const char* LogHttp::takeFailure() {
    return lastFailure.exchange(nullptr, std::memory_order_relaxed);
}
#endif

bool LogHttp::start(FILE* log, const char* keyPath) {
    if (started_) return false;
    if (!log) return false;

    char key[kKeyLen + 1] = {0};
    if (!loadKey(keyPath, key)) {
        status_ = "log-http.key missing or invalid";
        secureZero(key, sizeof(key));
        return false;
    }

    const int fd = createListener(status_);
    if (fd < 0) {
        secureZero(key, sizeof(key));
        return false;
    }

    log_ = log;
    ::memcpy(key_, key, sizeof(key));
    secureZero(key, sizeof(key));
    listenFd_ = fd;
    running_.store(true, std::memory_order_release);

    if (pthread_create(&thread_, nullptr, &LogHttp::threadEntry, this) != 0) {
        status_ = "pthread_create";
        running_.store(false, std::memory_order_release);
        ::close(listenFd_);
        listenFd_ = -1;
        log_ = nullptr;
        secureZero(key_, sizeof(key_));
        return false;
    }
    started_ = true;
    suspended_ = false;
    resumeLog_ = log;
    keyPath_ = keyPath ? keyPath : "";
    g_controlInstance = this;
    status_ = "listening :18080";
    return true;
}

void LogHttp::suspendForStream() {
    if (!started_ || suspended_) return;
    stop();
    suspended_ = true;
    logInfo("[LOGHTTP] suspended while streaming");
}

bool LogHttp::resumeAfterStream() {
    if (!suspended_) return started_;
    suspended_ = false;
    const bool ok = start(resumeLog_, keyPath_.c_str());
    if (ok) {
        logInfo("[LOGHTTP] resumed after stream");
    } else {
        logWarn("[LOGHTTP] resume failed: " + std::string(status_));
    }
    return ok;
}

void suspendLogHttpForStream() {
    if (g_controlInstance) g_controlInstance->suspendForStream();
}

void resumeLogHttpAfterStream() {
    if (g_controlInstance) g_controlInstance->resumeAfterStream();
}

void LogHttp::stop() {
    if (!started_) return;
    running_.store(false, std::memory_order_release);
    pthread_join(thread_, nullptr);
    started_ = false;
    log_ = nullptr;
    secureZero(key_, sizeof(key_));
}

void* LogHttp::threadEntry(void* self) {
    static_cast<LogHttp*>(self)->serve();
    return nullptr;
}

void LogHttp::serve() {
#if defined(SIGPIPE) && !defined(__SWITCH__)
    // Block SIGPIPE for this thread only: a client vanishing mid-response then
    // surfaces as EPIPE from send() instead of killing the process.
    sigset_t blocked;
    sigemptyset(&blocked);
    sigaddset(&blocked, SIGPIPE);
    pthread_sigmask(SIG_BLOCK, &blocked, nullptr);
#endif

    while (running_.load(std::memory_order_acquire)) {
        struct pollfd pfd;
        pfd.fd = listenFd_;
        pfd.events = POLLIN;
        pfd.revents = 0;
        const int rc = ::poll(&pfd, 1, kPollSliceMs);
        if (rc == 0) continue;  // slice elapsed: re-check running_
        if (rc < 0) {
            if (errno == EINTR) continue;
            break;  // hard poll error: leave instead of spinning
        }
        // POLLERR/POLLHUP/POLLNVAL mean the listening socket is unusable, so
        // exit rather than spinning on the same dead descriptor.
        if ((pfd.revents & (POLLERR | POLLHUP | POLLNVAL)) != 0) break;
        if ((pfd.revents & POLLIN) == 0) continue;

        while (running_.load(std::memory_order_acquire)) {
            struct sockaddr_in peer;
            ::memset(&peer, 0, sizeof(peer));
            socklen_t peerLen = sizeof(peer);
            const int client = ::accept(listenFd_, reinterpret_cast<struct sockaddr*>(&peer),
                                        &peerLen);
            if (client < 0) {
                if (errno == EINTR) continue;
                if (errno == EAGAIN || errno == EWOULDBLOCK) break;  // drained
                noteHttpFailure("accept");
                // Resource exhaustion (EMFILE/ENFILE/...): back off a little
                // instead of spinning on the still pending connection.
                struct timespec pause;
                pause.tv_sec = 0;
                pause.tv_nsec = 50 * 1000 * 1000;
                ::nanosleep(&pause, nullptr);
                break;
            }
            bool peerOk = peerLen == sizeof(peer) && peer.sin_family == AF_INET &&
                          isPrivatePeer(peer);
            if (!peerOk) {
                ::memset(&peer, 0, sizeof(peer));
                peerLen = sizeof(peer);
                if (::getpeername(client, reinterpret_cast<struct sockaddr*>(&peer),
                                  &peerLen) != 0) {
                    noteHttpFailure("getpeername");
                    ::close(client);
                    continue;
                }
                peerOk = peerLen == sizeof(peer) && peer.sin_family == AF_INET &&
                         isPrivatePeer(peer);
                if (!peerOk) {
                    noteHttpFailure("peer rejected");
                    ::close(client);
                    continue;
                }
            }
            handleConnection(client, log_, key_, running_);
            ::close(client);
        }
    }

    ::close(listenFd_);
    listenFd_ = -1;
    if (running_.load(std::memory_order_acquire)) noteHttpFailure("listener poll");
    running_.store(false, std::memory_order_release);
}

}  // namespace levelup
