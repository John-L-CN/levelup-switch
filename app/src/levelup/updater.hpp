#pragma once

#include <atomic>
#include <cstdint>
#include <functional>
#include <string>
#include <string_view>
#include <vector>

namespace levelup::updater {

inline constexpr const char* kDefaultDataDir = "sdmc:/switch/levelup-nx";
inline constexpr const char* kDefaultFallbackInstallDir = "sdmc:/switch/LevelUp-NX";
inline constexpr uint64_t kMaxDecompressedNroBytes = 96ULL * 1024ULL * 1024ULL;

struct SemVer {
    int major = 0;
    int minor = 0;
    int patch = 0;
    bool valid = false;

    std::string str() const {
        return std::to_string(major) + "." + std::to_string(minor) + "." + std::to_string(patch);
    }
};

struct UpdateMirror {
    std::string name;
    std::string url;
    std::string encoding = "raw"; // "raw", "gzip", "zstd"
    uint64_t downloadSize = 0;
};

struct UpdateManifest {
    std::string version;
    std::string tag;
    std::string filename;
    uint64_t size = 0;
    std::string sha256;
    std::string publishedAt;
    std::string changelog;
    std::vector<UpdateMirror> mirrors;
    std::string sourceManifestUrl;
};

struct NroVerifyInfo {
    bool validMagic = false;
    uint32_t nroSize = 0;
    bool hasNacpVersion = false;
    std::string nacpVersion;
    uint64_t fileSize = 0;
};

struct InstallPlan {
    std::string installDir;
    std::string currentNroPath;
    std::string targetNroPath;
    std::string stagingPartPath;
    bool renamedToAvoidRunningOverwrite = false;
};

enum class Encoding {
    Raw,
    Gzip,
    Zstd,
};

struct DownloadProgress {
    std::string stage; // "connecting", "downloading", "verifying", "installing", "failover"
    size_t mirrorIndex = 0;
    size_t mirrorCount = 0;
    std::string mirrorName;
    uint64_t downloadedBytes = 0;
    uint64_t totalBytes = 0;
    double speedBytesPerSec = 0.0;
};

using ProgressCallback = std::function<void(const DownloadProgress&)>;

// Pure version & manifest helpers (host-testable)
bool parseSemVer(std::string_view text, SemVer& out);
int compareSemVer(const SemVer& a, const SemVer& b);
bool isNewerVersion(std::string_view remoteVer, std::string_view currentVer);
bool isSupportedEncoding(std::string_view enc);
bool parseEncoding(std::string_view enc, Encoding& out);
bool zstdSupported();

std::vector<std::string> defaultManifestUrls();
std::vector<std::string> resolveManifestUrls(std::string_view dataDir = kDefaultDataDir);

bool parseUpdateManifest(std::string_view rawJson,
                         UpdateManifest& out,
                         std::string* errOut = nullptr);

// Local path & NRO verification helpers (host-testable)
std::string sanitizeUpdateFilename(std::string_view candidate, std::string_view fallbackVersion);
InstallPlan resolveInstallPlan(std::string_view launchPath,
                               std::string_view targetFilename,
                               std::string_view fallbackDir = kDefaultFallbackInstallDir);

bool inspectNroFile(const std::string& path,
                    NroVerifyInfo& out,
                    std::string* errOut = nullptr);

bool verifyStagedNro(const std::string& stagingPath,
                     std::string_view expectedSha256Hex,
                     std::string_view actualSha256Hex,
                     uint64_t expectedSize,
                     std::string_view expectedVersion,
                     std::string* errOut = nullptr);

bool commitStagedNro(const InstallPlan& plan,
                     std::string_view currentVersion,
                     std::string_view newVersion,
                     std::string_view dataDir = kDefaultDataDir,
                     std::string* errOut = nullptr);

void cleanupPreviousVersionOnStartup(std::string_view launchPath,
                                     std::string_view currentVersion,
                                     std::string_view dataDir = kDefaultDataDir);

class StreamDecoderWriter {
  public:
    StreamDecoderWriter() = default;
    ~StreamDecoderWriter();

    StreamDecoderWriter(const StreamDecoderWriter&) = delete;
    StreamDecoderWriter& operator=(const StreamDecoderWriter&) = delete;

    bool open(const std::string& stagingPath, Encoding enc, std::string* errOut = nullptr);
    bool writeCompressed(const uint8_t* data, size_t len, std::string* errOut = nullptr);
    bool finish(uint64_t& outBytesWritten, std::string& outSha256Hex, std::string* errOut = nullptr);
    void abortAndRemove();

    uint64_t bytesWritten() const { return m_writtenBytes; }

  private:
    bool writeDecompressedChunk(const uint8_t* data, size_t len, std::string* errOut);
    void closeResources();

    struct Impl;
    Impl* m_impl = nullptr;
    Encoding m_encoding = Encoding::Raw;
    std::string m_path;
    uint64_t m_writtenBytes = 0;
    bool m_opened = false;
    bool m_finished = false;
};

// Network check & install (uses libcurl when LEVELUP_NO_CURL is not defined)
bool checkForUpdate(std::string_view currentVersion,
                    UpdateManifest& outManifest,
                    bool& outHasUpdate,
                    std::string* errOut = nullptr,
                    std::string_view dataDir = kDefaultDataDir,
                    const std::atomic<bool>* cancelFlag = nullptr);

bool downloadAndInstallUpdate(const UpdateManifest& manifest,
                              std::string_view launchPath,
                              std::string_view currentVersion,
                              const ProgressCallback& progressCb,
                              const std::atomic<bool>* cancelFlag,
                              std::string& outInstalledPath,
                              std::string* errOut = nullptr,
                              std::string_view dataDir = kDefaultDataDir);

// Switch hot-restart helpers
bool canHotRestartToNewNro();
bool scheduleHotRestart(const std::string& targetNroPath, std::string* errOut = nullptr);

} // namespace levelup::updater
