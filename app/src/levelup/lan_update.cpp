#if defined(LEVELUP_RX_PROFILE) || defined(LEVELUP_LAN_TEST)
#include "lan_update.hpp"
#include "updater.hpp"
#include <mbedtls/md.h>
#include <filesystem>
#include <string>
#include <cstdint>

namespace levelup {
namespace {

bool parseLength(const std::string& s, uint64_t& out) {
    if (s.empty() || s.size() > 8) return false;
    if (s.size() > 1 && s[0] == '0') return false;
    uint64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + static_cast<unsigned>(c - '0');
    }
    if (v < 1 || v > (32ULL * 1024ULL * 1024ULL)) return false;
    out = v;
    return true;
}

bool validVersion(const std::string& v) {
    size_t i = 0;
    int parts = 0;
    while (i <= v.size()) {
        size_t j = v.find('.', i);
        if (j == std::string::npos) j = v.size();
        size_t len = j - i;
        if (len < 1 || len > 5) return false;
        if (len > 1 && v[i] == '0') return false;
        for (size_t k = i; k < j; ++k) {
            if (v[k] < '0' || v[k] > '9') return false;
        }
        ++parts;
        if (j == v.size()) break;
        i = j + 1;
    }
    return parts == 3;
}

bool lowerHex64(const std::string& s) {
    if (s.size() != 64) return false;
    for (char c : s) {
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    }
    return true;
}

bool ctEqual64(const char* a, const char* b) {
    volatile unsigned char d = 0;
    for (size_t i = 0; i < 64; ++i) {
        d |= static_cast<unsigned char>(a[i] ^ b[i]);
    }
    return d == 0;
}

std::string toHex32(const unsigned char mac[32]) {
    static const char* hex = "0123456789abcdef";
    std::string s(64, '0');
    for (size_t i = 0; i < 32; ++i) {
        s[i * 2] = hex[mac[i] >> 4];
        s[i * 2 + 1] = hex[mac[i] & 0x0f];
    }
    return s;
}

bool pathExists(const std::string& p, bool& ok) {
    std::error_code ec;
    bool e = std::filesystem::exists(p, ec);
    ok = !ec;
    return e;
}

} // namespace

int installLanUpdate(const UploadHeaders& h, const char* updateKey, const Reader& reader) {
    uint64_t expectedSize = 0;
    if (!parseLength(h.length, expectedSize) || !validVersion(h.version)) return 400;
    if (!lowerHex64(h.sha) || !lowerHex64(h.signature)) return 400;
    if (!updateKey) return 500;

    if (std::char_traits<char>::length(updateKey) != 64) return 500;

    const mbedtls_md_info_t* md = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
    if (!md) return 500;

    std::string msg = "LevelUp-NX\n" + h.version + "\n" + h.length + "\n" + h.sha;
    unsigned char mac[32];
    if (mbedtls_md_hmac(md,
                        reinterpret_cast<const unsigned char*>(updateKey), 64,
                        reinterpret_cast<const unsigned char*>(msg.data()), msg.size(),
                        mac) != 0) {
        return 500;
    }

    std::string macHex = toHex32(mac);
    if (!ctEqual64(macHex.data(), h.signature.data())) return 403;
    if (!updater::isNewerVersion(h.version, APP_VERSION)) return 422;

    const std::string finalPath = "sdmc:/switch/LevelUp-NX-v" + h.version + ".nro";
    const std::string tempPath = "sdmc:/switch/.LevelUp-NX-v" + h.version + ".lan.part";

    bool ok = false;
    if (pathExists(finalPath, ok)) return ok ? 409 : 500;
    if (!ok) return 500;
    if (pathExists(tempPath, ok)) return ok ? 409 : 500;
    if (!ok) return 500;

    updater::StreamDecoderWriter w;
    if (!w.open(tempPath, updater::Encoding::Raw)) {
        std::error_code ec;
        std::filesystem::remove(tempPath, ec);
        return 500;
    }

    uint8_t buf[4096];
    uint64_t total = 0;
    while (total < expectedSize) {
        size_t want = sizeof(buf);
        uint64_t rem = expectedSize - total;
        if (rem < want) want = static_cast<size_t>(rem);

        int n = reader(buf, want);
        if (n <= 0 || static_cast<size_t>(n) > want) {
            w.abortAndRemove();
            return 408;
        }
        if (!w.writeCompressed(buf, static_cast<size_t>(n))) {
            w.abortAndRemove();
            return 500;
        }
        total += static_cast<uint64_t>(n);
    }

    uint64_t outSize = 0;
    std::string outSha;
    if (!w.finish(outSize, outSha)) {
        w.abortAndRemove();
        return 500;
    }
    if (outSize != expectedSize || outSha != h.sha) {
        w.abortAndRemove();
        return 422;
    }

    updater::NroVerifyInfo info{};
    if (!updater::inspectNroFile(tempPath, info) ||
        !info.validMagic ||
        !info.hasNacpVersion ||
        info.nacpVersion != h.version ||
        info.fileSize != expectedSize) {
        w.abortAndRemove();
        return 422;
    }

    if (pathExists(finalPath, ok)) {
        w.abortAndRemove();
        return ok ? 409 : 500;
    }
    if (!ok) {
        w.abortAndRemove();
        return 500;
    }

    std::error_code ec;
    std::filesystem::rename(tempPath, finalPath, ec);
    if (ec) {
        w.abortAndRemove();
        return 500;
    }
    return 201;
}

} // namespace levelup
#endif
