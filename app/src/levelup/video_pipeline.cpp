#include "levelup/video_pipeline.hpp"

#include "levelup/crypto_util.hpp"
#include "levelup/log.hpp"

#include <algorithm>
#include <chrono>
#include <cstring>

#if defined(__SWITCH__) && !defined(LEVELUP_HOST_TEST)
#include <switch.h>
extern "C" {
#include <libavcodec/avcodec.h>
#include <libavutil/hwcontext.h>
}
#ifdef BOREALIS_USE_DEKO3D
#include "AVFrameHolder.hpp"
#endif
#endif

namespace levelup::video {

CroppedUvResult computeCroppedUvTransform(int codedWidth,
                                          int codedHeight,
                                          int cropLeft,
                                          int cropRight,
                                          int cropTop,
                                          int cropBottom,
                                          int screenWidth,
                                          int screenHeight) {
    CroppedUvResult res;
    if (codedWidth <= 0 || codedHeight <= 0 || screenWidth <= 0 || screenHeight <= 0) {
        return res;
    }

    int cl = std::max(0, cropLeft);
    int cr = std::max(0, cropRight);
    int ct = std::max(0, cropTop);
    int cb = std::max(0, cropBottom);
    int visW = codedWidth - cl - cr;
    int visH = codedHeight - ct - cb;
    if (visW <= 0 || visH <= 0) {
        cl = 0;
        ct = 0;
        visW = codedWidth;
        visH = codedHeight;
    }

    // Tegra X1 NVDEC decodes 1080p H.264 to 16-byte aligned 1920x1088 when container omits crop
    if (codedWidth == 1920 && codedHeight == 1088 && ct == 0 && cb == 0) {
        visH = 1080;
    }

    res.srcOffsetX = static_cast<float>(cl);
    res.srcOffsetY = static_cast<float>(ct);
    res.srcWidth = static_cast<float>(visW);
    res.srcHeight = static_cast<float>(visH);

    const float visAspect = static_cast<float>(visH) / static_cast<float>(visW);
    const float screenAspect = static_cast<float>(screenHeight) / static_cast<float>(screenWidth);

    float dstX = 0.0f;
    float dstY = 0.0f;
    float dstW = 1.0f;
    float dstH = 1.0f;
    if (visAspect > screenAspect) {
        dstW = screenAspect / visAspect;
        dstX = 0.5f * (1.0f - dstW);
    } else if (visAspect < screenAspect) {
        dstH = visAspect / screenAspect;
        dstY = 0.5f * (1.0f - dstH);
    }

    // texture_fsh.glsl: uv = (vTextureCoord - uv_data.xy) * uv_data.zw
    res.uvData[2] = (static_cast<float>(visW) / static_cast<float>(codedWidth)) / dstW;
    res.uvData[3] = (static_cast<float>(visH) / static_cast<float>(codedHeight)) / dstH;
    res.uvData[0] = dstX - (static_cast<float>(cl) / static_cast<float>(codedWidth)) / res.uvData[2];
    res.uvData[1] = dstY - (static_cast<float>(ct) / static_cast<float>(codedHeight)) / res.uvData[3];
    return res;
}

namespace {

constexpr size_t kMaxEncodedQueue = 64;
constexpr size_t kAvInputPaddingBytes = 64;

#if defined(__SWITCH__) && !defined(LEVELUP_HOST_TEST)
static_assert(kAvInputPaddingBytes >= AV_INPUT_BUFFER_PADDING_SIZE,
              "kAvInputPaddingBytes must cover AV_INPUT_BUFFER_PADDING_SIZE");
#endif

int64_t steadyMicrosNow() {
    return std::chrono::duration_cast<std::chrono::microseconds>(
               std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

#if defined(__SWITCH__) && !defined(LEVELUP_HOST_TEST)
void configureDecodeThreadScheduling() {
    s32 preferredCore = -1;
    u64 affinityMask = 0;
    s32 targetCore = -1;
    if (R_SUCCEEDED(svcGetThreadCoreMask(&preferredCore, &affinityMask, CUR_THREAD_HANDLE))) {
        int ordinal = 2; // Prefer Core 2 (isolate from UI/deko3d on Core 0 and 250Hz HID input on Core 1)
        s32 lastAllowed = -1;
        for (s32 core = 0; core < 64; ++core) {
            if ((affinityMask & (1ULL << core)) == 0) {
                continue;
            }
            lastAllowed = core;
            if (ordinal == 0) {
                targetCore = core;
                break;
            }
            ordinal--;
        }
        if (targetCore < 0) {
            targetCore = lastAllowed;
        }
        if (targetCore >= 0) {
            const Result pinRc = svcSetThreadCoreMask(
                CUR_THREAD_HANDLE, targetCore, static_cast<u32>(1ULL << targetCore));
            if (R_FAILED(pinRc)) {
                svcSetThreadCoreMask(CUR_THREAD_HANDLE, targetCore, static_cast<u32>(affinityMask));
            }
        }
    }
    const Result prioRc = svcSetThreadPriority(CUR_THREAD_HANDLE, 0x24);
    logInfo("[Video] decode thread scheduled: core=" + std::to_string(targetCore) +
            " prio=0x24 rc=0x" + std::to_string(static_cast<unsigned>(prioRc)));
}
#endif

} // namespace

VideoPipeline::VideoPipeline() {
    m_reorderCb.deliver = [this](const uint8_t* pl,
                                 size_t plen,
                                 bool m,
                                 uint32_t rts,
                                 uint16_t rseq,
                                 uint8_t) {
        m_depack.pushUnlocked(pl, plen, m, rts, rseq, [this](DepackedFrame&& df) {
            onDepacked(std::move(df));
        });
    };
    m_reorderCb.onGap = [this](const std::string& reason, uint16_t) {
        m_depack.markLossUnlocked();
        requestRecoveryKeyFrame(reason);
    };
    m_reorderCb.onNackNeeded = [this](const std::vector<uint16_t>& missingSeqs) {
        NackRequestCallback cb;
        {
            std::lock_guard lock(m_cbMu);
            cb = m_reqNackCb;
        }
        if (cb) {
            cb(missingSeqs);
        }
    };
}

VideoPipeline::~VideoPipeline() {
    stop();
}

void VideoPipeline::setKeyFrameRequester(KeyFrameRequestCallback cb) {
    std::lock_guard lock(m_cbMu);
    m_reqKeyCb = std::move(cb);
}

void VideoPipeline::setNackRequester(NackRequestCallback cb) {
    std::lock_guard lock(m_cbMu);
    m_reqNackCb = std::move(cb);
}

void VideoPipeline::setFirstFrameCallback(FirstFrameCallback cb) {
    std::lock_guard lock(m_cbMu);
    m_firstFrameCb = std::move(cb);
}

void VideoPipeline::setBeforeCodecCloseCallback(BeforeCodecCloseCallback cb) {
    std::lock_guard lock(m_cbMu);
    m_beforeCodecCloseCb = std::move(cb);
}

void VideoPipeline::start(int initialWidth, int initialHeight, int targetFps, bool lowLatencyMode) {
    stop();

    m_width.store(initialWidth);
    m_height.store(initialHeight);
    m_firstFrameFired.store(false);
    m_depack.reset();
    {
        std::lock_guard lock(m_rtpMu);
        m_reorder.reset();
        m_paramPrefix.clear();
    }
    {
        std::lock_guard lock(m_healMu);
        m_heal.reset();
    }
    {
        std::lock_guard lock(m_queueMu);
        m_frameQueue.clear();
    }

    m_framesDepacked.store(0);
    m_lostFrames.store(0);
    m_skippedFrames.store(0);
    m_fedFrames.store(0);
    m_decodedFrames.store(0);
    m_noOutputFrames.store(0);
    m_decodeErrors.store(0);
    m_decoderResets.store(0);
    m_keyRequests.store(0);
    m_queueFullDrops.store(0);
    m_decodeTimeUs.store(0);
    m_decodeQueueWaitUs.store(0);
    m_width.store(initialWidth);

#if defined(__SWITCH__) && !defined(LEVELUP_HOST_TEST) && defined(BOREALIS_USE_DEKO3D)
    const int fps = targetFps > 0 ? targetFps : 60;
    if (lowLatencyMode) {
        AVFrameHolder::instance().prepare(fps, true, 4, true, 1);
    } else {
        AVFrameHolder::instance().prepare(fps, true, 6, false, 2);
    }
#ifdef LEVELUP_RX_PROFILE
    logInfo(std::string("[RX] pacing mode=") + AVFrameHolder::instance().pacingModeName() +
            " capUs=" + std::to_string(AVFrameHolder::instance().pacingCapAgeUs()) +
            " minQueue=" + std::to_string(AVFrameHolder::instance().pacingCapMinQueue()) +
            " flag=rx-pace-legacy.flag,flag=rx-pace-hold.flag,flag=rx-pace-eager.flag,flag=rx-pace-cap24.flag,flag=rx-pace-cap28.flag,flag=rx-pace-q3.flag");
#endif
#else
    (void)targetFps;
    (void)lowLatencyMode;
#endif

    m_paused.store(false, std::memory_order_relaxed);
    m_running.store(true);
    m_decodeThread = std::thread([this]() { decodeLoop(); });
    m_watchdogThread = std::thread([this]() { watchdogLoop(); });
}

void VideoPipeline::setLowLatencyMode(bool enabled) {
#if defined(__SWITCH__) && !defined(LEVELUP_HOST_TEST) && defined(BOREALIS_USE_DEKO3D)
    AVFrameHolder::instance().setLowLatencyMode(enabled);
    logInfo("[Video] low-latency render queue = " + std::string(enabled ? "on" : "off"));
#else
    (void)enabled;
#endif
}

void VideoPipeline::stop() {
    m_running.store(false);
    m_paused.store(false, std::memory_order_relaxed);
    m_queueCv.notify_all();
    m_wdCv.notify_all();
    if (m_decodeThread.joinable()) {
        m_decodeThread.join();
    }
    if (m_watchdogThread.joinable()) {
        m_watchdogThread.join();
    }
    {
        std::lock_guard lock(m_queueMu);
        m_frameQueue.clear();
        m_frameBufferPool.clear();
    }
#if defined(__SWITCH__) && !defined(LEVELUP_HOST_TEST) && defined(BOREALIS_USE_DEKO3D)
    AVFrameHolder::instance().cleanup();
#endif
}

void VideoPipeline::triggerKeyFrameRequest() {
    m_keyRequests.fetch_add(1);
    KeyFrameRequestCallback cb;
    {
        std::lock_guard lock(m_cbMu);
        cb = m_reqKeyCb;
    }
    if (cb) {
        cb();
    }
}

void VideoPipeline::requestRecoveryKeyFrame(const std::string& reason) {
    bool entered = false;
    {
        std::lock_guard lock(m_healMu);
        entered = m_heal.enterNeedKey(unixMillisNow());
    }
    if (entered) {
        logWarn("[Video] reference broken (" + reason + "): stopping P-frames until next IDR");
    }
    triggerKeyFrameRequest();
}

void VideoPipeline::setPaused(bool paused) {
    const bool prev = m_paused.exchange(paused, std::memory_order_relaxed);
    if (prev == paused) {
        return;
    }
    if (paused) {
        {
            std::lock_guard lock(m_queueMu);
            m_frameQueue.clear();
        }
        logInfo("[Video] background power-save: decoding paused");
    } else {
        {
            std::lock_guard lock(m_rtpMu);
            m_depack.reset();
            m_reorder.reset();
            m_paramPrefix.clear();
        }
        {
            std::lock_guard lock(m_queueMu);
            m_frameQueue.clear();
        }
        logInfo("[Video] background power-save: decoding resumed (requesting IDR)");
        requestRecoveryKeyFrame("resume from background");
    }
}

void VideoPipeline::onTransportLoss(int64_t lossDelta) {
    if (m_paused.load(std::memory_order_relaxed)) {
        return;
    }
    bool shouldRequest = false;
    {
        std::lock_guard lock(m_healMu);
        shouldRequest = m_heal.onTransportLoss(lossDelta, unixMillisNow());
    }
    if (shouldRequest) {
        logInfo("[Video] silent Layer-1 keyframe request after transport loss (+" +
                std::to_string(lossDelta) + ")");
        triggerKeyFrameRequest();
    }
}

void VideoPipeline::pushRtp(uint16_t seq,
                            uint8_t pt,
                            const uint8_t* payload,
                            size_t len,
                            bool marker,
                            uint32_t ts) {
    if (!m_running.load()) {
        static std::atomic<bool> loggedStopped{false};
        if (!loggedStopped.exchange(true)) {
            logWarn("[Video] pushRtp dropped: m_running=false seq=" + std::to_string(seq));
        }
        return;
    }
    if (m_paused.load(std::memory_order_relaxed)) {
        return;
    }

    const int64_t nowMs = unixMillisNow();
    std::lock_guard lock(m_rtpMu);
    if (m_reorder.packetsReceived() == 0) {
        logInfo("[Video] first pushRtp entering reorder seq=" + std::to_string(seq) +
                " pt=" + std::to_string(pt) + " len=" + std::to_string(len));
    }
    m_reorder.push(seq, pt, payload, len, marker, ts, nowMs, m_reorderCb);
}

std::vector<uint8_t> VideoPipeline::acquireFrameBuffer(size_t minCap) {
    std::vector<uint8_t> buf;
    {
        std::lock_guard lock(m_queueMu);
        if (!m_frameBufferPool.empty()) {
            buf = std::move(m_frameBufferPool.back());
            m_frameBufferPool.pop_back();
        }
    }
    buf.clear();
    if (buf.capacity() < minCap) {
        buf.reserve(minCap);
    }
    return buf;
}

void VideoPipeline::recycleFrameBuffer(std::vector<uint8_t>&& buf) {
    constexpr size_t kMaxPoolBuffers = 8;
    constexpr size_t kMaxRetainedBytes = 1024 * 1024;
    if (buf.capacity() == 0 || buf.capacity() > kMaxRetainedBytes) {
        return;
    }
    buf.clear();
    std::lock_guard lock(m_queueMu);
    if (m_frameBufferPool.size() < kMaxPoolBuffers) {
        m_frameBufferPool.push_back(std::move(buf));
    }
}

void VideoPipeline::onDepacked(DepackedFrame&& df) {
    m_framesDepacked.fetch_add(1);
    // Donate a pooled pre-allocated buffer back to the depacketizer for the next frame.
    m_depack.donateBufferUnlocked(acquireFrameBuffer(128 * 1024));

    if (df.dropped) {
        m_lostFrames.fetch_add(1);
        m_paramPrefix.clear();
        recycleFrameBuffer(std::move(df.annexb));
        requestRecoveryKeyFrame("RTP/FU-A frame dropped");
        return;
    }

    if (!hasVclNalu(df.annexb.data(), df.annexb.size())) {
        // Standalone SPS/PPS/SEI access unit: prepend to the next VCL frame rather than feeding alone
        recycleFrameBuffer(std::move(m_paramPrefix));
        m_paramPrefix = std::move(df.annexb);
        return;
    }

    std::vector<uint8_t> frameData;
    size_t dataLen = 0;
    if (!m_paramPrefix.empty()) {
        dataLen = m_paramPrefix.size() + df.annexb.size();
        frameData = acquireFrameBuffer(dataLen + kAvInputPaddingBytes);
        frameData.resize(dataLen + kAvInputPaddingBytes);
        std::memcpy(frameData.data(), m_paramPrefix.data(), m_paramPrefix.size());
        std::memcpy(frameData.data() + m_paramPrefix.size(), df.annexb.data(), df.annexb.size());
        std::memset(frameData.data() + dataLen, 0, kAvInputPaddingBytes);
        recycleFrameBuffer(std::move(m_paramPrefix));
        recycleFrameBuffer(std::move(df.annexb));
    } else {
        frameData = std::move(df.annexb);
        dataLen = frameData.size();
        frameData.resize(dataLen + kAvInputPaddingBytes, 0);
    }

    const int64_t nowMs = unixMillisNow();
    bool needKeyNow = false;
    {
        std::lock_guard lock(m_healMu);
        needKeyNow = m_heal.isNeedKey();
    }

    if (needKeyNow && !df.keyframe) {
        m_skippedFrames.fetch_add(1);
        recycleFrameBuffer(std::move(frameData));
        SelfHealPolicy::WatchdogAction act = SelfHealPolicy::WatchdogAction::None;
        {
            std::lock_guard lock(m_healMu);
            act = m_heal.onWatchdogTick(nowMs, nullptr);
        }
        if (act == SelfHealPolicy::WatchdogAction::RequestKeyFrame) {
            triggerKeyFrameRequest();
        }
        return;
    }

    bool flushBeforeFeed = false;
    {
        std::lock_guard lock(m_healMu);
        flushBeforeFeed = m_heal.onQueuedVclFrame(df.keyframe, nowMs);
    }

    bool droppedQueueFull = false;
    {
        std::lock_guard qLock(m_queueMu);
        if (flushBeforeFeed) {
            // Recovery IDR: discard stale pre-recovery queued frames so DPB is never poisoned after Flush
            while (!m_frameQueue.empty()) {
                auto stale = std::move(m_frameQueue.front().annexb);
                m_frameQueue.pop_front();
                if (stale.capacity() > 0 && stale.capacity() <= 1024 * 1024 &&
                    m_frameBufferPool.size() < 8) {
                    stale.clear();
                    m_frameBufferPool.push_back(std::move(stale));
                }
            }
        }
        if (m_frameQueue.size() >= kMaxEncodedQueue) {
            droppedQueueFull = true;
        } else {
            m_frameQueue.push_back(FrameItem{
                std::move(frameData),
                dataLen,
                df.keyframe,
                df.pts,
                flushBeforeFeed,
                steadyMicrosNow(),
            });
        }
    }

    if (droppedQueueFull) {
        recycleFrameBuffer(std::move(frameData));
        m_queueFullDrops.fetch_add(1);
        requestRecoveryKeyFrame("decode queue full");
        return;
    }

    if (flushBeforeFeed) {
        logInfo("[Video] recovery IDR queued (" + std::to_string(m_framesDepacked.load()) + " frames)");
    }
    m_queueCv.notify_one();
}

void VideoPipeline::watchdogLoop() {
    int ticks = 0;
    while (m_running.load()) {
        ticks++;
        if (m_paused.load(std::memory_order_relaxed)) {
            std::unique_lock lock(m_wdMu);
            m_wdCv.wait_for(lock, std::chrono::milliseconds(1000),
                            [this]() { return !m_running.load() || !m_paused.load(std::memory_order_relaxed); });
            continue;
        }
        if (!m_firstFrameFired.load() && (ticks % 3) == 0) {
            const auto st = stats();
            logInfo("[Video] waiting first frame: rtp=" + std::to_string(st.rtpPackets) +
                    " gaps=" + std::to_string(st.rtpGaps) +
                    " depacked=" + std::to_string(st.framesDepacked) +
                    " skipped=" + std::to_string(st.skippedFrames) +
                    " fed=" + std::to_string(st.fedFrames) +
                    " decoded=" + std::to_string(st.decodedFrames) +
                    " err=" + std::to_string(st.decodeErrors) +
                    " needKey=" + std::to_string(st.needKey ? 1 : 0));
        }

        std::string reason;
        SelfHealPolicy::WatchdogAction act = SelfHealPolicy::WatchdogAction::None;
        {
            std::lock_guard lock(m_healMu);
            act = m_heal.onWatchdogTick(unixMillisNow(), &reason);
        }
        if (act == SelfHealPolicy::WatchdogAction::RequestKeyFrame) {
            if (!reason.empty()) {
                logInfo("[Video] watchdog " + reason);
            }
            triggerKeyFrameRequest();
        }

        std::unique_lock lock(m_wdMu);
        m_wdCv.wait_for(lock, std::chrono::milliseconds(1000),
                        [this]() { return !m_running.load(); });
    }
}

PipelineStatsSnapshot VideoPipeline::stats() const {
    PipelineStatsSnapshot snap;
    {
        std::lock_guard lock(m_rtpMu);
        snap.rtpPackets = m_reorder.packetsReceived();
        snap.rtpOutOfOrder = m_reorder.outOfOrderCount();
        snap.rtpGaps = m_reorder.gapCount();
    }
    {
        std::lock_guard lock(m_healMu);
        snap.needKey = m_heal.isNeedKey();
    }
    snap.framesDepacked = m_framesDepacked.load();
    snap.lostFrames = m_lostFrames.load();
    snap.skippedFrames = m_skippedFrames.load();
    snap.fedFrames = m_fedFrames.load();
    snap.decodedFrames = m_decodedFrames.load();
    snap.noOutputFrames = m_noOutputFrames.load();
    snap.decodeErrors = m_decodeErrors.load();
    snap.decoderResets = m_decoderResets.load();
    snap.keyRequests = m_keyRequests.load();
    snap.queueFullDrops = m_queueFullDrops.load();
    snap.decodeTimeUs = m_decodeTimeUs.load(std::memory_order_relaxed);
    snap.decodeQueueWaitUs = m_decodeQueueWaitUs.load(std::memory_order_relaxed);
#if defined(__SWITCH__) && !defined(LEVELUP_HOST_TEST) && defined(BOREALIS_USE_DEKO3D)
    snap.renderQueueWaitUs = AVFrameHolder::instance().getRenderQueueWaitUs();
    snap.renderQueueSize = static_cast<uint32_t>(AVFrameHolder::instance().getFrameQueueSize());
#endif
    snap.width = m_width.load();
    snap.height = m_height.load();
    return snap;
}

void VideoPipeline::decodeLoop() {
#if !defined(__SWITCH__) || defined(LEVELUP_HOST_TEST) || !defined(BOREALIS_USE_DEKO3D)
    // Host test path: drain queue without FFmpeg NVDEC
    uint64_t decodeEmaUs = 0;
    uint64_t decQueueWaitEmaUs = 0;
    while (m_running.load()) {
        FrameItem item;
        {
            std::unique_lock lock(m_queueMu);
            m_queueCv.wait(lock, [this]() { return !m_running.load() || !m_frameQueue.empty(); });
            if (!m_running.load()) break;
            item = std::move(m_frameQueue.front());
            m_frameQueue.pop_front();
        }
        if (item.queuedAtUs > 0) {
            const int64_t qWait = steadyMicrosNow() - item.queuedAtUs;
            const uint64_t sampleQ = static_cast<uint64_t>(std::clamp<int64_t>(qWait, 0, 999999));
            decQueueWaitEmaUs =
                (decQueueWaitEmaUs == 0) ? sampleQ : ((decQueueWaitEmaUs * 7ULL + sampleQ) / 8ULL);
            m_decodeQueueWaitUs.store(static_cast<uint32_t>(decQueueWaitEmaUs), std::memory_order_relaxed);
        }
        const auto decodeStart = std::chrono::steady_clock::now();
        m_fedFrames.fetch_add(1);
        m_decodedFrames.fetch_add(1);
        const auto elapsedUs = std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::steady_clock::now() - decodeStart).count();
        const uint64_t sampleUs = static_cast<uint64_t>(std::clamp<int64_t>(elapsedUs, 1, 999999));
        decodeEmaUs = (decodeEmaUs == 0) ? sampleUs : ((decodeEmaUs * 7ULL + sampleUs) / 8ULL);
        m_decodeTimeUs.store(static_cast<uint32_t>(decodeEmaUs), std::memory_order_relaxed);
        if (!m_firstFrameFired.exchange(true)) {
            FirstFrameCallback cb;
            {
                std::lock_guard lock(m_cbMu);
                cb = m_firstFrameCb;
            }
            if (cb) cb();
        }
        recycleFrameBuffer(std::move(item.annexb));
    }
#else
    configureDecodeThreadScheduling();

    AVBufferRef* hwDeviceCtx = nullptr;
    AVCodecContext* codecCtx = nullptr;
    AVPacket* pkt = av_packet_alloc();
    std::vector<uint8_t> curSps;
    int64_t ptsCounter = 0;
    uint64_t decodeEmaUs = 0;
    uint64_t decQueueWaitEmaUs = 0;

    auto closeCodec = [&]() {
        if (codecCtx) {
            if (m_running.load()) {
                BeforeCodecCloseCallback cb;
                {
                    std::lock_guard lock(m_cbMu);
                    cb = m_beforeCodecCloseCb;
                }
                if (cb) {
                    cb();
                }
            } else {
                // Stopping path: LevelUpStreamView already invalidated/destroyed DKVideoRenderer
                // and stopped draw(), so cleaning AVFrameHolder here before freeing NVDEC is safe.
                AVFrameHolder::instance().cleanup();
            }
            avcodec_free_context(&codecCtx);
            codecCtx = nullptr;
        }
    };
    auto closeHw = [&]() {
        closeCodec();
        if (hwDeviceCtx) {
            av_buffer_unref(&hwDeviceCtx);
            hwDeviceCtx = nullptr;
        }
    };

    auto openCodec = [&](int w, int h) -> bool {
        closeCodec();
        if (!hwDeviceCtx) {
            const int err = av_hwdevice_ctx_create(&hwDeviceCtx, AV_HWDEVICE_TYPE_NVTEGRA, nullptr, nullptr, 0);
            if (err < 0) {
                char ebuf[128]{};
                av_strerror(err, ebuf, sizeof(ebuf));
                logError(std::string("[NVDEC] av_hwdevice_ctx_create failed: ") + ebuf);
                return false;
            }
        }
        const AVCodec* codec = avcodec_find_decoder(AV_CODEC_ID_H264);
        if (!codec) {
            logError("[NVDEC] AV_CODEC_ID_H264 decoder not found");
            return false;
        }
        codecCtx = avcodec_alloc_context3(codec);
        if (!codecCtx) {
            return false;
        }
        codecCtx->flags |= AV_CODEC_FLAG_OUTPUT_CORRUPT | AV_CODEC_FLAG_LOW_DELAY;
        codecCtx->flags2 |= AV_CODEC_FLAG2_SHOW_ALL | AV_CODEC_FLAG2_FAST;
        codecCtx->thread_type = FF_THREAD_FRAME;
        codecCtx->thread_count = 1;
        codecCtx->width = w;
        codecCtx->height = h;
        codecCtx->hw_device_ctx = av_buffer_ref(hwDeviceCtx);
        codecCtx->pix_fmt = AV_PIX_FMT_NVTEGRA;

        const int openErr = avcodec_open2(codecCtx, codec, nullptr);
        if (openErr < 0) {
            char ebuf[128]{};
            av_strerror(openErr, ebuf, sizeof(ebuf));
            logError(std::string("[NVDEC] avcodec_open2 failed: ") + ebuf);
            closeCodec();
            return false;
        }
        logInfo("[NVDEC] H.264 hardware decoder opened " + std::to_string(w) + "x" + std::to_string(h));
        return true;
    };

    while (m_running.load()) {
        FrameItem item;
        {
            std::unique_lock lock(m_queueMu);
            m_queueCv.wait(lock, [this]() { return !m_running.load() || !m_frameQueue.empty(); });
            if (!m_running.load()) break;
            item = std::move(m_frameQueue.front());
            m_frameQueue.pop_front();
        }
        if (item.queuedAtUs > 0) {
            const int64_t qWait = steadyMicrosNow() - item.queuedAtUs;
            const uint64_t sampleQ = static_cast<uint64_t>(std::clamp<int64_t>(qWait, 0, 999999));
            decQueueWaitEmaUs =
                (decQueueWaitEmaUs == 0) ? sampleQ : ((decQueueWaitEmaUs * 7ULL + sampleQ) / 8ULL);
            m_decodeQueueWaitUs.store(static_cast<uint32_t>(decQueueWaitEmaUs), std::memory_order_relaxed);
        }

        bool needKeyNow = false;
        {
            std::lock_guard lock(m_healMu);
            needKeyNow = m_heal.isNeedKey();
        }
        if (needKeyNow && !item.isKey) {
            m_skippedFrames.fetch_add(1);
            recycleFrameBuffer(std::move(item.annexb));
            continue;
        }

        std::vector<uint8_t> sps;
        const bool hasSps =
            (item.isKey || !codecCtx) &&
            findFirstSpsNalu(item.annexb.data(), item.dataLen, sps);
        if (codecCtx && hasSps && !curSps.empty() && sps != curSps) {
            logInfo("[NVDEC] SPS changed; reopening decoder");
            closeCodec();
        }

        if (!codecCtx) {
            int initW = m_width.load() > 0 ? m_width.load() : 1280;
            int initH = m_height.load() > 0 ? m_height.load() : 720;
            if (hasSps) {
                int pw = 0, ph = 0;
                if (parseH264SpsDimensions(sps.data(), sps.size(), pw, ph)) {
                    initW = pw;
                    initH = ph;
                }
                curSps = sps;
            }
            if (!openCodec(initW, initH)) {
                recycleFrameBuffer(std::move(item.annexb));
                requestRecoveryKeyFrame("NVDEC init failed");
                continue;
            }
            m_width.store(initW);
            m_height.store(initH);
        } else if (item.flushBeforeFeed) {
            logInfo("[NVDEC] recovery IDR arriving (" + std::to_string(m_framesDepacked.load()) + " frames)");
            // Do not invoke avcodec_flush_buffers(): on Tegra NVDEC hardware, H.264 IDR resets the DPB
            // natively according to spec without destroying active frame buffers or racing with deko3d.
            m_decoderResets.fetch_add(1);
        }

        pkt->data = item.annexb.data();
        pkt->size = static_cast<int>(item.dataLen);
        pkt->pts = ++ptsCounter;

        m_fedFrames.fetch_add(1);

        auto drain = [&]() -> int {
            int outCount = 0;
            while (true) {
                AVFrame* frame = AVFrameHolder::instance().acquireWriteFrame();
                if (!frame) {
                    return outCount;
                }
                const int r = avcodec_receive_frame(codecCtx, frame);
                if (r == AVERROR(EAGAIN) || r == AVERROR_EOF) {
                    AVFrameHolder::instance().recycleWriteFrame(frame);
                    return outCount;
                }
                if (r < 0) {
                    AVFrameHolder::instance().recycleWriteFrame(frame);
                    return r;
                }
                if (frame->width > 0 && frame->height > 0) {
                    m_width.store(frame->width);
                    m_height.store(frame->height);
                }
                AVFrameHolder::instance().pushTransferred(frame);
                outCount++;
            }
        };

        const auto decodeStart = std::chrono::steady_clock::now();
        int sendErr = avcodec_send_packet(codecCtx, pkt);
        int drained = 0;
        if (sendErr == AVERROR(EAGAIN)) {
            drained = drain();
            if (drained >= 0) {
                sendErr = avcodec_send_packet(codecCtx, pkt);
            }
        }
        int drained2 = 0;
        bool decodeErr = false;
        if (sendErr < 0 || drained < 0) {
            decodeErr = true;
        } else {
            drained2 = drain();
            if (drained2 < 0) {
                decodeErr = true;
            }
        }

        const int totalOut = std::max(0, drained) + std::max(0, drained2);
        recycleFrameBuffer(std::move(item.annexb));
        if (decodeErr) {
            m_decodeErrors.fetch_add(1);
        } else if (totalOut == 0) {
            m_noOutputFrames.fetch_add(1);
        } else {
            const auto elapsedUs = std::chrono::duration_cast<std::chrono::microseconds>(
                std::chrono::steady_clock::now() - decodeStart).count();
            const uint64_t sampleUs = static_cast<uint64_t>(
                std::clamp<int64_t>(elapsedUs / std::max(1, totalOut), 0, 999999));
            decodeEmaUs = (decodeEmaUs == 0) ? sampleUs : ((decodeEmaUs * 7ULL + sampleUs) / 8ULL);
            m_decodeTimeUs.store(static_cast<uint32_t>(decodeEmaUs), std::memory_order_relaxed);
            m_decodedFrames.fetch_add(static_cast<uint64_t>(totalOut));
            if (!m_firstFrameFired.exchange(true)) {
                logInfo("[NVDEC] first decoded frame delivered!");
                FirstFrameCallback cb;
                {
                    std::lock_guard lock(m_cbMu);
                    cb = m_firstFrameCb;
                }
                if (cb) cb();
            }
        }

        SelfHealPolicy::WatchdogAction act = SelfHealPolicy::WatchdogAction::None;
        {
            std::lock_guard lock(m_healMu);
            act = m_heal.onDecodeResult(totalOut > 0, decodeErr, unixMillisNow());
        }
        if (act == SelfHealPolicy::WatchdogAction::FlushAndRequestKey) {
            logWarn("[NVDEC] requesting IDR after no-output/error");
            // Do not call avcodec_flush_buffers(codecCtx); Tegra NVDEC clears reference frames on next IDR
            m_decoderResets.fetch_add(1);
            {
                std::lock_guard rtpLock(m_rtpMu);
                m_depack.markLoss();
            }
            triggerKeyFrameRequest();
        } else if (act == SelfHealPolicy::WatchdogAction::RebuildAndRequestKey) {
            logError("[NVDEC] rebuilding hardware decoder & requesting IDR after repeated failure");
            closeCodec();
            m_decoderResets.fetch_add(1);
            {
                std::lock_guard rtpLock(m_rtpMu);
                m_depack.markLoss();
            }
            triggerKeyFrameRequest();
        }
    }

    av_packet_free(&pkt);
    closeHw();
#endif
}

} // namespace levelup::video
