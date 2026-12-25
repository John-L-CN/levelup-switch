#ifdef LEVELUP_RX_PROFILE
#include "levelup/rx_profile.hpp"
#include "levelup/log.hpp"
#include <switch.h>
#include <sys/socket.h>
#include <sys/ioctl.h>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <string>

namespace levelup::rx {
Distribution udp, srtp, callback, decode, queue;
Distribution lockWait, depack, trackCb, nackSend, rrSend;
Distribution pollWait, roundBusy, batchPackets, roundPackets, pktInterval, agentRecv, recvMedia;
static Distribution mmsgIpcUs, mmsgEmptyIpcUs, mmsgPkts;
static std::atomic<uint64_t> mmsgOtherErr{0};
static std::atomic<int> mmsgLastErrno{0}, mmsgModeConfigured{-1};
Peak udpGap, videoGap, pending, recoveryMs;
Peak maxLockWait, maxAgentRecv, maxTrackCb, maxPollWait, maxRoundBusy;
NackWindow nacks;
ArrivalClock udpClock, videoClock;
LossRing lossRing;

static std::atomic<uint32_t> failures{0}, emptyReads{0}, readErrors{0};
static std::atomic<uint64_t> mediaPkts{0}, mediaBytes{0}, mediaEagain{0};
static std::atomic<uint64_t> batchCount{0}, capHitCount{0}, pollRoundCount{0}, pollTimeoutCount{0};
static std::atomic<uint64_t> nackCallCount{0}, nackSeqCount{0}, rrCount{0}, rembCount{0};
static std::atomic<uint64_t> fionReadCount{0};

// Thread identity of the thread that runs the libjuice poll loop. Written once
// by that thread, read by the report/logging thread after the ready flag.
static std::atomic<bool> rxInfoCaptured{false};
static u64 rxTid = 0;
static s32 rxPrio = -1;
static s32 rxCore = -1;
static u64 rxAffinity = 0;

// Receive-thread local state for correlating libjuice events into rounds.
static int mediaFd = -1;
static uint64_t lastPollEndNs = 0;
static uint32_t roundPacketCount = 0;
static uint64_t lastPacketNs = 0;
static uint64_t lastFionReadNs = 0;

uint64_t nowNs() {
    return armTicksToNs(armGetSystemTick());
}

static void captureRxThread() {
    if (rxInfoCaptured.load(std::memory_order_relaxed)) return;
    svcGetThreadId(&rxTid, CUR_THREAD_HANDLE);
    svcGetThreadPriority(&rxPrio, CUR_THREAD_HANDLE);
    svcGetThreadCoreMask(&rxCore, &rxAffinity, CUR_THREAD_HANDLE);
    rxInfoCaptured.store(true, std::memory_order_release);
}

static std::string clocks() {
    if (!hosversionAtLeast(8, 0, 0) || R_FAILED(clkrstInitialize())) return "unavailable";
    std::string out;
    for (auto id : {PcvModuleId_CpuBus, PcvModuleId_GPU, PcvModuleId_EMC}) {
        ClkrstSession session{};
        u32 hz = 0;
        if (R_SUCCEEDED(clkrstOpenSession(&session, id, 3))) {
            if (R_FAILED(clkrstGetClockRate(&session, &hz))) hz = 0;
            clkrstCloseSession(&session);
        }
        if (!out.empty()) out += "/";
        out += hz ? std::to_string(hz / 1000000) : "?";
    }
    clkrstExit();
    return out;
}

static std::string summary(Distribution& d) {
    const auto w = d.drain();
    return std::to_string(w.count) + "/" + std::to_string(w.p95) + "/" + std::to_string(w.p99);
}

// Same n/p95/p99 order followed by the window average in microseconds.
static std::string summaryAvg(Distribution& d) {
    const auto w = d.drain();
    const uint64_t avg = w.count ? (w.totalUs + w.count / 2) / w.count : 0;
    return std::to_string(w.count) + "/" + std::to_string(w.p95) + "/" + std::to_string(w.p99) + "/" +
           std::to_string(avg);
}

static std::string rxThreadInfo() {
    if (!rxInfoCaptured.load(std::memory_order_acquire)) return "unavailable";
    char mask[32]{};
    std::snprintf(mask, sizeof(mask), "0x%llx", static_cast<unsigned long long>(rxAffinity));
    return "tid=" + std::to_string(rxTid) + " prio=" + std::to_string(rxPrio) + " core=" +
           std::to_string(rxCore) + " mask=" + mask;
}

void noteNackStat(uint64_t now, uint32_t seqs) {
    nackCallCount.fetch_add(1, std::memory_order_relaxed);
    nackSeqCount.fetch_add(seqs, std::memory_order_relaxed);
    lossRing.noteNack(now, 1, seqs);
}

void noteFeedbackStat(bool remb) {
    if (remb) rembCount.fetch_add(1, std::memory_order_relaxed);
    else rrCount.fetch_add(1, std::memory_order_relaxed);
}

void maybeLogFirstLoss() {
    LossSnapshot snap;
    if (!lossRing.takeSnapshot(snap)) return;
    logInfo("[RX-PRE] firstLoss buckets=" + std::to_string(snap.count));
    for (uint8_t i = 0; i < snap.count; ++i) {
        const auto& b = snap.buckets[i];
        const uint64_t agoMs = snap.triggerNs >= b.startNs ? (snap.triggerNs - b.startNs) / 1000000ULL : 0;
        logInfo("[RX-PRE] ago=" + std::to_string(agoMs) + "ms pkts=" + std::to_string(b.packets) +
                " bytes=" + std::to_string(b.bytes) + " eag=" + std::to_string(b.eagain) +
                " batches=" + std::to_string(b.batches) + " cap=" + std::to_string(b.capHits) +
                " poll=" + std::to_string(b.pollRounds) + " pto=" + std::to_string(b.pollTimeouts) +
                " maxUs[recv/agent/cb/lock/track/poll/rb]=" + std::to_string(b.recvMaxUs) + "/" +
                std::to_string(b.agentMaxUs) + "/" + std::to_string(b.videoCbMaxUs) + "/" +
                std::to_string(b.lockWaitMaxUs) + "/" + std::to_string(b.trackCbMaxUs) + "/" +
                std::to_string(b.pollWaitMaxUs) + "/" + std::to_string(b.roundBusyMaxUs) +
                " pktsMax[batch/round]=" + std::to_string(b.batchPktsMax) + "/" +
                std::to_string(b.roundPktsMax) + " nack=" + std::to_string(b.nackCalls) + "/" +
                std::to_string(b.nackSeqs) + " fion=" + std::to_string(b.fionReadBytes));
    }
}

void report() {
    // Keep the original 9002 [RX] field order intact so the offline report
    // tool can compare 9002 and 9003 logs with the same parser.
    logInfo("[RX] cpu/gpu/emcMHz=" + clocks() +
            " n/p95us/p99us udp=" + summary(udp) + " srtp=" + summary(srtp) +
            " videoCb=" + summary(callback) + " decode=" + summary(decode) +
            " decodeQ=" + summary(queue) +
            " maxGapUs(udp/video)=" + std::to_string(udpGap.drain()) + "/" + std::to_string(videoGap.drain()) +
            " reorderPeak=" + std::to_string(pending.drain()) +
            " repeatedNack=" + std::to_string(nacks.drain()) +
            " recoveryMaxMs=" + std::to_string(recoveryMs.drain()) +
            " empty=" + std::to_string(emptyReads.exchange(0)) +
            " recvErr=" + std::to_string(readErrors.exchange(0)) +
            " srtpErr=" + std::to_string(failures.exchange(0)));

    const uint64_t pkts = mediaPkts.exchange(0, std::memory_order_relaxed);
    const uint64_t bytes = mediaBytes.exchange(0, std::memory_order_relaxed);
    logInfo("[RX2] mediaPkts=" + std::to_string(pkts) + " mediaBytes=" + std::to_string(bytes) +
            " eagain=" + std::to_string(mediaEagain.exchange(0, std::memory_order_relaxed)) +
            " batches=" + std::to_string(batchCount.exchange(0, std::memory_order_relaxed)) +
            " capHits=" + std::to_string(capHitCount.exchange(0, std::memory_order_relaxed)) +
            " pollRounds=" + std::to_string(pollRoundCount.exchange(0, std::memory_order_relaxed)) +
            " pollTimeouts=" + std::to_string(pollTimeoutCount.exchange(0, std::memory_order_relaxed)) +
            " fionReadN=" + std::to_string(fionReadCount.exchange(0, std::memory_order_relaxed)) +
            " nackCalls=" + std::to_string(nackCallCount.exchange(0, std::memory_order_relaxed)) +
            " nackSeqs=" + std::to_string(nackSeqCount.exchange(0, std::memory_order_relaxed)) +
            " rr=" + std::to_string(rrCount.exchange(0, std::memory_order_relaxed)) +
            " remb=" + std::to_string(rembCount.exchange(0, std::memory_order_relaxed)) +
            " rxThread=" + rxThreadInfo());

    logInfo("[RX3] recvUs=" + summaryAvg(recvMedia) + " pollWaitUs=" + summaryAvg(pollWait) +
            " roundBusyUs=" + summaryAvg(roundBusy) + " pktsPerBatch=" + summaryAvg(batchPackets) +
            " pktsPerRound=" + summaryAvg(roundPackets) + " pktGapUs=" + summaryAvg(pktInterval) +
            " agentRecvUs=" + summaryAvg(agentRecv) + " trackCbUs=" + summaryAvg(trackCb) +
            " lockWaitUs=" + summaryAvg(lockWait) + " depackUs=" + summaryAvg(depack) +
            " nackSendUs=" + summaryAvg(nackSend) + " rrSendUs=" + summaryAvg(rrSend) +
            " maxUs[lock/agent/track/poll/rb]=" + std::to_string(maxLockWait.drain()) + "/" +
            std::to_string(maxAgentRecv.drain()) + "/" + std::to_string(maxTrackCb.drain()) + "/" +
            std::to_string(maxPollWait.drain()) + "/" + std::to_string(maxRoundBusy.drain()));

    const int mmsgMode = mmsgModeConfigured.load(std::memory_order_relaxed);
    logInfo("[RX4] mmsgMode=" + (mmsgMode < 0 ? std::string("unknown") : std::to_string(mmsgMode)) +
            " mmsgIpcUs=" + summaryAvg(mmsgIpcUs) +
            " mmsgPktsPerIpc=" + summaryAvg(mmsgPkts) +
            " emptyIpcUs=" + summaryAvg(mmsgEmptyIpcUs) +
            " otherErr=" + std::to_string(mmsgOtherErr.exchange(0, std::memory_order_relaxed)) +
            " lastErrno=" + std::to_string(mmsgLastErrno.exchange(0, std::memory_order_relaxed)));

    maybeLogFirstLoss();
}

} // namespace levelup::rx

