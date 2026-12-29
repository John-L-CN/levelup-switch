#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <string>

namespace levelup {

struct UploadHeaders {
    std::string length;
    std::string version;
    std::string sha;
    std::string signature;
};

using Reader = std::function<int(uint8_t*, size_t)>;

int installLanUpdate(const UploadHeaders&, const char* updateKey, const Reader&);

}  // namespace levelup