// Link-time probes for the static Switch dependencies. Do not log packet data.
// The UDP and SRTP windows cover all sockets/streams in the process.
extern "C" {
struct srtp_ctx_t_;
int __real_srtp_unprotect(srtp_ctx_t_*, void*, int*);
int __wrap_srtp_unprotect(srtp_ctx_t_* ctx, void* data, int* len) {
    if (!levelup::rx::probesEnabled()) return __real_srtp_unprotect(ctx, data, len);
    const auto start = armGetSystemTick();
    const int rc = __real_srtp_unprotect(ctx, data, len);
    levelup::rx::srtp.add(armTicksToNs(armGetSystemTick() - start) / 1000);
    if (rc) levelup::rx::failures.fetch_add(1, std::memory_order_relaxed);
    return rc;
}

decltype(recvfrom) __real_recvfrom;
ssize_t __wrap_recvfrom(int fd, void* buf, size_t len, int flags, sockaddr* addr, socklen_t* size) {
    if (!levelup::rx::probesEnabled()) return __real_recvfrom(fd, buf, len, flags, addr, size);
    using namespace levelup::rx;
    const auto start = armGetSystemTick();
    const auto rc = __real_recvfrom(fd, buf, len, flags, addr, size);
    const auto end = armGetSystemTick();
    if (rc > 0) {
        udpGap.add(armTicksToNs(udpClock.advance(end)) / 1000);
        udp.add(armTicksToNs(end - start) / 1000);
    } else if (rc < 0) {
        if (errno == EAGAIN || errno == EWOULDBLOCK) emptyReads.fetch_add(1, std::memory_order_relaxed);
        else readErrors.fetch_add(1, std::memory_order_relaxed);
    }
    return rc;
}

decltype(setsockopt) __real_setsockopt;
int __wrap_setsockopt(int fd, int level, int opt, const void* data, socklen_t len) {
    const int rc = __real_setsockopt(fd, level, opt, data, len);
    if (levelup::rx::probesEnabled() && level == SOL_SOCKET && opt == SO_RCVBUF && data && len == sizeof(int)) {
        const int saved = errno;
        int wanted = 0, actual = -1, type = -1;
        std::memcpy(&wanted, data, sizeof(wanted));
        socklen_t n = sizeof(type);
        if (getsockopt(fd, SOL_SOCKET, SO_TYPE, &type, &n) == 0 && type == SOCK_DGRAM) {
            n = sizeof(actual);
            const int readRc = getsockopt(fd, SOL_SOCKET, SO_RCVBUF, &actual, &n);
            levelup::logInfo("[RX] udp rcvbuf requested=" + std::to_string(wanted) +
                             " actual=" + std::to_string(readRc ? -1 : actual) +
                             " setErr=" + std::to_string(rc ? saved : 0));
        }
        errno = saved;
    }
    return rc;
}

// Probe hook called by the patched libjuice conn_poll loop. All callbacks run
// on the poll thread; the hook only updates lock-free counters and the
// single-writer loss ring, never formats or logs.
// Event layout (mirrors scripts/switch1/patch_webrtc_deps.py):
//   1 POLL_BEGIN: a=nowNs b=timeoutMs c=agentCount
//   2 POLL_END:   a=nowNs b=pollRet(int64) c=waitNs
//   3 BATCH_BEGIN:a=nowNs b=udpFd
//   4 PACKET:     a=nowNs b=recvNs c=agentNs d=result(int64, >0 length)
//   5 BATCH_END:  a=nowNs b=packets c=hitCap d=lastResult(int64)
//   6 MMSG_IPC:   a=nowNs b=ipcNs c=receivedCount(0 if empty/err) d=convertedErrno(if n<0)
//   7 MMSG_MODE:  a=nowNs b=mmsgEnabled(0/1) c=wireBytes
void switch_rx_probe(int kind, uint64_t a, uint64_t b, uint64_t c, uint64_t d) {
    if (!levelup::rx::probesEnabled()) return;
    using namespace levelup::rx;
    captureRxThread();
    switch (kind) {
    case 1: { // POLL_BEGIN
        lossRing.touch(a);
        if (lastPollEndNs != 0 && a >= lastPollEndNs) {
            const uint64_t busyUs64 = (a - lastPollEndNs) / 1000ULL;
            const uint32_t busyUs = busyUs64 > UINT32_MAX ? UINT32_MAX : static_cast<uint32_t>(busyUs64);
            roundBusy.add(busyUs);
            maxRoundBusy.add(busyUs);
            lossRing.noteRoundBusy(a, busyUs, roundPacketCount);
            if (roundPacketCount > 0) roundPackets.add(roundPacketCount);
        }
        roundPacketCount = 0;
        (void)b;
        (void)c;
        break;
    }
    case 2: { // POLL_END
        lastPollEndNs = a;
        const uint64_t waitUs64 = c / 1000ULL;
        const uint32_t waitUs = waitUs64 > UINT32_MAX ? UINT32_MAX : static_cast<uint32_t>(waitUs64);
        pollWait.add(waitUs);
        maxPollWait.add(waitUs);
        pollRoundCount.fetch_add(1, std::memory_order_relaxed);
        const bool timedOut = static_cast<int64_t>(b) == 0;
        if (timedOut) pollTimeoutCount.fetch_add(1, std::memory_order_relaxed);
        lossRing.notePollWait(a, waitUs, timedOut);
        break;
    }
    case 3: { // BATCH_BEGIN
        lossRing.touch(a);
        mediaFd = static_cast<int>(b);
        if (lastFionReadNs == 0 || a - lastFionReadNs >= 1000000000ULL) {
            lastFionReadNs = a;
            int pending = -1;
            if (mediaFd >= 0 && ioctl(mediaFd, FIONREAD, &pending) == 0 && pending >= 0) {
                fionReadCount.fetch_add(1, std::memory_order_relaxed);
                lossRing.noteFionRead(a, static_cast<uint32_t>(pending));
            }
        }
        break;
    }
    case 4: { // PACKET
        lossRing.touch(a);
        const int64_t res = static_cast<int64_t>(d);
        const uint64_t recvUs64 = b / 1000ULL;
        const uint64_t agentUs64 = c / 1000ULL;
        const uint32_t recvUs = recvUs64 > UINT32_MAX ? UINT32_MAX : static_cast<uint32_t>(recvUs64);
        const uint32_t agentUs = agentUs64 > UINT32_MAX ? UINT32_MAX : static_cast<uint32_t>(agentUs64);
        if (res > 0) {
            mediaPkts.fetch_add(1, std::memory_order_relaxed);
            mediaBytes.fetch_add(static_cast<uint64_t>(res), std::memory_order_relaxed);
            recvMedia.add(recvUs);
            agentRecv.add(agentUs);
            maxAgentRecv.add(agentUs);
            if (lastPacketNs != 0 && a >= lastPacketNs) {
                const uint64_t gapUs64 = (a - lastPacketNs) / 1000ULL;
                pktInterval.add(gapUs64 > UINT32_MAX ? UINT32_MAX : static_cast<uint32_t>(gapUs64));
            }
            lastPacketNs = a;
            roundPacketCount++;
            lossRing.notePacket(a, static_cast<uint32_t>(res), recvUs, agentUs);
        } else {
            mediaEagain.fetch_add(1, std::memory_order_relaxed);
            lossRing.noteEagain(a);
        }
        break;
    }
    case 5: { // BATCH_END
        lossRing.touch(a);
        batchCount.fetch_add(1, std::memory_order_relaxed);
        if (c != 0) capHitCount.fetch_add(1, std::memory_order_relaxed);
        const uint32_t packets = b > UINT32_MAX ? UINT32_MAX : static_cast<uint32_t>(b);
        batchPackets.add(packets);
        lossRing.noteBatch(a, packets, c != 0);
        (void)d;
        break;
    }
    case 6: { // MMSG_IPC
        lossRing.touch(a);
        const uint64_t us64 = b / 1000ULL;
        const uint32_t us = us64 > UINT32_MAX ? UINT32_MAX : static_cast<uint32_t>(us64);
        if (c > 0) {
            mmsgIpcUs.add(us);
            mmsgPkts.add(c > UINT32_MAX ? UINT32_MAX : static_cast<uint32_t>(c));
        } else if (d == static_cast<uint64_t>(EAGAIN) || d == static_cast<uint64_t>(EWOULDBLOCK)) {
            mmsgEmptyIpcUs.add(us);
        } else {
            mmsgOtherErr.fetch_add(1, std::memory_order_relaxed);
            mmsgLastErrno.store(static_cast<int>(d), std::memory_order_relaxed);
        }
        break;
    }
    case 7: { // MMSG_MODE
        mmsgModeConfigured.store(b ? 1 : 0, std::memory_order_relaxed);
        break;
    }
    default:
        break;
    }
}
}
#endif
