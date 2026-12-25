#!/usr/bin/env python3
"""Idempotent Horizon OS (Nintendo Switch / libnx) patcher for MbedTLS 3.6.2 and libdatachannel."""

import argparse
from pathlib import Path
import sys


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8", newline="\n")


def replace_once(path: Path, old: str, new: str, marker: str, label: str) -> None:
    text = read_text(path)
    if marker in text:
        print(f"[skip] {label}: already patched")
        return
    if old not in text:
        raise RuntimeError(f"[FAIL] {label}: anchor not found in {path}")
    write_text(path, text.replace(old, new, 1))
    print(f"[ok]   {label}")


def patch_mbedtls(mbedtls_dir: Path) -> None:
    cfg = mbedtls_dir / "include/mbedtls/mbedtls_config.h"
    text = read_text(cfg)
    changed = False
    for macro in ("MBEDTLS_SSL_DTLS_SRTP", "MBEDTLS_THREADING_PTHREAD", "MBEDTLS_THREADING_C"):
        commented = f"//#define {macro}"
        enabled = f"#define {macro}"
        if commented in text:
            text = text.replace(commented, enabled, 1)
            changed = True
        elif enabled not in text:
            raise RuntimeError(f"[FAIL] mbedtls_config.h missing {macro}")
    if changed:
        write_text(cfg, text)
        print("[ok]   mbedtls_config.h (DTLS-SRTP + pthread threading)")
    else:
        print("[skip] mbedtls_config.h: already patched")

    entropy = mbedtls_dir / "library/entropy_poll.c"
    replace_once(
        entropy,
        "#if !defined(unix) && !defined(__unix__) && !defined(__unix) && \\\n"
        "    !defined(__APPLE__) && !defined(_WIN32) && !defined(__QNXNTO__) && \\\n"
        "    !defined(__HAIKU__) && !defined(__midipix__) && !defined(__MVS__)",
        "#if !defined(unix) && !defined(__unix__) && !defined(__unix) && \\\n"
        "    !defined(__APPLE__) && !defined(_WIN32) && !defined(__QNXNTO__) && \\\n"
        "    !defined(__HAIKU__) && !defined(__midipix__) && !defined(__MVS__) && \\\n"
        "    !defined(__SWITCH__)",
        "!defined(__SWITCH__)",
        "mbedtls entropy_poll.c platform guard",
    )
    replace_once(
        entropy,
        "#if defined(_WIN32) && !defined(EFIX64) && !defined(EFI32)",
        "#if defined(__SWITCH__)\n"
        "#include <switch.h>\n"
        "int mbedtls_platform_entropy_poll(void *data, unsigned char *output, size_t len,\n"
        "                                  size_t *olen)\n"
        "{\n"
        "    ((void) data);\n"
        "    *olen = 0;\n"
        "    Result rc = csrngInitialize();\n"
        "    if (R_FAILED(rc)) {\n"
        "        return MBEDTLS_ERR_ENTROPY_SOURCE_FAILED;\n"
        "    }\n"
        "    rc = csrngGetRandomBytes(output, len);\n"
        "    csrngExit();\n"
        "    if (R_FAILED(rc)) {\n"
        "        return MBEDTLS_ERR_ENTROPY_SOURCE_FAILED;\n"
        "    }\n"
        "    *olen = len;\n"
        "    return 0;\n"
        "}\n"
        "#elif defined(_WIN32) && !defined(EFIX64) && !defined(EFI32)",
        "csrngGetRandomBytes(output, len)",
        "mbedtls entropy_poll.c Switch csrng implementation",
    )

    net_sockets = mbedtls_dir / "library/net_sockets.c"
    replace_once(
        net_sockets,
        "#if !defined(unix) && !defined(__unix__) && !defined(__unix) && \\\n"
        "    !defined(__APPLE__) && !defined(_WIN32) && !defined(__QNXNTO__) && \\\n"
        "    !defined(__HAIKU__) && !defined(__midipix__)",
        "#if !defined(unix) && !defined(__unix__) && !defined(__unix) && \\\n"
        "    !defined(__APPLE__) && !defined(_WIN32) && !defined(__QNXNTO__) && \\\n"
        "    !defined(__HAIKU__) && !defined(__midipix__) && \\\n"
        "    !defined(__SWITCH__)",
        "!defined(__SWITCH__)",
        "mbedtls net_sockets.c guard",
    )

    platform_util = mbedtls_dir / "library/platform_util.c"
    replace_once(
        platform_util,
        "#if (defined(_POSIX_VERSION) && _POSIX_VERSION >= 199309L) || defined(__HAIKU__)",
        "#if (defined(_POSIX_VERSION) && _POSIX_VERSION >= 199309L) || defined(__HAIKU__) || defined(__SWITCH__)",
        "defined(__SWITCH__)",
        "mbedtls platform_util.c mbedtls_ms_time guard",
    )

    timing = mbedtls_dir / "library/timing.c"
    replace_once(
        timing,
        "#if !defined(unix) && !defined(__unix__) && !defined(__unix) && \\\n"
        "    !defined(__APPLE__) && !defined(_WIN32) && !defined(__QNXNTO__) && \\\n"
        "    !defined(__HAIKU__) && !defined(__midipix__)",
        "#if !defined(unix) && !defined(__unix__) && !defined(__unix) && \\\n"
        "    !defined(__APPLE__) && !defined(_WIN32) && !defined(__QNXNTO__) && \\\n"
        "    !defined(__HAIKU__) && !defined(__midipix__) && \\\n"
        "    !defined(__SWITCH__)",
        "!defined(__SWITCH__)",
        "mbedtls timing.c guard",
    )


def patch_libdatachannel(rtc_dir: Path) -> None:
    root_cmake = rtc_dir / "CMakeLists.txt"
    text = read_text(root_cmake)
    if "add_definitions(-D_GNU_SOURCE)" not in text:
        text = "add_definitions(-D_GNU_SOURCE)\n" + text
        write_text(root_cmake, text)
        print("[ok]   libdatachannel CMakeLists.txt (_GNU_SOURCE)")
    else:
        print("[skip] libdatachannel CMakeLists.txt (_GNU_SOURCE): already patched")

    replace_once(
        root_cmake,
        "elseif(USE_MBEDTLS)\n"
        "\tif(NOT TARGET MbedTLS::MbedTLS)\n"
        "\t\tfind_package(MbedTLS 3 REQUIRED)\n"
        "\tendif()",
        "elseif(USE_MBEDTLS)\n"
        "\tif(NOT TARGET MbedTLS::MbedTLS)\n"
        "\t\tfind_package(MbedTLS REQUIRED)\n"
        "\tendif()\n"
        "\tif(TARGET MbedTLS::mbedtls AND NOT TARGET MbedTLS::MbedTLS)\n"
        "\t\tadd_library(MbedTLS::MbedTLS INTERFACE IMPORTED)\n"
        "\t\ttarget_link_libraries(MbedTLS::MbedTLS INTERFACE MbedTLS::mbedtls MbedTLS::mbedx509 MbedTLS::mbedcrypto MbedTLS::p256m MbedTLS::everest)\n"
        "\tendif()",
        "TARGET MbedTLS::mbedtls AND NOT TARGET MbedTLS::MbedTLS",
        "libdatachannel CMakeLists.txt MbedTLS::MbedTLS alias",
    )

    poll_hpp = rtc_dir / "src/impl/pollinterrupter.hpp"
    replace_once(
        poll_hpp,
        "#ifdef _WIN32\n\tsocket_t mSock;",
        "#if defined(_WIN32) || defined(__SWITCH__)\n\tsocket_t mSock;",
        "defined(__SWITCH__)",
        "libdatachannel pollinterrupter.hpp",
    )
    replace_once(
        poll_hpp,
        '#include "common.hpp"\n#include "socket.hpp"',
        '#include "common.hpp"\n#include "socket.hpp"\n#if defined(__SWITCH__)\n// SWITCH-POLL-INTERRUPTER-MUTEX\n#include <mutex>\n#endif',
        "SWITCH-POLL-INTERRUPTER-MUTEX",
        "libdatachannel pollinterrupter.hpp mutex include",
    )
    replace_once(
        poll_hpp,
        "\tvoid prepare(struct pollfd &pfd);\n"
        "\tvoid process(struct pollfd &pfd);\n"
        "\tvoid interrupt();\n\n"
        "private:\n"
        "#if defined(_WIN32) || defined(__SWITCH__)\n"
        "\tsocket_t mSock;",
        "\tvoid prepare(struct pollfd &pfd);\n"
        "\tvoid process(struct pollfd &pfd);\n"
        "\tvoid interrupt();\n"
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-POLL-INTERRUPTER-RECOVERY\n"
        "\tvoid recreate();\n"
        "#endif\n\n"
        "private:\n"
        "#if defined(_WIN32) || defined(__SWITCH__)\n"
        "\tsocket_t mSock;\n"
        "#if defined(__SWITCH__)\n"
        "\tvoid openSocketLocked();\n"
        "\tmutable std::mutex mMutex;\n"
        "#endif",
        "SWITCH-POLL-INTERRUPTER-RECOVERY",
        "libdatachannel pollinterrupter.hpp recovery methods",
    )

    poll_cpp = rtc_dir / "src/impl/pollinterrupter.cpp"
    text = read_text(poll_cpp)
    if "defined(__SWITCH__)" not in text:
        text = text.replace("#ifndef _WIN32\n#include <fcntl.h>", "#if !defined(_WIN32) && !defined(__SWITCH__)\n#include <fcntl.h>")
        text = text.replace("#ifdef _WIN32", "#if defined(_WIN32) || defined(__SWITCH__)")
        text = text.replace('getaddrinfo("localhost", "0"', 'getaddrinfo("127.0.0.1", "0"')
        write_text(poll_cpp, text)
        print("[ok]   libdatachannel pollinterrupter.cpp")
    else:
        print("[skip] libdatachannel pollinterrupter.cpp: already patched")

    replace_once(
        poll_cpp,
        "#if !defined(_WIN32) && !defined(__SWITCH__)\n#include <fcntl.h>\n#include <unistd.h>\n#endif",
        "#if !defined(_WIN32) && !defined(__SWITCH__)\n#include <fcntl.h>\n#include <unistd.h>\n#endif\n"
        "#if defined(__SWITCH__)\n"
        "// SWITCH-POLL-INTERRUPTER-INCLUDES\n"
        "#include <arpa/inet.h>\n"
        "#include <cstring>\n"
        "#include <netinet/in.h>\n"
        "#endif",
        "SWITCH-POLL-INTERRUPTER-INCLUDES",
        "libdatachannel pollinterrupter.cpp Switch includes",
    )

    old_pollint_body = (
        "PollInterrupter::PollInterrupter() {\n"
        "#if defined(_WIN32) || defined(__SWITCH__)\n"
        "\tstruct addrinfo *ai = NULL;\n"
        "\tstruct addrinfo hints = {};\n"
        "\thints.ai_family = AF_UNSPEC;\n"
        "\thints.ai_socktype = SOCK_DGRAM;\n"
        "\thints.ai_protocol = IPPROTO_UDP;\n"
        "\thints.ai_flags = AI_PASSIVE | AI_NUMERICSERV;\n"
        "\tif (getaddrinfo(\"127.0.0.1\", \"0\", &hints, &ai) != 0)\n"
        "\t\tthrow std::runtime_error(\"Resolution failed for localhost address\");\n\n"
        "\ttry {\n"
        "\t\tmSock = ::socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);\n"
        "\t\tif (mSock == INVALID_SOCKET)\n"
        "\t\t\tthrow std::runtime_error(\"UDP socket creation failed\");\n\n"
        "\t\t// Set non-blocking\n"
        "\t\tctl_t nbio = 1;\n"
        "\t\t::ioctlsocket(mSock, FIONBIO, &nbio);\n\n"
        "\t\t// Bind\n"
        "\t\tif (::bind(mSock, ai->ai_addr, (socklen_t)ai->ai_addrlen) < 0)\n"
        "\t\t\tthrow std::runtime_error(\"Failed to bind UDP socket\");\n\n"
        "\t\t// Connect to self\n"
        "\t\tstruct sockaddr_storage addr;\n"
        "\t\tsocklen_t addrlen = sizeof(addr);\n"
        "\t\tif (::getsockname(mSock, reinterpret_cast<struct sockaddr *>(&addr), &addrlen) < 0)\n"
        "\t\t\tthrow std::runtime_error(\"getsockname failed\");\n\n"
        "\t\tif (::connect(mSock, reinterpret_cast<struct sockaddr *>(&addr), addrlen) < 0)\n"
        "\t\t\tthrow std::runtime_error(\"Failed to connect UDP socket\");\n\n"
        "\t} catch (...) {\n"
        "\t\tfreeaddrinfo(ai);\n"
        "\t\tif (mSock != INVALID_SOCKET)\n"
        "\t\t\t::closesocket(mSock);\n\n"
        "\t\tthrow;\n"
        "\t}\n\n"
        "\tfreeaddrinfo(ai);\n\n"
        "#else\n"
        "\tint pipefd[2];\n"
        "\tif (::pipe(pipefd) != 0)\n"
        "\t\tthrow std::runtime_error(\"Failed to create pipe\");\n\n"
        "\t::fcntl(pipefd[0], F_SETFL, O_NONBLOCK);\n"
        "\t::fcntl(pipefd[1], F_SETFL, O_NONBLOCK);\n"
        "\tmPipeOut = pipefd[1]; // read\n"
        "\tmPipeIn = pipefd[0];  // write\n"
        "#endif\n"
        "}\n\n"
        "PollInterrupter::~PollInterrupter() {\n"
        "#if defined(_WIN32) || defined(__SWITCH__)\n"
        "\t::closesocket(mSock);\n"
        "#else\n"
        "\t::close(mPipeIn);\n"
        "\t::close(mPipeOut);\n"
        "#endif\n"
        "}\n\n"
        "void PollInterrupter::prepare(struct pollfd &pfd) {\n"
        "#if defined(_WIN32) || defined(__SWITCH__)\n"
        "\tpfd.fd = mSock;\n"
        "#else\n"
        "\tpfd.fd = mPipeIn;\n"
        "#endif\n"
        "\tpfd.events = POLLIN;\n"
        "}\n\n"
        "void PollInterrupter::process(struct pollfd &pfd) {\n"
        "\tif (pfd.revents & POLLIN) {\n"
        "#if defined(_WIN32) || defined(__SWITCH__)\n"
        "\t\tchar dummy;\n"
        "\t\twhile (::recv(pfd.fd, &dummy, 1, 0) >= 0) {\n"
        "\t\t\t// Ignore\n"
        "\t\t}\n"
        "#else\n"
        "\t\tchar dummy;\n"
        "\t\twhile (::read(pfd.fd, &dummy, 1) > 0) {\n"
        "\t\t\t// Ignore\n"
        "\t\t}\n"
        "#endif\n"
        "\t}\n"
        "}\n\n"
        "void PollInterrupter::interrupt() {\n"
        "#if defined(_WIN32) || defined(__SWITCH__)\n"
        "\tif (::send(mSock, NULL, 0, 0) < 0 && sockerrno != SEAGAIN && sockerrno != SEWOULDBLOCK) {\n"
        "\t\tPLOG_WARNING << \"Writing to interrupter socket failed, errno=\" << sockerrno;\n"
        "\t}\n"
        "#else\n"
        "\tchar dummy = 0;\n"
        "\tif (::write(mPipeOut, &dummy, 1) < 0 && errno != EAGAIN && errno != EWOULDBLOCK) {\n"
        "\t\tPLOG_WARNING << \"Writing to interrupter pipe failed, errno=\" << errno;\n"
        "\t}\n"
        "#endif\n"
        "}"
    )

    new_pollint_body = (
        "#if defined(__SWITCH__)\n"
        "// SWITCH-POLL-INTERRUPTER-RECOVERY: bypass sfdnsres and recreate broken loopback socket across sleep\n"
        "void PollInterrupter::openSocketLocked() {\n"
        "\tif (mSock != INVALID_SOCKET) {\n"
        "\t\t::closesocket(mSock);\n"
        "\t\tmSock = INVALID_SOCKET;\n"
        "\t}\n\n"
        "\tsocket_t sock = ::socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);\n"
        "\tif (sock == INVALID_SOCKET)\n"
        "\t\tthrow std::runtime_error(\"UDP socket creation failed, errno=\" + std::to_string(sockerrno));\n\n"
        "\ttry {\n"
        "\t\tctl_t nbio = 1;\n"
        "\t\t::ioctlsocket(sock, FIONBIO, &nbio);\n\n"
        "\t\tstruct sockaddr_in sin {};\n"
        "\t\tsin.sin_family = AF_INET;\n"
        "\t\tsin.sin_addr.s_addr = htonl(INADDR_LOOPBACK);\n"
        "\t\tsin.sin_port = htons(0);\n"
        "\t\tif (::bind(sock, reinterpret_cast<const struct sockaddr *>(&sin), sizeof(sin)) < 0)\n"
        "\t\t\tthrow std::runtime_error(\"Failed to bind UDP socket, errno=\" + std::to_string(sockerrno));\n\n"
        "\t\tstruct sockaddr_in bound {};\n"
        "\t\tsocklen_t addrlen = sizeof(bound);\n"
        "\t\tif (::getsockname(sock, reinterpret_cast<struct sockaddr *>(&bound), &addrlen) < 0)\n"
        "\t\t\tthrow std::runtime_error(\"getsockname failed, errno=\" + std::to_string(sockerrno));\n\n"
        "\t\tif (bound.sin_addr.s_addr == 0)\n"
        "\t\t\tbound.sin_addr.s_addr = htonl(INADDR_LOOPBACK);\n\n"
        "\t\tif (::connect(sock, reinterpret_cast<const struct sockaddr *>(&bound), addrlen) < 0)\n"
        "\t\t\tthrow std::runtime_error(\"Failed to connect UDP socket, errno=\" + std::to_string(sockerrno));\n\n"
        "\t\tmSock = sock;\n"
        "\t} catch (...) {\n"
        "\t\t::closesocket(sock);\n"
        "\t\tthrow;\n"
        "\t}\n"
        "}\n\n"
        "PollInterrupter::PollInterrupter() : mSock(INVALID_SOCKET) {\n"
        "\tstd::lock_guard lock(mMutex);\n"
        "\topenSocketLocked();\n"
        "}\n\n"
        "PollInterrupter::~PollInterrupter() {\n"
        "\tstd::lock_guard lock(mMutex);\n"
        "\tif (mSock != INVALID_SOCKET) {\n"
        "\t\t::closesocket(mSock);\n"
        "\t\tmSock = INVALID_SOCKET;\n"
        "\t}\n"
        "}\n\n"
        "void PollInterrupter::recreate() {\n"
        "\tstd::lock_guard lock(mMutex);\n"
        "\ttry {\n"
        "\t\topenSocketLocked();\n"
        "\t} catch (const std::exception &e) {\n"
        "\t\tPLOG_WARNING << \"Failed to recreate interrupter socket: \" << e.what();\n"
        "\t}\n"
        "}\n\n"
        "void PollInterrupter::prepare(struct pollfd &pfd) {\n"
        "\tstd::lock_guard lock(mMutex);\n"
        "\tif (mSock == INVALID_SOCKET) {\n"
        "\t\ttry {\n"
        "\t\t\topenSocketLocked();\n"
        "\t\t} catch (const std::exception &e) {\n"
        "\t\t\tPLOG_WARNING << \"Failed to open interrupter socket in prepare(): \" << e.what();\n"
        "\t\t}\n"
        "\t}\n"
        "\tpfd.fd = mSock;\n"
        "\tpfd.events = POLLIN;\n"
        "\tpfd.revents = 0;\n"
        "}\n\n"
        "void PollInterrupter::process(struct pollfd &pfd) {\n"
        "\tstd::lock_guard lock(mMutex);\n"
        "\tif (pfd.revents & (POLLERR | POLLNVAL | POLLHUP)) {\n"
        "\t\tPLOG_WARNING << \"Interrupter socket error revents=\" << pfd.revents << \", recreating\";\n"
        "\t\ttry {\n"
        "\t\t\topenSocketLocked();\n"
        "\t\t} catch (const std::exception &e) {\n"
        "\t\t\tPLOG_WARNING << \"Failed to recreate interrupter socket: \" << e.what();\n"
        "\t\t}\n"
        "\t\treturn;\n"
        "\t}\n"
        "\tif (pfd.revents & POLLIN) {\n"
        "\t\tif (mSock == INVALID_SOCKET || mSock != pfd.fd)\n"
        "\t\t\treturn;\n"
        "\t\tchar dummy;\n"
        "\t\twhile (::recv(mSock, &dummy, 1, 0) >= 0) {\n"
        "\t\t\t// Ignore\n"
        "\t\t}\n"
        "\t\tconst int err = sockerrno;\n"
        "\t\tif (err != SEAGAIN && err != SEWOULDBLOCK && err != SEINTR) {\n"
        "\t\t\tPLOG_WARNING << \"Interrupter recv failed, errno=\" << err << \", recreating\";\n"
        "\t\t\ttry {\n"
        "\t\t\t\topenSocketLocked();\n"
        "\t\t\t} catch (const std::exception &e) {\n"
        "\t\t\t\tPLOG_WARNING << \"Failed to recreate interrupter socket: \" << e.what();\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t}\n"
        "}\n\n"
        "void PollInterrupter::interrupt() {\n"
        "\tstd::lock_guard lock(mMutex);\n"
        "\tif (mSock == INVALID_SOCKET) {\n"
        "\t\ttry {\n"
        "\t\t\topenSocketLocked();\n"
        "\t\t} catch (const std::exception &e) {\n"
        "\t\t\tPLOG_WARNING << \"Failed to open interrupter socket in interrupt(): \" << e.what();\n"
        "\t\t\treturn;\n"
        "\t\t}\n"
        "\t}\n"
        "\tchar dummy = 0;\n"
        "\tif (::send(mSock, &dummy, 1, 0) < 0 && sockerrno != SEAGAIN && sockerrno != SEWOULDBLOCK) {\n"
        "\t\tconst int err = sockerrno;\n"
        "\t\tPLOG_WARNING << \"Writing to interrupter socket failed, errno=\" << err << \", recreating\";\n"
        "\t\ttry {\n"
        "\t\t\topenSocketLocked();\n"
        "\t\t\t::send(mSock, &dummy, 1, 0);\n"
        "\t\t} catch (const std::exception &e) {\n"
        "\t\t\tPLOG_WARNING << \"Failed to recreate interrupter socket in interrupt(): \" << e.what();\n"
        "\t\t}\n"
        "\t}\n"
        "}\n"
        "#else\n"
        + old_pollint_body +
        "\n#endif"
    )
    replace_once(
        poll_cpp,
        old_pollint_body,
        new_pollint_body,
        "SWITCH-POLL-INTERRUPTER-RECOVERY",
        "libdatachannel pollinterrupter.cpp sleep-wake recovery",
    )

    pollsvc_cpp = rtc_dir / "src/impl/pollservice.cpp"
    replace_once(
        pollsvc_cpp,
        "#include <algorithm>\n#include <cassert>",
        "#include <algorithm>\n#include <cassert>\n#if defined(__SWITCH__)\n// SWITCH-POLL-SERVICE-INCLUDES\n#include <thread>\n#endif",
        "SWITCH-POLL-SERVICE-INCLUDES",
        "libdatachannel pollservice.cpp Switch includes",
    )
    replace_once(
        pollsvc_cpp,
        "\t\t\t\tif (next) {\n"
        "\t\t\t\t\tauto msecs = duration_cast<milliseconds>(\n"
        "\t\t\t\t\t    std::max(clock::duration::zero(), *next - clock::now() + 1ms));\n"
        "\t\t\t\t\tPLOG_VERBOSE << \"Entering poll, timeout=\" << msecs.count() << \"ms\";\n"
        "\t\t\t\t\ttimeout = static_cast<int>(msecs.count());\n"
        "\t\t\t\t} else {\n"
        "\t\t\t\t\tPLOG_VERBOSE << \"Entering poll\";\n"
        "\t\t\t\t\ttimeout = -1;\n"
        "\t\t\t\t}\n\n"
        "\t\t\t\tret = ::poll(pfds.data(), static_cast<nfds_t>(pfds.size()), timeout);\n\n"
        "\t\t\t\tPLOG_VERBOSE << \"Exiting poll\";\n\n"
        "\t\t\t} while (ret < 0 && (sockerrno == SEINTR || sockerrno == SEAGAIN));\n\n"
        "\t\t\tif (ret < 0) {\n"
        "#ifdef _WIN32\n"
        "\t\t\t\tif (sockerrno == WSAENOTSOCK)\n"
        "\t\t\t\t\tcontinue; // prepare again as the fd has been removed\n"
        "#endif\n"
        "\t\t\t\tthrow std::runtime_error(\"poll failed, errno=\" + std::to_string(sockerrno));\n"
        "\t\t\t}",
        "\t\t\t\tif (next) {\n"
        "\t\t\t\t\tauto msecs = duration_cast<milliseconds>(\n"
        "\t\t\t\t\t    std::max(clock::duration::zero(), *next - clock::now() + 1ms));\n"
        "\t\t\t\t\tPLOG_VERBOSE << \"Entering poll, timeout=\" << msecs.count() << \"ms\";\n"
        "\t\t\t\t\ttimeout = static_cast<int>(msecs.count());\n"
        "\t\t\t\t} else {\n"
        "\t\t\t\t\tPLOG_VERBOSE << \"Entering poll\";\n"
        "\t\t\t\t\ttimeout = -1;\n"
        "\t\t\t\t}\n"
        "#if defined(__SWITCH__)\n"
        "\t\t\t\t// SWITCH-POLL-SERVICE-RECOVERY: never sleep indefinitely across Horizon OS suspend\n"
        "\t\t\t\tif (timeout < 0 || timeout > 1000) {\n"
        "\t\t\t\t\ttimeout = 1000;\n"
        "\t\t\t\t}\n"
        "#endif\n\n"
        "\t\t\t\tret = ::poll(pfds.data(), static_cast<nfds_t>(pfds.size()), timeout);\n\n"
        "\t\t\t\tPLOG_VERBOSE << \"Exiting poll\";\n\n"
        "\t\t\t} while (ret < 0 && (sockerrno == SEINTR || sockerrno == SEAGAIN));\n\n"
        "\t\t\tif (ret < 0) {\n"
        "#ifdef _WIN32\n"
        "\t\t\t\tif (sockerrno == WSAENOTSOCK)\n"
        "\t\t\t\t\tcontinue; // prepare again as the fd has been removed\n"
        "#endif\n"
        "#if defined(__SWITCH__)\n"
        "\t\t\t\tconst int err = sockerrno;\n"
        "\t\t\t\tPLOG_WARNING << \"PollService::poll failed on Switch, errno=\" << err\n"
        "\t\t\t\t             << \"; recovering interrupter and pruning bad sockets\";\n"
        "\t\t\t\tstd::vector<std::pair<std::function<void(Event)>, Event>> failedCallbacks;\n"
        "\t\t\t\t{\n"
        "\t\t\t\t\tstd::unique_lock lock(mMutex);\n"
        "\t\t\t\t\tif (mInterrupter) {\n"
        "\t\t\t\t\t\tmInterrupter->recreate();\n"
        "\t\t\t\t\t}\n"
        "\t\t\t\t\tif (mSocks) {\n"
        "\t\t\t\t\t\tfor (auto it = mSocks->begin(); it != mSocks->end();) {\n"
        "\t\t\t\t\t\t\tstruct pollfd probe {};\n"
        "\t\t\t\t\t\t\tprobe.fd = it->first;\n"
        "\t\t\t\t\t\t\tprobe.events = POLLERR;\n"
        "\t\t\t\t\t\t\tprobe.revents = 0;\n"
        "\t\t\t\t\t\t\tconst int probeRet = ::poll(&probe, 1, 0);\n"
        "\t\t\t\t\t\t\tif (probeRet < 0 || (probe.revents & (POLLNVAL | POLLERR))) {\n"
        "\t\t\t\t\t\t\t\tif (it->second.params.callback) {\n"
        "\t\t\t\t\t\t\t\t\tfailedCallbacks.emplace_back(\n"
        "\t\t\t\t\t\t\t\t\t    std::move(it->second.params.callback), Event::Error);\n"
        "\t\t\t\t\t\t\t\t}\n"
        "\t\t\t\t\t\t\t\tit = mSocks->erase(it);\n"
        "\t\t\t\t\t\t\t} else {\n"
        "\t\t\t\t\t\t\t\t++it;\n"
        "\t\t\t\t\t\t\t}\n"
        "\t\t\t\t\t\t}\n"
        "\t\t\t\t\t}\n"
        "\t\t\t\t}\n"
        "\t\t\t\tfor (auto &[callback, event] : failedCallbacks) {\n"
        "\t\t\t\t\ttry {\n"
        "\t\t\t\t\t\tcallback(event);\n"
        "\t\t\t\t\t} catch (const std::exception &e) {\n"
        "\t\t\t\t\t\tPLOG_WARNING << e.what();\n"
        "\t\t\t\t\t}\n"
        "\t\t\t\t}\n"
        "\t\t\t\tstd::this_thread::sleep_for(50ms);\n"
        "\t\t\t\tcontinue;\n"
        "#else\n"
        "\t\t\t\tthrow std::runtime_error(\"poll failed, errno=\" + std::to_string(sockerrno));\n"
        "#endif\n"
        "\t\t\t}",
        "SWITCH-POLL-SERVICE-RECOVERY",
        "libdatachannel pollservice.cpp finite timeout and sleep recovery",
    )

    sctp_cpp = rtc_dir / "src/impl/sctptransport.cpp"
    replace_once(
        sctp_cpp,
        '#include "sctptransport.hpp"',
        '#include "sctptransport.hpp"\n#include <arpa/inet.h>',
        "<arpa/inet.h>",
        "libdatachannel sctptransport.cpp",
    )

    sock_hpp = rtc_dir / "src/impl/socket.hpp"
    replace_once(
        sock_hpp,
        "#ifdef __ANDROID__\n#define NO_IFADDRS",
        "#if defined(__ANDROID__) || defined(__SWITCH__)\n#define NO_IFADDRS",
        "defined(__SWITCH__)",
        "libdatachannel socket.hpp (NO_IFADDRS)",
    )

    ws_cpp = rtc_dir / "src/impl/wstransport.cpp"
    replace_once(
        ws_cpp,
        '\tcase CLOSE: {\n\t\tPLOG_INFO << "WebSocket closed";',
        '\tcase CLOSE: {\n'
        '\t\t// SWITCH-WS-CLOSE-LOG: surface gateway close code/reason for diagnostics\n'
        '\t\tif (frame.length >= 2) {\n'
        '\t\t\tconst unsigned int closeCode =\n'
        '\t\t\t    (unsigned int)((unsigned char)frame.payload[0] << 8) |\n'
        '\t\t\t    (unsigned char)frame.payload[1];\n'
        '\t\t\tstd::string closeReason(\n'
        '\t\t\t    reinterpret_cast<const char *>(frame.payload) + 2, frame.length - 2);\n'
        '\t\t\tPLOG_WARNING << "WebSocket closed by peer: code=" << closeCode\n'
        '\t\t\t             << " reason=" << closeReason;\n'
        '\t\t} else {\n'
        '\t\t\tPLOG_WARNING << "WebSocket closed by peer without a code";\n'
        '\t\t}\n'
        '\t\tPLOG_INFO << "WebSocket closed";',
        "SWITCH-WS-CLOSE-LOG",
        "libdatachannel wstransport.cpp close code/reason log",
    )

    cand_cpp = rtc_dir / "src/candidate.cpp"
    replace_once(
        cand_cpp,
        "#else\n#include <netdb.h>",
        "#else\n// SWITCH-CANDIDATE-INCLUDES\n#include <arpa/inet.h>\n#include <netdb.h>",
        "SWITCH-CANDIDATE-INCLUDES",
        "libdatachannel candidate.cpp arpa/inet.h include",
    )
    replace_once(
        cand_cpp,
        "bool Candidate::resolve(ResolveMode mode) {\n"
        "\tPLOG_VERBOSE << \"Resolving candidate (mode=\"\n"
        "\t             << (mode == ResolveMode::Simple ? \"simple\" : \"lookup\") << \"): \" << mNode << ' '\n"
        "\t             << mService;\n\n"
        "\t// Try to resolve the node and service\n"
        "\tstruct addrinfo hints = {};\n"
        "\thints.ai_family = AF_UNSPEC;\n"
        "\thints.ai_flags = AI_ADDRCONFIG;\n"
        "\tif (mTransportType == TransportType::Udp) {\n"
        "\t\thints.ai_socktype = SOCK_DGRAM;\n"
        "\t\thints.ai_protocol = IPPROTO_UDP;\n"
        "\t} else if (mTransportType != TransportType::Unknown) {\n"
        "\t\thints.ai_socktype = SOCK_STREAM;\n"
        "\t\thints.ai_protocol = IPPROTO_TCP;\n"
        "\t}\n\n"
        "\tif (mode == ResolveMode::Simple)\n"
        "\t\thints.ai_flags |= AI_NUMERICHOST;\n\n"
        "\tstruct addrinfo *result = nullptr;\n"
        "\tif (getaddrinfo(mNode.c_str(), mService.c_str(), &hints, &result) == 0) {\n"
        "\t\tfor (auto p = result; p; p = p->ai_next) {\n"
        "\t\t\tif (p->ai_family == AF_INET || p->ai_family == AF_INET6) {\n"
        "\t\t\t\tchar nodebuffer[MAX_NUMERICNODE_LEN];\n"
        "\t\t\t\tchar servbuffer[MAX_NUMERICSERV_LEN];\n"
        "\t\t\t\tif (getnameinfo(p->ai_addr, socklen_t(p->ai_addrlen), nodebuffer,\n"
        "\t\t\t\t                MAX_NUMERICNODE_LEN, servbuffer, MAX_NUMERICSERV_LEN,\n"
        "\t\t\t\t                NI_NUMERICHOST | NI_NUMERICSERV) == 0) {\n"
        "\t\t\t\t\ttry {\n"
        "\t\t\t\t\t\tmPort = uint16_t(std::stoul(servbuffer));\n"
        "\t\t\t\t\t} catch (...) {\n"
        "\t\t\t\t\t\treturn false;\n"
        "\t\t\t\t\t}\n"
        "\t\t\t\t\tmAddress = nodebuffer;\n"
        "\t\t\t\t\tmFamily = p->ai_family == AF_INET6 ? Family::Ipv6 : Family::Ipv4;\n"
        "\t\t\t\t\tPLOG_VERBOSE << \"Resolved candidate: \" << mAddress << ' ' << mPort;\n"
        "\t\t\t\t\tbreak;\n"
        "\t\t\t\t}\n"
        "\t\t\t}\n"
        "\t\t}\n\n"
        "\t\tfreeaddrinfo(result);\n"
        "\t}\n\n"
        "\treturn mFamily != Family::Unresolved;\n"
        "}",
        "bool Candidate::resolve(ResolveMode mode) {\n"
        "\tPLOG_VERBOSE << \"Resolving candidate (mode=\"\n"
        "\t             << (mode == ResolveMode::Simple ? \"simple\" : \"lookup\") << \"): \" << mNode << ' '\n"
        "\t             << mService;\n\n"
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-CANDIDATE-RESOLVE: Horizon sfdnsres getnameinfo() ignores NI_NUMERICHOST and\n"
        "\t// fails on numeric IPs, and AI_ADDRCONFIG rejects valid candidates.\n"
        "\tbool portValid = false;\n"
        "\tuint16_t parsedPort = 0;\n"
        "\tif (!mService.empty()) {\n"
        "\t\tbool allDigits = true;\n"
        "\t\tfor (unsigned char ch : mService) {\n"
        "\t\t\tif (!std::isdigit(ch)) {\n"
        "\t\t\t\tallDigits = false;\n"
        "\t\t\t\tbreak;\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t\tif (allDigits) {\n"
        "\t\t\ttry {\n"
        "\t\t\t\tsize_t idx = 0;\n"
        "\t\t\t\tconst unsigned long val = std::stoul(mService, &idx, 10);\n"
        "\t\t\t\tif (idx == mService.size() && val <= 65535UL) {\n"
        "\t\t\t\t\tparsedPort = uint16_t(val);\n"
        "\t\t\t\t\tportValid = true;\n"
        "\t\t\t\t}\n"
        "\t\t\t} catch (...) {\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t}\n\n"
        "\tif (portValid) {\n"
        "\t\tchar nodebuffer[INET6_ADDRSTRLEN];\n"
        "\t\tstruct in_addr in4;\n"
        "\t\tif (inet_pton(AF_INET, mNode.c_str(), &in4) == 1 &&\n"
        "\t\t    inet_ntop(AF_INET, &in4, nodebuffer, sizeof(nodebuffer)) != nullptr) {\n"
        "\t\t\tmPort = parsedPort;\n"
        "\t\t\tmAddress = nodebuffer;\n"
        "\t\t\tmFamily = Family::Ipv4;\n"
        "\t\t\tPLOG_VERBOSE << \"Resolved candidate: \" << mAddress << ' ' << mPort;\n"
        "\t\t\treturn true;\n"
        "\t\t}\n"
        "\t\tstruct in6_addr in6;\n"
        "\t\tif (inet_pton(AF_INET6, mNode.c_str(), &in6) == 1 &&\n"
        "\t\t    inet_ntop(AF_INET6, &in6, nodebuffer, sizeof(nodebuffer)) != nullptr) {\n"
        "\t\t\tmPort = parsedPort;\n"
        "\t\t\tmAddress = nodebuffer;\n"
        "\t\t\tmFamily = Family::Ipv6;\n"
        "\t\t\tPLOG_VERBOSE << \"Resolved candidate: \" << mAddress << ' ' << mPort;\n"
        "\t\t\treturn true;\n"
        "\t\t}\n"
        "\t}\n\n"
        "\tif (mode == ResolveMode::Simple)\n"
        "\t\treturn false;\n\n"
        "\tstruct addrinfo hints = {};\n"
        "\thints.ai_family = AF_INET;\n"
        "\tif (mTransportType == TransportType::Udp) {\n"
        "\t\thints.ai_socktype = SOCK_DGRAM;\n"
        "\t\thints.ai_protocol = IPPROTO_UDP;\n"
        "\t} else if (mTransportType != TransportType::Unknown) {\n"
        "\t\thints.ai_socktype = SOCK_STREAM;\n"
        "\t\thints.ai_protocol = IPPROTO_TCP;\n"
        "\t}\n\n"
        "\tstruct addrinfo *result = nullptr;\n"
        "\tif (getaddrinfo(mNode.c_str(), mService.c_str(), &hints, &result) == 0) {\n"
        "\t\tfor (auto p = result; p; p = p->ai_next) {\n"
        "\t\t\tchar nodebuffer[INET6_ADDRSTRLEN];\n"
        "\t\t\tif (p->ai_family == AF_INET) {\n"
        "\t\t\t\tconst auto *sin4 = reinterpret_cast<const struct sockaddr_in *>(p->ai_addr);\n"
        "\t\t\t\tif (inet_ntop(AF_INET, &sin4->sin_addr, nodebuffer, sizeof(nodebuffer))) {\n"
        "\t\t\t\t\tmPort = ntohs(sin4->sin_port);\n"
        "\t\t\t\t\tmAddress = nodebuffer;\n"
        "\t\t\t\t\tmFamily = Family::Ipv4;\n"
        "\t\t\t\t\tPLOG_VERBOSE << \"Resolved candidate: \" << mAddress << ' ' << mPort;\n"
        "\t\t\t\t\tbreak;\n"
        "\t\t\t\t}\n"
        "\t\t\t} else if (p->ai_family == AF_INET6) {\n"
        "\t\t\t\tconst auto *sin6 = reinterpret_cast<const struct sockaddr_in6 *>(p->ai_addr);\n"
        "\t\t\t\tif (inet_ntop(AF_INET6, &sin6->sin6_addr, nodebuffer, sizeof(nodebuffer))) {\n"
        "\t\t\t\t\tmPort = ntohs(sin6->sin6_port);\n"
        "\t\t\t\t\tmAddress = nodebuffer;\n"
        "\t\t\t\t\tmFamily = Family::Ipv6;\n"
        "\t\t\t\t\tPLOG_VERBOSE << \"Resolved candidate: \" << mAddress << ' ' << mPort;\n"
        "\t\t\t\t\tbreak;\n"
        "\t\t\t\t}\n"
        "\t\t\t}\n"
        "\t\t}\n\n"
        "\t\tfreeaddrinfo(result);\n"
        "\t}\n\n"
        "\treturn mFamily != Family::Unresolved;\n"
        "#else\n"
        "\t// Try to resolve the node and service\n"
        "\tstruct addrinfo hints = {};\n"
        "\thints.ai_family = AF_UNSPEC;\n"
        "\thints.ai_flags = AI_ADDRCONFIG;\n"
        "\tif (mTransportType == TransportType::Udp) {\n"
        "\t\thints.ai_socktype = SOCK_DGRAM;\n"
        "\t\thints.ai_protocol = IPPROTO_UDP;\n"
        "\t} else if (mTransportType != TransportType::Unknown) {\n"
        "\t\thints.ai_socktype = SOCK_STREAM;\n"
        "\t\thints.ai_protocol = IPPROTO_TCP;\n"
        "\t}\n\n"
        "\tif (mode == ResolveMode::Simple)\n"
        "\t\thints.ai_flags |= AI_NUMERICHOST;\n\n"
        "\tstruct addrinfo *result = nullptr;\n"
        "\tif (getaddrinfo(mNode.c_str(), mService.c_str(), &hints, &result) == 0) {\n"
        "\t\tfor (auto p = result; p; p = p->ai_next) {\n"
        "\t\t\tif (p->ai_family == AF_INET || p->ai_family == AF_INET6) {\n"
        "\t\t\t\tchar nodebuffer[MAX_NUMERICNODE_LEN];\n"
        "\t\t\t\tchar servbuffer[MAX_NUMERICSERV_LEN];\n"
        "\t\t\t\tif (getnameinfo(p->ai_addr, socklen_t(p->ai_addrlen), nodebuffer,\n"
        "\t\t\t\t                MAX_NUMERICNODE_LEN, servbuffer, MAX_NUMERICSERV_LEN,\n"
        "\t\t\t\t                NI_NUMERICHOST | NI_NUMERICSERV) == 0) {\n"
        "\t\t\t\t\ttry {\n"
        "\t\t\t\t\t\tmPort = uint16_t(std::stoul(servbuffer));\n"
        "\t\t\t\t\t} catch (...) {\n"
        "\t\t\t\t\t\treturn false;\n"
        "\t\t\t\t\t}\n"
        "\t\t\t\t\tmAddress = nodebuffer;\n"
        "\t\t\t\t\tmFamily = p->ai_family == AF_INET6 ? Family::Ipv6 : Family::Ipv4;\n"
        "\t\t\t\t\tPLOG_VERBOSE << \"Resolved candidate: \" << mAddress << ' ' << mPort;\n"
        "\t\t\t\t\tbreak;\n"
        "\t\t\t\t}\n"
        "\t\t\t}\n"
        "\t\t}\n\n"
        "\t\tfreeaddrinfo(result);\n"
        "\t}\n\n"
        "\treturn mFamily != Family::Unresolved;\n"
        "#endif\n"
        "}",
        "SWITCH-CANDIDATE-RESOLVE",
        "libdatachannel candidate.cpp resolve without getnameinfo/AI_ADDRCONFIG",
    )

    tcp_cpp = rtc_dir / "src/impl/tcptransport.cpp"
    replace_once(
        tcp_cpp,
        "#ifndef _WIN32\n#include <fcntl.h>\n#include <unistd.h>\n#endif",
        "#ifndef _WIN32\n// SWITCH-TCP-INCLUDES\n#include <arpa/inet.h>\n#include <cstdio>\n#include <fcntl.h>\n#include <unistd.h>\n#endif",
        "SWITCH-TCP-INCLUDES",
        "libdatachannel tcptransport.cpp includes",
    )
    replace_once(
        tcp_cpp,
        "\tchar node[MAX_NUMERICNODE_LEN];\n"
        "\tchar serv[MAX_NUMERICSERV_LEN];\n"
        "\tif (::getnameinfo(reinterpret_cast<struct sockaddr *>(&addr), addrlen, node,\n"
        "\t                  MAX_NUMERICNODE_LEN, serv, MAX_NUMERICSERV_LEN,\n"
        "\t                  NI_NUMERICHOST | NI_NUMERICSERV) != 0)\n"
        "\t\tthrow std::runtime_error(\"getnameinfo failed\");",
        "\tchar node[MAX_NUMERICNODE_LEN];\n"
        "\tchar serv[MAX_NUMERICSERV_LEN];\n"
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-TCP-GETNAMEINFO-1\n"
        "\tif (addr.ss_family == AF_INET) {\n"
        "\t\tconst auto *sin4 = reinterpret_cast<const struct sockaddr_in *>(&addr);\n"
        "\t\tif (!inet_ntop(AF_INET, &sin4->sin_addr, node, MAX_NUMERICNODE_LEN))\n"
        "\t\t\tthrow std::runtime_error(\"inet_ntop failed\");\n"
        "\t\tstd::snprintf(serv, MAX_NUMERICSERV_LEN, \"%u\", (unsigned)ntohs(sin4->sin_port));\n"
        "\t} else if (addr.ss_family == AF_INET6) {\n"
        "\t\tconst auto *sin6 = reinterpret_cast<const struct sockaddr_in6 *>(&addr);\n"
        "\t\tif (!inet_ntop(AF_INET6, &sin6->sin6_addr, node, MAX_NUMERICNODE_LEN))\n"
        "\t\t\tthrow std::runtime_error(\"inet_ntop failed\");\n"
        "\t\tstd::snprintf(serv, MAX_NUMERICSERV_LEN, \"%u\", (unsigned)ntohs(sin6->sin6_port));\n"
        "\t} else {\n"
        "\t\tthrow std::runtime_error(\"Unsupported address family\");\n"
        "\t}\n"
        "#else\n"
        "\tif (::getnameinfo(reinterpret_cast<struct sockaddr *>(&addr), addrlen, node,\n"
        "\t                  MAX_NUMERICNODE_LEN, serv, MAX_NUMERICSERV_LEN,\n"
        "\t                  NI_NUMERICHOST | NI_NUMERICSERV) != 0)\n"
        "\t\tthrow std::runtime_error(\"getnameinfo failed\");\n"
        "#endif",
        "SWITCH-TCP-GETNAMEINFO-1",
        "libdatachannel tcptransport.cpp getnameinfo #1",
    )
    replace_once(
        tcp_cpp,
        "\t\thints.ai_flags = AI_ADDRCONFIG;",
        "#if defined(__SWITCH__)\n"
        "\t\t// SWITCH-TCP-NO-ADDRCONFIG\n"
        "\t\thints.ai_flags = 0;\n"
        "#else\n"
        "\t\thints.ai_flags = AI_ADDRCONFIG;\n"
        "#endif",
        "SWITCH-TCP-NO-ADDRCONFIG",
        "libdatachannel tcptransport.cpp strip AI_ADDRCONFIG",
    )
    replace_once(
        tcp_cpp,
        "\t\tchar node[MAX_NUMERICNODE_LEN];\n"
        "\t\tchar serv[MAX_NUMERICSERV_LEN];\n"
        "\t\tif (getnameinfo(addr, addrlen, node, MAX_NUMERICNODE_LEN, serv, MAX_NUMERICSERV_LEN,\n"
        "\t\t                NI_NUMERICHOST | NI_NUMERICSERV) == 0) {\n"
        "\t\t\tPLOG_DEBUG << \"Trying address \" << node << \":\" << serv;\n"
        "\t\t}",
        "\t\tchar node[MAX_NUMERICNODE_LEN];\n"
        "\t\tchar serv[MAX_NUMERICSERV_LEN];\n"
        "#if defined(__SWITCH__)\n"
        "\t\t// SWITCH-TCP-GETNAMEINFO-2\n"
        "\t\tbool formatted = false;\n"
        "\t\tif (addr->sa_family == AF_INET) {\n"
        "\t\t\tconst auto *sin4 = reinterpret_cast<const struct sockaddr_in *>(addr);\n"
        "\t\t\tif (inet_ntop(AF_INET, &sin4->sin_addr, node, MAX_NUMERICNODE_LEN)) {\n"
        "\t\t\t\tstd::snprintf(serv, MAX_NUMERICSERV_LEN, \"%u\", (unsigned)ntohs(sin4->sin_port));\n"
        "\t\t\t\tformatted = true;\n"
        "\t\t\t}\n"
        "\t\t} else if (addr->sa_family == AF_INET6) {\n"
        "\t\t\tconst auto *sin6 = reinterpret_cast<const struct sockaddr_in6 *>(addr);\n"
        "\t\t\tif (inet_ntop(AF_INET6, &sin6->sin6_addr, node, MAX_NUMERICNODE_LEN)) {\n"
        "\t\t\t\tstd::snprintf(serv, MAX_NUMERICSERV_LEN, \"%u\", (unsigned)ntohs(sin6->sin6_port));\n"
        "\t\t\t\tformatted = true;\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t\tif (formatted) {\n"
        "\t\t\tPLOG_DEBUG << \"Trying address \" << node << \":\" << serv;\n"
        "\t\t}\n"
        "#else\n"
        "\t\tif (getnameinfo(addr, addrlen, node, MAX_NUMERICNODE_LEN, serv, MAX_NUMERICSERV_LEN,\n"
        "\t\t                NI_NUMERICHOST | NI_NUMERICSERV) == 0) {\n"
        "\t\t\tPLOG_DEBUG << \"Trying address \" << node << \":\" << serv;\n"
        "\t\t}\n"
        "#endif",
        "SWITCH-TCP-GETNAMEINFO-2",
        "libdatachannel tcptransport.cpp getnameinfo #2",
    )
    replace_once(
        tcp_cpp,
        "\t\tPLOG_DEBUG << \"Resolving \" << mHostname << \":\" << mService;\n\n"
        "\t\tstruct addrinfo hints = {};\n"
        "\t\thints.ai_family = AF_UNSPEC;\n"
        "\t\thints.ai_socktype = SOCK_STREAM;\n"
        "\t\thints.ai_protocol = IPPROTO_TCP;\n"
        "#if defined(__SWITCH__)\n"
        "\t\t// SWITCH-TCP-NO-ADDRCONFIG\n"
        "\t\thints.ai_flags = 0;\n"
        "#else\n"
        "\t\thints.ai_flags = AI_ADDRCONFIG;\n"
        "#endif\n\n"
        "\t\tstruct addrinfo *result = nullptr;\n"
        "\t\tif (getaddrinfo(mHostname.c_str(), mService.c_str(), &hints, &result))\n"
        "\t\t\tthrow std::runtime_error(\"Resolution failed for \\\"\" + mHostname + \":\" + mService +\n"
        "\t\t\t                         \"\\\"\");\n\n"
        "\t\ttry {\n"
        "\t\t\tstruct addrinfo *ai = result;\n"
        "\t\t\twhile (ai) {\n"
        "\t\t\t\tstruct sockaddr_storage addr;\n"
        "\t\t\t\tstd::memcpy(&addr, ai->ai_addr, ai->ai_addrlen);\n"
        "\t\t\t\tmResolved.emplace_back(addr, socklen_t(ai->ai_addrlen));\n"
        "\t\t\t\tai = ai->ai_next;\n"
        "\t\t\t}\n\n"
        "\t\t} catch (...) {\n"
        "\t\t\tfreeaddrinfo(result);\n"
        "\t\t\tthrow;\n"
        "\t\t}\n\n"
        "\t\tfreeaddrinfo(result);",
        "\t\tPLOG_DEBUG << \"Resolving \" << mHostname << \":\" << mService;\n\n"
        "#if defined(__SWITCH__)\n"
        "\t\t// SWITCH-TCP-NUMERIC-RESOLVE: bypass Horizon sfdnsres IPC for numeric IPs\n"
        "\t\tif (!mHostname.empty() && !mService.empty()) {\n"
        "\t\t\tbool portOk = true;\n"
        "\t\t\tunsigned long portVal = 0;\n"
        "\t\t\tfor (unsigned char ch : mService) {\n"
        "\t\t\t\tif (ch < '0' || ch > '9') {\n"
        "\t\t\t\t\tportOk = false;\n"
        "\t\t\t\t\tbreak;\n"
        "\t\t\t\t}\n"
        "\t\t\t\tportVal = portVal * 10UL + static_cast<unsigned long>(ch - '0');\n"
        "\t\t\t\tif (portVal > 65535UL) {\n"
        "\t\t\t\t\tportOk = false;\n"
        "\t\t\t\t\tbreak;\n"
        "\t\t\t\t}\n"
        "\t\t\t}\n"
        "\t\t\tif (portOk) {\n"
        "\t\t\t\tstruct sockaddr_in sin4 {};\n"
        "\t\t\t\tif (inet_pton(AF_INET, mHostname.c_str(), &sin4.sin_addr) == 1) {\n"
        "\t\t\t\t\tsin4.sin_family = AF_INET;\n"
        "\t\t\t\t\tsin4.sin_port = htons(static_cast<uint16_t>(portVal));\n"
        "\t\t\t\t\tstruct sockaddr_storage addr {};\n"
        "\t\t\t\t\tstd::memcpy(&addr, &sin4, sizeof(sin4));\n"
        "\t\t\t\t\tmResolved.emplace_back(addr, socklen_t(sizeof(sin4)));\n"
        "\t\t\t\t} else {\n"
        "\t\t\t\t\tstruct sockaddr_in6 sin6 {};\n"
        "\t\t\t\t\tif (inet_pton(AF_INET6, mHostname.c_str(), &sin6.sin6_addr) == 1) {\n"
        "\t\t\t\t\t\tsin6.sin6_family = AF_INET6;\n"
        "\t\t\t\t\t\tsin6.sin6_port = htons(static_cast<uint16_t>(portVal));\n"
        "\t\t\t\t\t\tstruct sockaddr_storage addr {};\n"
        "\t\t\t\t\t\tstd::memcpy(&addr, &sin6, sizeof(sin6));\n"
        "\t\t\t\t\t\tmResolved.emplace_back(addr, socklen_t(sizeof(sin6)));\n"
        "\t\t\t\t\t}\n"
        "\t\t\t\t}\n"
        "\t\t\t}\n"
        "\t\t}\n\n"
        "\t\tif (mResolved.empty()) {\n"
        "\t\t\tstruct addrinfo hints = {};\n"
        "\t\t\thints.ai_family = AF_INET;\n"
        "\t\t\thints.ai_socktype = SOCK_STREAM;\n"
        "\t\t\thints.ai_protocol = IPPROTO_TCP;\n"
        "\t\t\t// SWITCH-TCP-NO-ADDRCONFIG\n"
        "\t\t\thints.ai_flags = 0;\n\n"
        "\t\t\tstruct addrinfo *result = nullptr;\n"
        "\t\t\tif (getaddrinfo(mHostname.c_str(), mService.c_str(), &hints, &result))\n"
        "\t\t\t\tthrow std::runtime_error(\"Resolution failed for \\\"\" + mHostname + \":\" + mService +\n"
        "\t\t\t\t                         \"\\\"\");\n\n"
        "\t\t\ttry {\n"
        "\t\t\t\tstruct addrinfo *ai = result;\n"
        "\t\t\t\twhile (ai) {\n"
        "\t\t\t\t\tstruct sockaddr_storage addr;\n"
        "\t\t\t\t\tstd::memcpy(&addr, ai->ai_addr, ai->ai_addrlen);\n"
        "\t\t\t\t\tmResolved.emplace_back(addr, socklen_t(ai->ai_addrlen));\n"
        "\t\t\t\t\tai = ai->ai_next;\n"
        "\t\t\t\t}\n"
        "\t\t\t} catch (...) {\n"
        "\t\t\t\tfreeaddrinfo(result);\n"
        "\t\t\t\tthrow;\n"
        "\t\t\t}\n\n"
        "\t\t\tfreeaddrinfo(result);\n"
        "\t\t}\n"
        "#else\n"
        "\t\tstruct addrinfo hints = {};\n"
        "\t\thints.ai_family = AF_UNSPEC;\n"
        "\t\thints.ai_socktype = SOCK_STREAM;\n"
        "\t\thints.ai_protocol = IPPROTO_TCP;\n"
        "\t\thints.ai_flags = AI_ADDRCONFIG;\n\n"
        "\t\tstruct addrinfo *result = nullptr;\n"
        "\t\tif (getaddrinfo(mHostname.c_str(), mService.c_str(), &hints, &result))\n"
        "\t\t\tthrow std::runtime_error(\"Resolution failed for \\\"\" + mHostname + \":\" + mService +\n"
        "\t\t\t                         \"\\\"\");\n\n"
        "\t\ttry {\n"
        "\t\t\tstruct addrinfo *ai = result;\n"
        "\t\t\twhile (ai) {\n"
        "\t\t\t\tstruct sockaddr_storage addr;\n"
        "\t\t\t\tstd::memcpy(&addr, ai->ai_addr, ai->ai_addrlen);\n"
        "\t\t\t\tmResolved.emplace_back(addr, socklen_t(ai->ai_addrlen));\n"
        "\t\t\t\tai = ai->ai_next;\n"
        "\t\t\t}\n\n"
        "\t\t} catch (...) {\n"
        "\t\t\tfreeaddrinfo(result);\n"
        "\t\t\tthrow;\n"
        "\t\t}\n\n"
        "\t\tfreeaddrinfo(result);\n"
        "#endif",
        "SWITCH-TCP-NUMERIC-RESOLVE",
        "libdatachannel tcptransport.cpp numeric IP fast-path",
    )


    patch_sctp_trace(rtc_dir)


def patch_sctp_trace(rtc_dir: Path) -> None:
    """Add step markers around every usrsctp call in SctpTransport.

    Horizon OS gives no usable crash dump, so the only way to tell which
    usrsctp call kills the process is to log a marker after each step. The
    markers are plain PLOG_DEBUG lines, i.e. they land in levelup.log through
    rtc::InitLogger (which the app already installs at Debug level).
    """
    sctp_cpp = rtc_dir / "src/impl/sctptransport.cpp"
    steps = [
        # 1: diag right at ctor entry
        (
            '\tPLOG_DEBUG << "Initializing SCTP transport";\n',
            '\tPLOG_DEBUG << "Initializing SCTP transport";\n'
            "\t// SCTP-TRACE-1\n"
            '\tPLOG_DEBUG << "SCTP trace: af_conn=" << int(AF_CONN)\n'
            '\t           << " sconn_size=" << int(sizeof(struct sockaddr_conn));\n',
            "SCTP-TRACE-1",
            "libdatachannel sctptransport.cpp trace #1 (ctor diag)",
        ),
        (
            "\tmSock = usrsctp_socket(AF_CONN, SOCK_STREAM, IPPROTO_SCTP, nullptr, nullptr, 0, nullptr);\n"
            "\tif (!mSock)\n"
            '\t\tthrow std::runtime_error("Could not create SCTP socket, errno=" + std::to_string(errno));\n',
            "\tmSock = usrsctp_socket(AF_CONN, SOCK_STREAM, IPPROTO_SCTP, nullptr, nullptr, 0, nullptr);\n"
            "\tif (!mSock)\n"
            '\t\tthrow std::runtime_error("Could not create SCTP socket, errno=" + std::to_string(errno));\n'
            "\t// SCTP-TRACE-2\n"
            '\tPLOG_DEBUG << "SCTP trace: socket created";\n',
            "SCTP-TRACE-2",
            "libdatachannel sctptransport.cpp trace #2 (socket)",
        ),
        (
            "\tusrsctp_set_upcall(mSock, &SctpTransport::UpcallCallback, this);\n",
            "\t// SCTP-TRACE-3\n"
            '\tPLOG_DEBUG << "SCTP trace: set_upcall begin";\n'
            "\tusrsctp_set_upcall(mSock, &SctpTransport::UpcallCallback, this);\n"
            '\tPLOG_DEBUG << "SCTP trace: set_upcall ok";\n',
            "SCTP-TRACE-3",
            "libdatachannel sctptransport.cpp trace #3 (upcall)",
        ),
        (
            "\tif (usrsctp_set_non_blocking(mSock, 1))\n"
            '\t\tthrow std::runtime_error("Unable to set non-blocking mode, errno=" + std::to_string(errno));\n',
            "\tif (usrsctp_set_non_blocking(mSock, 1))\n"
            '\t\tthrow std::runtime_error("Unable to set non-blocking mode, errno=" + std::to_string(errno));\n'
            "\t// SCTP-TRACE-4\n"
            '\tPLOG_DEBUG << "SCTP trace: non-blocking ok";\n',
            "SCTP-TRACE-4",
            "libdatachannel sctptransport.cpp trace #4 (non-blocking)",
        ),
        (
            "\tstruct sctp_assoc_value av = {};\n",
            "\t// SCTP-TRACE-5\n"
            '\tPLOG_DEBUG << "SCTP trace: SO_LINGER ok";\n'
            "\tstruct sctp_assoc_value av = {};\n",
            "SCTP-TRACE-5",
            "libdatachannel sctptransport.cpp trace #5 (linger)",
        ),
        (
            "\tint nodelay = 1;\n",
            "\t// SCTP-TRACE-6\n"
            '\tPLOG_DEBUG << "SCTP trace: events ok";\n'
            "\tint nodelay = 1;\n",
            "SCTP-TRACE-6",
            "libdatachannel sctptransport.cpp trace #6 (events)",
        ),
        (
            "\tstruct sctp_paddrparams spp = {};\n",
            "\t// SCTP-TRACE-7\n"
            '\tPLOG_DEBUG << "SCTP trace: nodelay ok";\n'
            "\tstruct sctp_paddrparams spp = {};\n",
            "SCTP-TRACE-7",
            "libdatachannel sctptransport.cpp trace #7 (nodelay)",
        ),
        (
            "\t// RFC 8831 6.2. SCTP Association Management\n",
            "\t// SCTP-TRACE-8\n"
            '\tPLOG_DEBUG << "SCTP trace: paddr params ok";\n'
            "\t// RFC 8831 6.2. SCTP Association Management\n",
            "SCTP-TRACE-8",
            "libdatachannel sctptransport.cpp trace #8 (paddr params)",
        ),
        (
            "\t// Prevent fragmented interleave of messages (i.e. level 0), see RFC 6458 section 8.1.20.\n",
            "\t// SCTP-TRACE-9\n"
            '\tPLOG_DEBUG << "SCTP trace: initmsg ok";\n'
            "\t// Prevent fragmented interleave of messages (i.e. level 0), see RFC 6458 section 8.1.20.\n",
            "SCTP-TRACE-9",
            "libdatachannel sctptransport.cpp trace #9 (initmsg)",
        ),
        (
            "\tint rcvBuf = 0;\n",
            "\t// SCTP-TRACE-10\n"
            '\tPLOG_DEBUG << "SCTP trace: fragment interleave ok";\n'
            "\tint rcvBuf = 0;\n",
            "SCTP-TRACE-10",
            "libdatachannel sctptransport.cpp trace #10 (frag interleave)",
        ),
        (
            "\tusrsctp_register_address(this);\n"
            "\tInstances->insert(this);\n",
            "\t// SCTP-TRACE-11\n"
            '\tPLOG_DEBUG << "SCTP trace: buffers ok, registering address";\n'
            "\tusrsctp_register_address(this);\n"
            "\tInstances->insert(this);\n"
            '\tPLOG_DEBUG << "SCTP trace: ctor done";\n',
            "SCTP-TRACE-11",
            "libdatachannel sctptransport.cpp trace #11 (ctor done)",
        ),
        (
            "void SctpTransport::start() {\n"
            "\tregisterIncoming();\n"
            "\tconnect();\n"
            "}\n",
            "void SctpTransport::start() {\n"
            "\t// SCTP-TRACE-12\n"
            '\tPLOG_DEBUG << "SCTP trace: start begin";\n'
            "\tregisterIncoming();\n"
            '\tPLOG_DEBUG << "SCTP trace: registerIncoming ok";\n'
            "\tconnect();\n"
            "}\n",
            "SCTP-TRACE-12",
            "libdatachannel sctptransport.cpp trace #12 (start)",
        ),
        (
            "\tauto local = getSockAddrConn(mPorts.local);\n"
            "\tif (usrsctp_bind(mSock, reinterpret_cast<struct sockaddr *>(&local), sizeof(local)))\n"
            '\t\tthrow std::runtime_error("Could not bind usrsctp socket, errno=" + std::to_string(errno));\n',
            "\tauto local = getSockAddrConn(mPorts.local);\n"
            "\t// SCTP-TRACE-13\n"
            '\tPLOG_DEBUG << "SCTP trace: bind local_len=" << int(sizeof(local));\n'
            "\tif (usrsctp_bind(mSock, reinterpret_cast<struct sockaddr *>(&local), sizeof(local)))\n"
            '\t\tthrow std::runtime_error("Could not bind usrsctp socket, errno=" + std::to_string(errno));\n'
            '\tPLOG_DEBUG << "SCTP trace: bind ok";\n',
            "SCTP-TRACE-13",
            "libdatachannel sctptransport.cpp trace #13 (bind)",
        ),
        (
            "\tint ret = usrsctp_connect(mSock, reinterpret_cast<struct sockaddr *>(&remote), sizeof(remote));\n"
            "\tif (ret && errno != EINPROGRESS)\n"
            '\t\tthrow std::runtime_error("Connection attempt failed, errno=" + std::to_string(errno));\n',
            "\tint ret = usrsctp_connect(mSock, reinterpret_cast<struct sockaddr *>(&remote), sizeof(remote));\n"
            "\t// SCTP-TRACE-14\n"
            '\tPLOG_DEBUG << "SCTP trace: connect ret=" << ret << " errno=" << errno\n'
            '\t           << " inprogress=" << int(EINPROGRESS);\n'
            "\tif (ret && errno != EINPROGRESS)\n"
            '\t\tthrow std::runtime_error("Connection attempt failed, errno=" + std::to_string(errno));\n',
            "SCTP-TRACE-14",
            "libdatachannel sctptransport.cpp trace #14 (connect)",
        ),
    ]
    for anchor, new_text, marker, label in steps:
        replace_once(sctp_cpp, anchor, new_text, marker, label)


def patch_libjuice(juice_dir: Path) -> None:
    sock_h = juice_dir / "src/socket.h"
    replace_once(
        sock_h,
        "#ifdef __ANDROID__\n#define NO_IFADDRS",
        "#if defined(__ANDROID__) || defined(__SWITCH__)\n#define NO_IFADDRS",
        "defined(__SWITCH__)",
        "libjuice socket.h (NO_IFADDRS)",
    )

    conn_poll = juice_dir / "src/conn_poll.c"
    text = read_text(conn_poll)
    if "defined(__SWITCH__)" not in text:
        text = text.replace("#ifdef _WIN32", "#if defined(_WIN32) || defined(__SWITCH__)")
        text = text.replace("#ifndef _WIN32", "#if !defined(_WIN32) && !defined(__SWITCH__)")
        text = text.replace('interrupt_config.bind_address = "localhost";', 'interrupt_config.bind_address = "127.0.0.1";')
        old_enotsock = (
            "#if defined(_WIN32) || defined(__SWITCH__)\n"
            "\t\t\tif (sockerrno == WSAENOTSOCK)\n"
            "\t\t\t\tcontinue; // prepare again as the fd has been removed\n"
            "#endif"
        )
        new_enotsock = (
            "#ifdef _WIN32\n"
            "\t\t\tif (sockerrno == WSAENOTSOCK)\n"
            "\t\t\t\tcontinue; // prepare again as the fd has been removed\n"
            "#elif defined(ENOTSOCK)\n"
            "\t\t\tif (sockerrno == ENOTSOCK)\n"
            "\t\t\t\tcontinue; // prepare again as the fd has been removed\n"
            "#endif"
        )
        if old_enotsock not in text:
            raise RuntimeError("[FAIL] libjuice conn_poll.c WSAENOTSOCK block not found")
        text = text.replace(old_enotsock, new_enotsock, 1)
        write_text(conn_poll, text)
        print("[ok]   libjuice conn_poll.c")
    else:
        print("[skip] libjuice conn_poll.c: already patched")

    replace_once(
        conn_poll,
        "#include <assert.h>\n#include <string.h>",
        "#include <assert.h>\n#include <string.h>\n#if defined(__SWITCH__)\n// SWITCH-JUICE-CONN-POLL-INCLUDES\n#include <time.h>\n#endif",
        "SWITCH-JUICE-CONN-POLL-INCLUDES",
        "libjuice conn_poll.c Switch time.h include",
    )
    replace_once(
        conn_poll,
        "#if defined(_WIN32) || defined(__SWITCH__)\n"
        "\tclosesocket(registry_impl->interrupt_sock);\n"
        "#else\n"
        "\tclose(registry_impl->interrupt_pipe_out);\n"
        "\tclose(registry_impl->interrupt_pipe_in);\n"
        "#endif\n"
        "\tfree(registry->impl);\n"
        "\tregistry->impl = NULL;\n"
        "}",
        "#if defined(_WIN32) || defined(__SWITCH__)\n"
        "\tclosesocket(registry_impl->interrupt_sock);\n"
        "#else\n"
        "\tclose(registry_impl->interrupt_pipe_out);\n"
        "\tclose(registry_impl->interrupt_pipe_in);\n"
        "#endif\n"
        "\tfree(registry->impl);\n"
        "\tregistry->impl = NULL;\n"
        "}\n\n"
        "#if defined(__SWITCH__)\n"
        "// SWITCH-JUICE-CONN-POLL-RECOVERY\n"
        "static void conn_poll_recreate_interrupt_sock(registry_impl_t *registry_impl) {\n"
        "\tif (!registry_impl)\n"
        "\t\treturn;\n"
        "\tif (registry_impl->interrupt_sock != INVALID_SOCKET) {\n"
        "\t\tclosesocket(registry_impl->interrupt_sock);\n"
        "\t\tregistry_impl->interrupt_sock = INVALID_SOCKET;\n"
        "\t}\n"
        "\tudp_socket_config_t interrupt_config;\n"
        "\tmemset(&interrupt_config, 0, sizeof(interrupt_config));\n"
        "\tinterrupt_config.bind_address = \"127.0.0.1\";\n"
        "\tregistry_impl->interrupt_sock = udp_create_socket(&interrupt_config);\n"
        "\tif (registry_impl->interrupt_sock == INVALID_SOCKET) {\n"
        "\t\tJLOG_WARN(\"Failed to recreate interrupt socket, errno=%d\", sockerrno);\n"
        "\t}\n"
        "}\n"
        "#endif",
        "SWITCH-JUICE-CONN-POLL-RECOVERY",
        "libjuice conn_poll.c interrupt socket recreate helper",
    )
    replace_once(
        conn_poll,
        "\tregistry_impl_t *registry_impl = registry->impl;\n"
        "\tstruct pollfd *interrupt_pfd = pfds->pfds;\n"
        "\tassert(interrupt_pfd);\n"
        "#if defined(_WIN32) || defined(__SWITCH__)\n"
        "\tinterrupt_pfd->fd = registry_impl->interrupt_sock;",
        "\tregistry_impl_t *registry_impl = registry->impl;\n"
        "\tstruct pollfd *interrupt_pfd = pfds->pfds;\n"
        "\tassert(interrupt_pfd);\n"
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-JUICE-CONN-POLL-PREPARE\n"
        "\tif (registry_impl->interrupt_sock == INVALID_SOCKET) {\n"
        "\t\tconn_poll_recreate_interrupt_sock(registry_impl);\n"
        "\t}\n"
        "#endif\n"
        "#if defined(_WIN32) || defined(__SWITCH__)\n"
        "\tinterrupt_pfd->fd = registry_impl->interrupt_sock;",
        "SWITCH-JUICE-CONN-POLL-PREPARE",
        "libjuice conn_poll.c prepare interrupt socket ensure",
    )
    replace_once(
        conn_poll,
        "int conn_poll_process(conn_registry_t *registry, pfds_record_t *pfds) {\n"
        "\tstruct pollfd *interrupt_pfd = pfds->pfds;\n"
        "\tif (interrupt_pfd->revents & POLLIN) {",
        "int conn_poll_process(conn_registry_t *registry, pfds_record_t *pfds) {\n"
        "\tstruct pollfd *interrupt_pfd = pfds->pfds;\n"
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-JUICE-CONN-POLL-PROCESS\n"
        "\tif (interrupt_pfd->revents & (POLLERR | POLLNVAL | POLLHUP)) {\n"
        "\t\tJLOG_WARN(\"Interrupt socket error revents=0x%x, recreating\", interrupt_pfd->revents);\n"
        "\t\tregistry_impl_t *registry_impl = registry->impl;\n"
        "\t\tmutex_lock(&registry->mutex);\n"
        "\t\tconn_poll_recreate_interrupt_sock(registry_impl);\n"
        "\t\tmutex_unlock(&registry->mutex);\n"
        "\t} else\n"
        "#endif\n"
        "\tif (interrupt_pfd->revents & POLLIN) {",
        "SWITCH-JUICE-CONN-POLL-PROCESS",
        "libjuice conn_poll.c process interrupt error recovery",
    )
    replace_once(
        conn_poll,
        "\twhile ((count = conn_poll_prepare(registry, &pfds, &next_timestamp)) > 0) {\n"
        "\t\ttimediff_t timediff = next_timestamp - current_timestamp();\n"
        "\t\tif (timediff < 0)\n"
        "\t\t\ttimediff = 0;\n\n"
        "\t\tJLOG_VERBOSE(\"Entering poll on %d sockets for %d ms\", count, (int)timediff);\n"
        "\t\tint ret = poll(pfds.pfds, pfds.size, (int)timediff);\n"
        "\t\tJLOG_VERBOSE(\"Leaving poll\");\n"
        "\t\tif (ret < 0) {\n"
        "#ifdef _WIN32\n"
        "\t\t\tif (sockerrno == WSAENOTSOCK)\n"
        "\t\t\t\tcontinue; // prepare again as the fd has been removed\n"
        "#elif defined(ENOTSOCK)\n"
        "\t\t\tif (sockerrno == ENOTSOCK)\n"
        "\t\t\t\tcontinue; // prepare again as the fd has been removed\n"
        "#endif\n"
        "\t\t\tif (sockerrno == SEINTR || sockerrno == SEAGAIN) {\n"
        "\t\t\t\tJLOG_VERBOSE(\"poll interrupted\");\n"
        "\t\t\t\tcontinue;\n"
        "\t\t\t} else {\n"
        "\t\t\t\tJLOG_FATAL(\"poll failed, errno=%d\", sockerrno);\n"
        "\t\t\t\tbreak;\n"
        "\t\t\t}\n"
        "\t\t}",
        "\twhile ((count = conn_poll_prepare(registry, &pfds, &next_timestamp)) > 0) {\n"
        "\t\ttimediff_t timediff = next_timestamp - current_timestamp();\n"
        "\t\tif (timediff < 0)\n"
        "\t\t\ttimediff = 0;\n"
        "#if defined(__SWITCH__)\n"
        "\t\t// SWITCH-JUICE-CONN-POLL-RUN: cap poll wait and self-heal on post-sleep errors\n"
        "\t\tif (timediff > 1000)\n"
        "\t\t\ttimediff = 1000;\n"
        "#endif\n\n"
        "\t\tJLOG_VERBOSE(\"Entering poll on %d sockets for %d ms\", count, (int)timediff);\n"
        "\t\tint ret = poll(pfds.pfds, pfds.size, (int)timediff);\n"
        "\t\tJLOG_VERBOSE(\"Leaving poll\");\n"
        "\t\tif (ret < 0) {\n"
        "#ifdef _WIN32\n"
        "\t\t\tif (sockerrno == WSAENOTSOCK)\n"
        "\t\t\t\tcontinue; // prepare again as the fd has been removed\n"
        "#elif defined(ENOTSOCK)\n"
        "\t\t\tif (sockerrno == ENOTSOCK)\n"
        "\t\t\t\tcontinue; // prepare again as the fd has been removed\n"
        "#endif\n"
        "\t\t\tif (sockerrno == SEINTR || sockerrno == SEAGAIN) {\n"
        "\t\t\t\tJLOG_VERBOSE(\"poll interrupted\");\n"
        "\t\t\t\tcontinue;\n"
        "\t\t\t} else {\n"
        "#if defined(__SWITCH__)\n"
        "\t\t\t\tJLOG_WARN(\"conn_poll poll failed on Switch, errno=%d; recovering\", sockerrno);\n"
        "\t\t\t\tmutex_lock(&registry->mutex);\n"
        "\t\t\t\tconn_poll_recreate_interrupt_sock(registry->impl);\n"
        "\t\t\t\tfor (int j = 0; j < registry->agents_size; ++j) {\n"
        "\t\t\t\t\tjuice_agent_t *agent = registry->agents[j];\n"
        "\t\t\t\t\tif (!agent)\n"
        "\t\t\t\t\t\tcontinue;\n"
        "\t\t\t\t\tconn_impl_t *conn_impl = agent->conn_impl;\n"
        "\t\t\t\t\tif (!conn_impl || (conn_impl->state != CONN_STATE_NEW && conn_impl->state != CONN_STATE_READY))\n"
        "\t\t\t\t\t\tcontinue;\n"
        "\t\t\t\t\tstruct pollfd probe;\n"
        "\t\t\t\t\tmemset(&probe, 0, sizeof(probe));\n"
        "\t\t\t\t\tprobe.fd = conn_impl->udp_sock;\n"
        "\t\t\t\t\tprobe.events = POLLERR;\n"
        "\t\t\t\t\tif (poll(&probe, 1, 0) < 0 || (probe.revents & POLLNVAL)) {\n"
        "\t\t\t\t\t\tagent_conn_fail(agent);\n"
        "\t\t\t\t\t\tconn_impl->state = CONN_STATE_FINISHED;\n"
        "\t\t\t\t\t} else if (conn_impl->tcp_sock != INVALID_SOCKET) {\n"
        "\t\t\t\t\t\tmemset(&probe, 0, sizeof(probe));\n"
        "\t\t\t\t\t\tprobe.fd = conn_impl->tcp_sock;\n"
        "\t\t\t\t\t\tprobe.events = POLLERR;\n"
        "\t\t\t\t\t\tif (poll(&probe, 1, 0) < 0 || (probe.revents & POLLNVAL)) {\n"
        "\t\t\t\t\t\t\tconn_poll_change_tcp_fail(agent);\n"
        "\t\t\t\t\t\t}\n"
        "\t\t\t\t\t}\n"
        "\t\t\t\t}\n"
        "\t\t\t\tmutex_unlock(&registry->mutex);\n"
        "\t\t\t\t{\n"
        "\t\t\t\t\tstruct timespec ts = {0, 50 * 1000 * 1000};\n"
        "\t\t\t\t\tnanosleep(&ts, NULL);\n"
        "\t\t\t\t}\n"
        "\t\t\t\tcontinue;\n"
        "#else\n"
        "\t\t\t\tJLOG_FATAL(\"poll failed, errno=%d\", sockerrno);\n"
        "\t\t\t\tbreak;\n"
        "#endif\n"
        "\t\t\t}\n"
        "\t\t}",
        "SWITCH-JUICE-CONN-POLL-RUN",
        "libjuice conn_poll.c Switch finite timeout and sleep recovery",
    )
    replace_once(
        conn_poll,
        "\tmutex_lock(&registry->mutex);\n"
        "\tconn_impl->next_timestamp = current_timestamp();\n"
        "\tmutex_unlock(&registry->mutex);\n\n"
        "\tJLOG_VERBOSE(\"Interrupting connections thread\");\n\n"
        "\tchar dummy = 0;\n"
        "#if defined(_WIN32) || defined(__SWITCH__)\n"
        "\tif (udp_sendto_self(registry_impl->interrupt_sock, &dummy, 0) < 0) {\n"
        "\t\tif (sockerrno != SEAGAIN && sockerrno != SEWOULDBLOCK) {\n"
        "\t\t\tJLOG_WARN(\"Failed to interrupt poll by triggering socket, errno=%d\", sockerrno);\n"
        "\t\t}\n"
        "\t\treturn -1;\n"
        "\t}",
        "\tmutex_lock(&registry->mutex);\n"
        "\tconn_impl->next_timestamp = current_timestamp();\n"
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-JUICE-CONN-POLL-INTERRUPT\n"
        "\tsocket_t interrupt_sock = registry_impl->interrupt_sock;\n"
        "#endif\n"
        "\tmutex_unlock(&registry->mutex);\n\n"
        "\tJLOG_VERBOSE(\"Interrupting connections thread\");\n\n"
        "\tchar dummy = 0;\n"
        "#if defined(__SWITCH__)\n"
        "\tif (interrupt_sock == INVALID_SOCKET || udp_sendto_self(interrupt_sock, &dummy, 0) < 0) {\n"
        "\t\tconst int err = sockerrno;\n"
        "\t\tif (interrupt_sock != INVALID_SOCKET && (err == SEAGAIN || err == SEWOULDBLOCK)) {\n"
        "\t\t\treturn -1;\n"
        "\t\t}\n"
        "\t\tJLOG_WARN(\"Failed to interrupt poll by triggering socket, errno=%d; recreating\", err);\n"
        "\t\tmutex_lock(&registry->mutex);\n"
        "\t\tconn_poll_recreate_interrupt_sock(registry_impl);\n"
        "\t\tinterrupt_sock = registry_impl->interrupt_sock;\n"
        "\t\tmutex_unlock(&registry->mutex);\n"
        "\t\tif (interrupt_sock == INVALID_SOCKET || udp_sendto_self(interrupt_sock, &dummy, 0) < 0) {\n"
        "\t\t\treturn -1;\n"
        "\t\t}\n"
        "\t}\n"
        "#elif defined(_WIN32)\n"
        "\tif (udp_sendto_self(registry_impl->interrupt_sock, &dummy, 0) < 0) {\n"
        "\t\tif (sockerrno != SEAGAIN && sockerrno != SEWOULDBLOCK) {\n"
        "\t\t\tJLOG_WARN(\"Failed to interrupt poll by triggering socket, errno=%d\", sockerrno);\n"
        "\t\t}\n"
        "\t\treturn -1;\n"
        "\t}",
        "SWITCH-JUICE-CONN-POLL-INTERRUPT",
        "libjuice conn_poll.c thread-safe interrupt recreate",
    )

    udp_c = juice_dir / "src/udp.c"
    helper_anchor = (
        "\taddr_set_port((struct sockaddr *)result, port);\n"
        "\tclosesocket(sock);\n"
        "\treturn 0;\n\n"
        "error:\n"
        "\tclosesocket(sock);\n"
        "\treturn -1;\n"
        "}\n"
        "#endif\n"
    )
    helper_code = (
        "\n#if defined(__SWITCH__)\n"
        "// SWITCH-DEFAULT-ROUTE-IPV4: Horizon (libnx) lacks getifaddrs() and its bsd service\n"
        "// does not reliably implement SIOCGIFCONF; probe the kernel default-route IPv4.\n"
        "static int get_local_default_inet4(uint16_t port, struct sockaddr_in *result) {\n"
        "\tconst char *dummy_host = \"223.5.5.5\";\n"
        "\tconst uint16_t dummy_port = 53;\n\n"
        "\tstruct sockaddr_in sin;\n"
        "\tmemset(&sin, 0, sizeof(sin));\n"
        "\tsin.sin_family = AF_INET;\n"
        "\tsin.sin_port = htons(dummy_port);\n"
        "\tif (inet_pton(AF_INET, dummy_host, &sin.sin_addr) != 1) {\n"
        "\t\tJLOG_ERROR(\"SWITCH-ADDR-DIAG inet_pton failed\");\n"
        "\t\treturn -1;\n"
        "\t}\n\n"
        "\tsocket_t sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);\n"
        "\tif (sock == INVALID_SOCKET) {\n"
        "\t\tJLOG_ERROR(\"SWITCH-ADDR-DIAG socket() failed, errno=%d\", sockerrno);\n"
        "\t\treturn -1;\n"
        "\t}\n\n"
        "\tif (connect(sock, (const struct sockaddr *)&sin, sizeof(sin))) {\n"
        "\t\tJLOG_ERROR(\"SWITCH-ADDR-DIAG connect() failed, errno=%d\", sockerrno);\n"
        "\t\tgoto error;\n"
        "\t}\n\n"
        "\tsocklen_t result_len = sizeof(*result);\n"
        "\tmemset(result, 0, sizeof(*result));\n"
        "\tif (getsockname(sock, (struct sockaddr *)result, &result_len)) {\n"
        "\t\tJLOG_ERROR(\"SWITCH-ADDR-DIAG getsockname() failed, errno=%d\", sockerrno);\n"
        "\t\tgoto error;\n"
        "\t}\n\n"
        "\tresult->sin_family = AF_INET;\n"
        "\tif (result->sin_addr.s_addr == 0) {\n"
        "\t\tJLOG_ERROR(\"SWITCH-ADDR-DIAG route address is 0.0.0.0\");\n"
        "\t\tgoto error;\n"
        "\t}\n\n"
        "\taddr_set_port((struct sockaddr *)result, port);\n"
        "\tclosesocket(sock);\n"
        "\treturn 0;\n\n"
        "error:\n"
        "\tclosesocket(sock);\n"
        "\treturn -1;\n"
        "}\n"
        "#endif\n"
    )
    replace_once(udp_c, helper_anchor, helper_anchor + helper_code, "SWITCH-DEFAULT-ROUTE-IPV4", "libjuice udp.c helper")

    inject_anchor = (
        "\taddr_record_t *current = records;\n"
        "\taddr_record_t *end = records + count;\n"
        "\tint ret = 0;\n"
    )
    inject_code = (
        "\n#if defined(__SWITCH__)\n"
        "\t// SWITCH-DEFAULT-ROUTE-INJECT: gather default-route IPv4 host candidate\n"
        "\t{\n"
        "\t\tstruct sockaddr_in sin4;\n"
        "\t\tif (get_local_default_inet4(port, &sin4) == 0 &&\n"
        "\t\t    !addr_is_local((const struct sockaddr *)&sin4) &&\n"
        "\t\t    !has_duplicate_addr((struct sockaddr *)&sin4, records, current - records)) {\n"
        "\t\t\t++ret;\n"
        "\t\t\tif (current != end) {\n"
        "\t\t\t\tmemcpy(&current->addr, &sin4, sizeof(sin4));\n"
        "\t\t\t\tcurrent->len = sizeof(sin4);\n"
        "\t\t\t\tcurrent->socktype = SOCK_DGRAM;\n"
        "\t\t\t\t++current;\n"
        "\t\t\t}\n"
        "\t\t\t{\n"
        "\t\t\t\tchar dbgbuf[64];\n"
        "\t\t\t\tif (addr_to_string((const struct sockaddr *)&sin4, dbgbuf, sizeof(dbgbuf)) > 0)\n"
        "\t\t\t\t\tJLOG_INFO(\"SWITCH-ADDR-DIAG host candidate: %s\", dbgbuf);\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t}\n"
        "#endif\n"
    )
    replace_once(udp_c, inject_anchor, inject_anchor + inject_code, "SWITCH-DEFAULT-ROUTE-INJECT", "libjuice udp.c inject")

    replace_once(
        udp_c,
        "#ifndef NO_IFADDRS\n\tstruct ifaddrs *ifas;",
        "#if defined(__SWITCH__)\n\t// SWITCH-SKIP-SIOCGIFCONF: default-route address already gathered\n#elif !defined(NO_IFADDRS)\n\tstruct ifaddrs *ifas;",
        "SWITCH-SKIP-SIOCGIFCONF",
        "libjuice udp.c skip SIOCGIFCONF",
    )

    replace_once(
        udp_c,
        "socket_t udp_create_socket(const udp_socket_config_t *config) {\n\t// Obtain local Address",
        "socket_t udp_create_socket(const udp_socket_config_t *config) {\n"
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-UDP-BIND-IPV4: Horizon dual-stack IPv6 (IPV6_V6ONLY=0) and sfdnsres\n"
        "\t// loopback resolution are unreliable; bind directly on IPv4 without getaddrinfo().\n"
        "\t{\n"
        "\t\tstruct sockaddr_in sin4;\n"
        "\t\tmemset(&sin4, 0, sizeof(sin4));\n"
        "\t\tsin4.sin_family = AF_INET;\n"
        "\t\tbool matched = false;\n"
        "\t\tif (!config->bind_address || config->bind_address[0] == '\\0' ||\n"
        "\t\t    strcmp(config->bind_address, \"0.0.0.0\") == 0) {\n"
        "\t\t\tsin4.sin_addr.s_addr = htonl(INADDR_ANY);\n"
        "\t\t\tmatched = true;\n"
        "\t\t} else if (inet_pton(AF_INET, config->bind_address, &sin4.sin_addr) == 1) {\n"
        "\t\t\tmatched = true;\n"
        "\t\t}\n"
        "\t\tif (matched) {\n"
        "\t\t\tstruct addrinfo fake_ai;\n"
        "\t\t\tmemset(&fake_ai, 0, sizeof(fake_ai));\n"
        "\t\t\tfake_ai.ai_family = AF_INET;\n"
        "\t\t\tfake_ai.ai_socktype = SOCK_DGRAM;\n"
        "\t\t\tfake_ai.ai_protocol = IPPROTO_UDP;\n"
        "\t\t\tfake_ai.ai_addrlen = sizeof(sin4);\n"
        "\t\t\tfake_ai.ai_addr = (struct sockaddr *)&sin4;\n"
        "\t\t\tJLOG_DEBUG(\"Opening UDP socket for IPv4 family (Switch direct bind)\");\n"
        "\t\t\treturn create_socket_for_addrinfo(config, &fake_ai);\n"
        "\t\t}\n"
        "\t}\n"
        "#endif\n"
        "\t// Obtain local Address",
        "SWITCH-UDP-BIND-IPV4",
        "libjuice udp.c direct IPv4 bind",
    )

    addr_c = juice_dir / "src/addr.c"
    replace_once(
        addr_c,
        "\tchar host[ADDR_MAX_NUMERICHOST_LEN];\n"
        "\tchar service[ADDR_MAX_NUMERICSERV_LEN];\n"
        "\tif (getnameinfo(sa, salen, host, ADDR_MAX_NUMERICHOST_LEN, service, ADDR_MAX_NUMERICSERV_LEN,\n"
        "\t                NI_NUMERICHOST | NI_NUMERICSERV | NI_DGRAM)) {\n"
        "\t\tJLOG_ERROR(\"getnameinfo failed, errno=%d\", sockerrno);\n"
        "\t\tgoto error;\n"
        "\t}\n",
        "\tchar host[ADDR_MAX_NUMERICHOST_LEN];\n"
        "\tchar service[ADDR_MAX_NUMERICSERV_LEN];\n"
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-ADDR-STRING: newlib/libnx getnameinfo() ignores NI_NUMERICHOST and runs PTR lookup\n"
        "\tif (sa->sa_family == AF_INET) {\n"
        "\t\tconst struct sockaddr_in *sin4 = (const struct sockaddr_in *)sa;\n"
        "\t\tif (!inet_ntop(AF_INET, (const void *)&sin4->sin_addr, host, ADDR_MAX_NUMERICHOST_LEN))\n"
        "\t\t\tgoto error;\n"
        "\t\tsnprintf(service, ADDR_MAX_NUMERICSERV_LEN, \"%u\", (unsigned)ntohs(sin4->sin_port));\n"
        "\t} else if (sa->sa_family == AF_INET6) {\n"
        "\t\tconst struct sockaddr_in6 *sin6 = (const struct sockaddr_in6 *)sa;\n"
        "\t\tif (!inet_ntop(AF_INET6, (const void *)&sin6->sin6_addr, host, ADDR_MAX_NUMERICHOST_LEN))\n"
        "\t\t\tgoto error;\n"
        "\t\tsnprintf(service, ADDR_MAX_NUMERICSERV_LEN, \"%u\", (unsigned)ntohs(sin6->sin6_port));\n"
        "\t} else {\n"
        "\t\tgoto error;\n"
        "\t}\n"
        "#else\n"
        "\tif (getnameinfo(sa, salen, host, ADDR_MAX_NUMERICHOST_LEN, service, ADDR_MAX_NUMERICSERV_LEN,\n"
        "\t                NI_NUMERICHOST | NI_NUMERICSERV | NI_DGRAM)) {\n"
        "\t\tJLOG_ERROR(\"getnameinfo failed, errno=%d\", sockerrno);\n"
        "\t\tgoto error;\n"
        "\t}\n"
        "#endif\n",
        "SWITCH-ADDR-STRING",
        "libjuice addr.c numeric formatting",
    )

    replace_once(
        addr_c,
        "\taddr_record_t *end = records + count;\n\n"
        "\tstruct addrinfo hints;\n"
        "\tmemset(&hints, 0, sizeof(hints));\n"
        "\thints.ai_family = AF_UNSPEC;\n"
        "\thints.ai_socktype = socktype;\n"
        "\thints.ai_protocol = socktype == SOCK_STREAM ? IPPROTO_TCP : IPPROTO_UDP;\n"
        "#ifdef AI_ADDRCONFIG\n"
        "\thints.ai_flags = AI_ADDRCONFIG;\n"
        "#endif",
        "\taddr_record_t *end = records + count;\n\n"
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-ADDR-RESOLVE: fast-path numeric IPs without sfdnsres IPC and avoid AI_ADDRCONFIG\n"
        "\tif (hostname && hostname[0] != '\\0') {\n"
        "\t\tunsigned long port_val = 0;\n"
        "\t\tbool port_ok = true;\n"
        "\t\tif (service && service[0] != '\\0') {\n"
        "\t\t\tfor (const char *p = service; *p; ++p) {\n"
        "\t\t\t\tif (*p < '0' || *p > '9') {\n"
        "\t\t\t\t\tport_ok = false;\n"
        "\t\t\t\t\tbreak;\n"
        "\t\t\t\t}\n"
        "\t\t\t\tport_val = port_val * 10UL + (unsigned long)(*p - '0');\n"
        "\t\t\t\tif (port_val > 65535UL) {\n"
        "\t\t\t\t\tport_ok = false;\n"
        "\t\t\t\t\tbreak;\n"
        "\t\t\t\t}\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t\tif (port_ok) {\n"
        "\t\t\tstruct sockaddr_in sin4;\n"
        "\t\t\tmemset(&sin4, 0, sizeof(sin4));\n"
        "\t\t\tif (inet_pton(AF_INET, hostname, &sin4.sin_addr) == 1) {\n"
        "\t\t\t\tsin4.sin_family = AF_INET;\n"
        "\t\t\t\tsin4.sin_port = htons((uint16_t)port_val);\n"
        "\t\t\t\tif (records != end) {\n"
        "\t\t\t\t\tmemcpy(&records->addr, &sin4, sizeof(sin4));\n"
        "\t\t\t\t\trecords->len = (socklen_t)sizeof(sin4);\n"
        "\t\t\t\t\trecords->socktype = socktype;\n"
        "\t\t\t\t}\n"
        "\t\t\t\treturn 1;\n"
        "\t\t\t}\n"
        "\t\t\tstruct sockaddr_in6 sin6;\n"
        "\t\t\tmemset(&sin6, 0, sizeof(sin6));\n"
        "\t\t\tif (inet_pton(AF_INET6, hostname, &sin6.sin6_addr) == 1) {\n"
        "\t\t\t\tsin6.sin6_family = AF_INET6;\n"
        "\t\t\t\tsin6.sin6_port = htons((uint16_t)port_val);\n"
        "\t\t\t\tif (records != end) {\n"
        "\t\t\t\t\tmemcpy(&records->addr, &sin6, sizeof(sin6));\n"
        "\t\t\t\t\trecords->len = (socklen_t)sizeof(sin6);\n"
        "\t\t\t\t\trecords->socktype = socktype;\n"
        "\t\t\t\t}\n"
        "\t\t\t\treturn 1;\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t}\n"
        "#endif\n\n"
        "\tstruct addrinfo hints;\n"
        "\tmemset(&hints, 0, sizeof(hints));\n"
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-ADDR-RESOLVE-HINTS\n"
        "\thints.ai_family = AF_INET;\n"
        "\thints.ai_socktype = socktype;\n"
        "\thints.ai_protocol = socktype == SOCK_STREAM ? IPPROTO_TCP : IPPROTO_UDP;\n"
        "#else\n"
        "\thints.ai_family = AF_UNSPEC;\n"
        "\thints.ai_socktype = socktype;\n"
        "\thints.ai_protocol = socktype == SOCK_STREAM ? IPPROTO_TCP : IPPROTO_UDP;\n"
        "#ifdef AI_ADDRCONFIG\n"
        "\thints.ai_flags = AI_ADDRCONFIG;\n"
        "#endif\n"
        "#endif",
        "SWITCH-ADDR-RESOLVE",
        "libjuice addr.c addr_resolve fast-path and no AI_ADDRCONFIG",
    )

    replace_once(
        addr_c,
        "bool addr_is_numeric_hostname(const char *hostname) {\n"
        "\tstruct addrinfo hints;\n"
        "\tmemset(&hints, 0, sizeof(hints));\n"
        "\thints.ai_family = AF_UNSPEC;\n"
        "\thints.ai_socktype = SOCK_DGRAM;\n"
        "\thints.ai_protocol = IPPROTO_UDP;\n"
        "\thints.ai_flags = AI_NUMERICHOST | AI_NUMERICSERV;\n"
        "\tstruct addrinfo *ai_list = NULL;\n"
        "\tif (getaddrinfo(hostname, \"9\", &hints, &ai_list))\n"
        "\t\treturn false;\n\n"
        "\tfreeaddrinfo(ai_list);\n"
        "\treturn true;\n"
        "}",
        "bool addr_is_numeric_hostname(const char *hostname) {\n"
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-ADDR-IS-NUMERIC: bypass broken sfdnsres AI_NUMERICHOST check\n"
        "\tif (!hostname)\n"
        "\t\treturn false;\n"
        "\tstruct in_addr in4;\n"
        "\tif (inet_pton(AF_INET, hostname, &in4) == 1)\n"
        "\t\treturn true;\n"
        "\tstruct in6_addr in6;\n"
        "\tif (inet_pton(AF_INET6, hostname, &in6) == 1)\n"
        "\t\treturn true;\n"
        "\treturn false;\n"
        "#else\n"
        "\tstruct addrinfo hints;\n"
        "\tmemset(&hints, 0, sizeof(hints));\n"
        "\thints.ai_family = AF_UNSPEC;\n"
        "\thints.ai_socktype = SOCK_DGRAM;\n"
        "\thints.ai_protocol = IPPROTO_UDP;\n"
        "\thints.ai_flags = AI_NUMERICHOST | AI_NUMERICSERV;\n"
        "\tstruct addrinfo *ai_list = NULL;\n"
        "\tif (getaddrinfo(hostname, \"9\", &hints, &ai_list))\n"
        "\t\treturn false;\n\n"
        "\tfreeaddrinfo(ai_list);\n"
        "\treturn true;\n"
        "#endif\n"
        "}",
        "SWITCH-ADDR-IS-NUMERIC",
        "libjuice addr.c addr_is_numeric_hostname inet_pton",
    )

    ice_c = juice_dir / "src/ice.c"
    replace_once(
        ice_c,
        "\tif (getnameinfo((struct sockaddr *)&record->addr, record->len, candidate->hostname, 256,\n"
        "\t                candidate->service, 32, NI_NUMERICHOST | NI_NUMERICSERV | NI_DGRAM)) {\n"
        "\t\tJLOG_ERROR(\"getnameinfo failed, errno=%d\", sockerrno);\n"
        "\t\treturn -1;\n"
        "\t}\n",
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-CANDIDATE-NUMERIC: emit numeric IP literals in SDP candidate lines on Horizon\n"
        "\tif (record->addr.ss_family == AF_INET) {\n"
        "\t\tconst struct sockaddr_in *sin4 = (const struct sockaddr_in *)&record->addr;\n"
        "\t\tif (!inet_ntop(AF_INET, (const void *)&sin4->sin_addr, candidate->hostname, 256)) {\n"
        "\t\t\tJLOG_ERROR(\"inet_ntop failed, errno=%d\", sockerrno);\n"
        "\t\t\treturn -1;\n"
        "\t\t}\n"
        "\t\tsnprintf(candidate->service, 32, \"%u\", (unsigned)ntohs(sin4->sin_port));\n"
        "\t} else if (record->addr.ss_family == AF_INET6) {\n"
        "\t\tconst struct sockaddr_in6 *sin6 = (const struct sockaddr_in6 *)&record->addr;\n"
        "\t\tif (!inet_ntop(AF_INET6, (const void *)&sin6->sin6_addr, candidate->hostname, 256)) {\n"
        "\t\t\tJLOG_ERROR(\"inet_ntop failed, errno=%d\", sockerrno);\n"
        "\t\t\treturn -1;\n"
        "\t\t}\n"
        "\t\tsnprintf(candidate->service, 32, \"%u\", (unsigned)ntohs(sin6->sin6_port));\n"
        "\t} else {\n"
        "\t\tJLOG_ERROR(\"Unsupported address family for candidate\");\n"
        "\t\treturn -1;\n"
        "\t}\n"
        "\tJLOG_DEBUG(\"SWITCH-CANDIDATE-NUMERIC %s:%s\", candidate->hostname, candidate->service);\n"
        "#else\n"
        "\tif (getnameinfo((struct sockaddr *)&record->addr, record->len, candidate->hostname, 256,\n"
        "\t                candidate->service, 32, NI_NUMERICHOST | NI_NUMERICSERV | NI_DGRAM)) {\n"
        "\t\tJLOG_ERROR(\"getnameinfo failed, errno=%d\", sockerrno);\n"
        "\t\treturn -1;\n"
        "\t}\n"
        "#endif\n",
        "SWITCH-CANDIDATE-NUMERIC",
        "libjuice ice.c numeric candidate formatting",
    )

    replace_once(
        ice_c,
        "int ice_resolve_candidate(ice_candidate_t *candidate, ice_resolve_mode_t mode) {\n"
        "\tstruct addrinfo hints;\n"
        "\tmemset(&hints, 0, sizeof(hints));\n"
        "\thints.ai_family = AF_UNSPEC;\n"
        "\tif (candidate->transport != ICE_CANDIDATE_TRANSPORT_UDP) {\n"
        "\t\thints.ai_socktype = SOCK_STREAM;\n"
        "\t\thints.ai_protocol = IPPROTO_TCP;\n"
        "\t} else {\n"
        "\t\thints.ai_socktype = SOCK_DGRAM;\n"
        "\t\thints.ai_protocol = IPPROTO_UDP;\n"
        "\t}\n"
        "#ifdef AI_ADDRCONFIG\n"
        "\thints.ai_flags = AI_ADDRCONFIG;\n"
        "#endif",
        "int ice_resolve_candidate(ice_candidate_t *candidate, ice_resolve_mode_t mode) {\n"
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-ICE-RESOLVE: resolve numeric candidates via inet_pton without sfdnsres IPC\n"
        "\t{\n"
        "\t\tconst int socktype =\n"
        "\t\t    (candidate->transport != ICE_CANDIDATE_TRANSPORT_UDP) ? SOCK_STREAM : SOCK_DGRAM;\n"
        "\t\tunsigned long port_val = 0;\n"
        "\t\tbool port_ok = (candidate->service[0] != '\\0');\n"
        "\t\tfor (const char *p = candidate->service; port_ok && *p; ++p) {\n"
        "\t\t\tif (*p < '0' || *p > '9') {\n"
        "\t\t\t\tport_ok = false;\n"
        "\t\t\t\tbreak;\n"
        "\t\t\t}\n"
        "\t\t\tport_val = port_val * 10UL + (unsigned long)(*p - '0');\n"
        "\t\t\tif (port_val > 65535UL) {\n"
        "\t\t\t\tport_ok = false;\n"
        "\t\t\t\tbreak;\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t\tif (port_ok) {\n"
        "\t\t\tstruct sockaddr_in sin4;\n"
        "\t\t\tmemset(&sin4, 0, sizeof(sin4));\n"
        "\t\t\tif (inet_pton(AF_INET, candidate->hostname, &sin4.sin_addr) == 1) {\n"
        "\t\t\t\tsin4.sin_family = AF_INET;\n"
        "\t\t\t\tsin4.sin_port = htons((uint16_t)port_val);\n"
        "\t\t\t\tcandidate->resolved.len = (socklen_t)sizeof(sin4);\n"
        "\t\t\t\tmemcpy(&candidate->resolved.addr, &sin4, sizeof(sin4));\n"
        "\t\t\t\tcandidate->resolved.socktype = socktype;\n"
        "\t\t\t\treturn 0;\n"
        "\t\t\t}\n"
        "\t\t\tstruct sockaddr_in6 sin6;\n"
        "\t\t\tmemset(&sin6, 0, sizeof(sin6));\n"
        "\t\t\tif (inet_pton(AF_INET6, candidate->hostname, &sin6.sin6_addr) == 1) {\n"
        "\t\t\t\tsin6.sin6_family = AF_INET6;\n"
        "\t\t\t\tsin6.sin6_port = htons((uint16_t)port_val);\n"
        "\t\t\t\tcandidate->resolved.len = (socklen_t)sizeof(sin6);\n"
        "\t\t\t\tmemcpy(&candidate->resolved.addr, &sin6, sizeof(sin6));\n"
        "\t\t\t\tcandidate->resolved.socktype = socktype;\n"
        "\t\t\t\treturn 0;\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t\tif (mode != ICE_RESOLVE_MODE_LOOKUP) {\n"
        "\t\t\tJLOG_INFO(\"Failed to resolve numeric candidate: %s:%s\", candidate->hostname, candidate->service);\n"
        "\t\t\tcandidate->resolved.len = 0;\n"
        "\t\t\treturn -1;\n"
        "\t\t}\n"
        "\t}\n"
        "#endif\n"
        "\tstruct addrinfo hints;\n"
        "\tmemset(&hints, 0, sizeof(hints));\n"
        "#if defined(__SWITCH__)\n"
        "\thints.ai_family = AF_INET;\n"
        "#else\n"
        "\thints.ai_family = AF_UNSPEC;\n"
        "#endif\n"
        "\tif (candidate->transport != ICE_CANDIDATE_TRANSPORT_UDP) {\n"
        "\t\thints.ai_socktype = SOCK_STREAM;\n"
        "\t\thints.ai_protocol = IPPROTO_TCP;\n"
        "\t} else {\n"
        "\t\thints.ai_socktype = SOCK_DGRAM;\n"
        "\t\thints.ai_protocol = IPPROTO_UDP;\n"
        "\t}\n"
        "#if defined(AI_ADDRCONFIG) && !defined(__SWITCH__)\n"
        "\t// SWITCH-ICE-NO-ADDRCONFIG\n"
        "\thints.ai_flags = AI_ADDRCONFIG;\n"
        "#endif",
        "SWITCH-ICE-RESOLVE",
        "libjuice ice.c ice_resolve_candidate fast-path and no AI_ADDRCONFIG",
    )

    conn_mux_c = juice_dir / "src/conn_mux.c"
    replace_once(
        conn_mux_c,
        "\t\t\tchar host[ADDR_MAX_NUMERICHOST_LEN];\n"
        "\t\t\tif (getnameinfo((const struct sockaddr *)&src->addr, src->len, host, ADDR_MAX_NUMERICHOST_LEN, NULL, 0, NI_NUMERICHOST)) {\n"
        "\t\t\t\tJLOG_ERROR(\"getnameinfo failed, errno=%d\", sockerrno);\n"
        "\t\t\t\treturn NULL;\n"
        "\t\t\t}",
        "\t\t\tchar host[ADDR_MAX_NUMERICHOST_LEN];\n"
        "#if defined(__SWITCH__)\n"
        "\t\t\t// SWITCH-CONNMUX-NUMERIC: avoid Horizon sfdnsres getnameinfo()\n"
        "\t\t\tif (src->addr.ss_family == AF_INET) {\n"
        "\t\t\t\tconst struct sockaddr_in *sin4 = (const struct sockaddr_in *)&src->addr;\n"
        "\t\t\t\tif (!inet_ntop(AF_INET, (const void *)&sin4->sin_addr, host, ADDR_MAX_NUMERICHOST_LEN)) {\n"
        "\t\t\t\t\tJLOG_ERROR(\"inet_ntop failed, errno=%d\", sockerrno);\n"
        "\t\t\t\t\treturn NULL;\n"
        "\t\t\t\t}\n"
        "\t\t\t} else if (src->addr.ss_family == AF_INET6) {\n"
        "\t\t\t\tconst struct sockaddr_in6 *sin6 = (const struct sockaddr_in6 *)&src->addr;\n"
        "\t\t\t\tif (!inet_ntop(AF_INET6, (const void *)&sin6->sin6_addr, host, ADDR_MAX_NUMERICHOST_LEN)) {\n"
        "\t\t\t\t\tJLOG_ERROR(\"inet_ntop failed, errno=%d\", sockerrno);\n"
        "\t\t\t\t\treturn NULL;\n"
        "\t\t\t\t}\n"
        "\t\t\t} else {\n"
        "\t\t\t\treturn NULL;\n"
        "\t\t\t}\n"
        "#else\n"
        "\t\t\tif (getnameinfo((const struct sockaddr *)&src->addr, src->len, host, ADDR_MAX_NUMERICHOST_LEN, NULL, 0, NI_NUMERICHOST)) {\n"
        "\t\t\t\tJLOG_ERROR(\"getnameinfo failed, errno=%d\", sockerrno);\n"
        "\t\t\t\treturn NULL;\n"
        "\t\t\t}\n"
        "#endif",
        "SWITCH-CONNMUX-NUMERIC",
        "libjuice conn_mux.c numeric formatting",
    )


def patch_libjuice_rx_probe(juice_dir: Path) -> None:
    """Add low-overhead receive-loop probe hooks controlled by LEVELUP_RX_PROFILE.

    The hooks compile into libjuice as calls to a weak symbol. Probe builds
    define ``switch_rx_probe`` in the application; release builds leave it
    unresolved (null), so the branch is never taken and no probe data is
    recorded. Every hook only passes monotonic nanosecond timestamps and
    integer counters; formatting and logging stay on the application side.
    """
    conn_poll = juice_dir / "src/conn_poll.c"
    include_anchor = (
        "#if defined(__SWITCH__)\n"
        "// SWITCH-JUICE-CONN-POLL-INCLUDES\n"
        "#include <time.h>\n"
        "#endif"
    )
    include_patched = include_anchor + (
        "\n\n#if defined(__SWITCH__)\n"
        "// SWITCH-RX-PROBE: optional libjuice receive-loop hook\n"
        "#include <switch.h>\n"
        "extern void switch_rx_probe(int kind, uint64_t a, uint64_t b, uint64_t c, uint64_t d) __attribute__((weak));\n"
        "static inline uint64_t switch_rx_now_ns(void) { return armTicksToNs(armGetSystemTick()); }\n"
        "#define SWITCH_RX_EV(kind, a, b, c, d) do { if (switch_rx_probe) switch_rx_probe((kind), (a), (b), (c), (d)); } while (0)\n"
        "#else\n"
        "#define SWITCH_RX_EV(kind, a, b, c, d) ((void)0)\n"
        "#endif"
    )
    replace_once(
        conn_poll,
        include_anchor,
        include_patched,
        "SWITCH-RX-PROBE: optional libjuice receive-loop hook",
        "libjuice conn_poll.c receive probe macros",
    )

    udp_anchor = (
        "\tif (pfd->revents & POLLIN) {\n"
        "\t\tchar buffer[BUFFER_SIZE];\n"
        "\t\taddr_record_t src;\n"
        "\t\tint ret = 0;\n"
        "\t\tint left = 1000; // limit for fairness between sockets\n"
        "\t\twhile (left--) {\n"
        "\t\t\tif ((ret = conn_poll_recv_udp(conn_impl->udp_sock, buffer, BUFFER_SIZE,\n"
        "\t\t\t\t\t\t\t&src)) <= 0) {\n"
        "\t\t\t\tbreak;\n"
        "\t\t\t}\n"
        "\n"
        "\t\t\tif (agent_conn_recv(agent, buffer, (size_t)ret, &src) != 0) {\n"
        "\t\t\t\tJLOG_WARN(\"Agent receive failed\");\n"
        "\t\t\t\tconn_impl->state = CONN_STATE_FINISHED;\n"
        "\t\t\t\tbreak;\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\n"
        "\t\tif (conn_impl->state == CONN_STATE_FINISHED)\n"
        "\t\t\treturn;"
    )
    udp_patched = (
        "\tif (pfd->revents & POLLIN) {\n"
        "\t\tchar buffer[BUFFER_SIZE];\n"
        "\t\taddr_record_t src;\n"
        "\t\tint ret = 0;\n"
        "\t\tint left = 1000; // limit for fairness between sockets\n"
        "#if defined(__SWITCH__)\n"
        "\t\tuint64_t switch_rx_batch_ns = switch_rx_now_ns();\n"
        "\t\tuint64_t switch_rx_packets = 0;\n"
        "\t\tSWITCH_RX_EV(3 /* BATCH_BEGIN */, switch_rx_batch_ns, (uint64_t)conn_impl->udp_sock, 0, 0);\n"
        "#endif\n"
        "\t\twhile (left--) {\n"
        "#if defined(__SWITCH__)\n"
        "\t\t\tuint64_t switch_rx_t0 = switch_rx_now_ns();\n"
        "#endif\n"
        "\t\t\tif ((ret = conn_poll_recv_udp(conn_impl->udp_sock, buffer, BUFFER_SIZE,\n"
        "\t\t\t\t\t\t\t&src)) <= 0) {\n"
        "#if defined(__SWITCH__)\n"
        "\t\t\t\tuint64_t switch_rx_t1 = switch_rx_now_ns();\n"
        "\t\t\t\tSWITCH_RX_EV(4 /* PACKET */, switch_rx_t1, switch_rx_t1 - switch_rx_t0, 0,\n"
        "\t\t\t\t\t\t\t (uint64_t)(int64_t)ret);\n"
        "#endif\n"
        "\t\t\t\tbreak;\n"
        "\t\t\t}\n"
        "#if defined(__SWITCH__)\n"
        "\t\t\tuint64_t switch_rx_t1 = switch_rx_now_ns();\n"
        "#endif\n"
        "\n"
        "\t\t\tif (agent_conn_recv(agent, buffer, (size_t)ret, &src) != 0) {\n"
        "#if defined(__SWITCH__)\n"
        "\t\t\t\tuint64_t switch_rx_t2 = switch_rx_now_ns();\n"
        "\t\t\t\tSWITCH_RX_EV(4 /* PACKET */, switch_rx_t2, switch_rx_t1 - switch_rx_t0,\n"
        "\t\t\t\t\t\t\t switch_rx_t2 - switch_rx_t1, (uint64_t)(int64_t)ret);\n"
        "#endif\n"
        "\t\t\t\tJLOG_WARN(\"Agent receive failed\");\n"
        "\t\t\t\tconn_impl->state = CONN_STATE_FINISHED;\n"
        "\t\t\t\tbreak;\n"
        "\t\t\t}\n"
        "#if defined(__SWITCH__)\n"
        "\t\t\tuint64_t switch_rx_t2 = switch_rx_now_ns();\n"
        "\t\t\tSWITCH_RX_EV(4 /* PACKET */, switch_rx_t2, switch_rx_t1 - switch_rx_t0,\n"
        "\t\t\t\t\t\t switch_rx_t2 - switch_rx_t1, (uint64_t)ret);\n"
        "\t\t\tswitch_rx_packets++;\n"
        "#endif\n"
        "\t\t}\n"
        "\n"
        "#if defined(__SWITCH__)\n"
        "\t\tSWITCH_RX_EV(5 /* BATCH_END */, switch_rx_now_ns(), switch_rx_packets,\n"
        "\t\t\t\t\t (left < 0 && switch_rx_packets == 1000 && ret > 0) ? 1 : 0,\n"
        "\t\t\t\t\t (uint64_t)(int64_t)ret);\n"
        "#endif\n"
        "\n"
        "\t\tif (conn_impl->state == CONN_STATE_FINISHED)\n"
        "\t\t\treturn;"
    )
    replace_once(
        conn_poll,
        udp_anchor,
        udp_patched,
        "SWITCH_RX_EV(3 /* BATCH_BEGIN */, switch_rx_batch_ns",
        "libjuice conn_poll.c per-batch/per-packet probe",
    )

    poll_anchor = (
        "\t\tJLOG_VERBOSE(\"Entering poll on %d sockets for %d ms\", count, (int)timediff);\n"
        "\t\tint ret = poll(pfds.pfds, pfds.size, (int)timediff);\n"
        "\t\tJLOG_VERBOSE(\"Leaving poll\");"
    )
    poll_patched = (
        "\t\tJLOG_VERBOSE(\"Entering poll on %d sockets for %d ms\", count, (int)timediff);\n"
        "#if defined(__SWITCH__)\n"
        "\t\tuint64_t switch_rx_poll_start = switch_rx_now_ns();\n"
        "\t\tSWITCH_RX_EV(1 /* POLL_BEGIN */, switch_rx_poll_start, (uint64_t)(int64_t)timediff,\n"
        "\t\t\t\t\t (uint64_t)count, 0);\n"
        "#endif\n"
        "\t\tint ret = poll(pfds.pfds, pfds.size, (int)timediff);\n"
        "#if defined(__SWITCH__)\n"
        "\t\tuint64_t switch_rx_poll_end = switch_rx_now_ns();\n"
        "\t\tSWITCH_RX_EV(2 /* POLL_END */, switch_rx_poll_end, (uint64_t)(int64_t)ret,\n"
        "\t\t\t\t\t switch_rx_poll_end - switch_rx_poll_start, 0);\n"
        "#endif\n"
        "\t\tJLOG_VERBOSE(\"Leaving poll\");"
    )
    replace_once(
        conn_poll,
        poll_anchor,
        poll_patched,
        "SWITCH_RX_EV(1 /* POLL_BEGIN */",
        "libjuice conn_poll.c poll wait probe",
    )


def patch_libjuice_rx_sched(juice_dir: Path) -> None:
    """Give the libjuice poll thread a predictable, higher-than-default lane.

    The 9003/9004 Switch logs showed the poll thread running at priority 59
    (default pthread) and being preempted for hundreds of microseconds to
    milliseconds per recvfrom call, starving the receive path at 1020 MHz.
    Keep it above other default-priority threads (audio/orchestrator/worker
    pthreads) but strictly below the UI (0x20), HID input (0x1F) and NVDEC
    decode (0x24) threads, and pin it to the input core (ordinal 1) so it
    cannot be starved by the UI or NVDEC cores.
    """
    conn_poll = juice_dir / "src/conn_poll.c"
    replace_once(
        conn_poll,
        "static thread_return_t THREAD_CALL conn_thread_entry(void *arg) {\n"
        "\tthread_set_name_self(\"juice poll\");\n"
        "\tconn_registry_t *registry = (conn_registry_t *)arg;\n"
        "\tconn_poll_run(registry);\n"
        "\treturn (thread_return_t)0;\n"
        "}\n",
        "static thread_return_t THREAD_CALL conn_thread_entry(void *arg) {\n"
        "\tthread_set_name_self(\"juice poll\");\n"
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-RX-SCHED: above default pthreads (59), below UI (0x20), HID (0x1F),\n"
        "\t// and NVDEC decode (0x24); pinned to the input core (ordinal 1).\n"
        "\t{\n"
        "\t\ts32 preferred = -1;\n"
        "\t\tu64 affinity = 0;\n"
        "\t\tif (R_SUCCEEDED(svcGetThreadCoreMask(&preferred, &affinity, CUR_THREAD_HANDLE))) {\n"
        "\t\t\ts32 target = -1;\n"
        "\t\t\ts32 last = -1;\n"
        "\t\t\tint ordinal = 1;\n"
        "\t\t\tfor (s32 core = 0; core < 64; ++core) {\n"
        "\t\t\t\tif ((affinity & (1ULL << core)) == 0)\n"
        "\t\t\t\t\tcontinue;\n"
        "\t\t\t\tlast = core;\n"
        "\t\t\t\tif (ordinal == 0) {\n"
        "\t\t\t\t\ttarget = core;\n"
        "\t\t\t\t\tbreak;\n"
        "\t\t\t\t}\n"
        "\t\t\t\tordinal--;\n"
        "\t\t\t}\n"
        "\t\t\tif (target < 0)\n"
        "\t\t\t\ttarget = last;\n"
        "\t\t\tif (target >= 0 && R_FAILED(svcSetThreadCoreMask(CUR_THREAD_HANDLE, target, (u64)1 << target)))\n"
        "\t\t\t\tsvcSetThreadCoreMask(CUR_THREAD_HANDLE, target, affinity);\n"
        "\t\t}\n"
        "\t\tsvcSetThreadPriority(CUR_THREAD_HANDLE, 0x26);\n"
        "\t}\n"
        "#endif\n"
        "\tconn_registry_t *registry = (conn_registry_t *)arg;\n"
        "\tconn_poll_run(registry);\n"
        "\treturn (thread_return_t)0;\n"
        "}\n",
        "SWITCH-RX-SCHED",
        "libjuice conn_poll.c poll thread scheduling",
    )


def patch_libsrtp(srtp_dir: Path) -> None:
    srtp_cmake = srtp_dir / "CMakeLists.txt"
    replace_once(
        srtp_cmake,
        "elseif(ENABLE_MBEDTLS)\n"
        "  target_include_directories(srtp2 PRIVATE ${MBEDTLS_INCLUDE_DIRS})\n"
        "  target_link_libraries(srtp2 ${MBEDTLS_LIBRARIES})",
        "elseif(ENABLE_MBEDTLS)\n"
        "  if(TARGET MbedTLS::MbedTLS)\n"
        "    target_link_libraries(srtp2 PRIVATE MbedTLS::MbedTLS)\n"
        "  elseif(TARGET MbedTLS::mbedcrypto)\n"
        "    target_link_libraries(srtp2 PRIVATE MbedTLS::mbedcrypto)\n"
        "  else()\n"
        "    target_include_directories(srtp2 PRIVATE ${MBEDTLS_INCLUDE_DIRS})\n"
        "    target_link_libraries(srtp2 PRIVATE ${MBEDTLS_LIBRARIES})\n"
        "  endif()",
        "elseif(TARGET MbedTLS::mbedcrypto)",
        "libsrtp CMakeLists.txt MbedTLS target link",
    )

    datatypes_h = srtp_dir / "crypto/include/datatypes.h"
    text = read_text(datatypes_h)
    if "#include <arpa/inet.h>" not in text:
        write_text(datatypes_h, "#include <arpa/inet.h>\n" + text)
        print("[ok]   libsrtp datatypes.h")
    else:
        print("[skip] libsrtp datatypes.h: already patched")


def patch_usrsctp(usrsctp_dir: Path) -> None:
    # Horizon OS (libnx) uses BSD-style sockaddrs: struct sockaddr carries
    # sa_len at offset 0 and sa_family at offset 1, and usrsctp's CMake detects
    # sa_len, so usrsctplib is compiled with HAVE_SA_LEN. usrsctp.h however only
    # switches to the "len + family" sockaddr_conn layout for Apple/BSD targets,
    # so on Switch the header declared {uint16_t family, port, addr} while the
    # library read sa_family from offset 1 -> the family came back as 0 and
    # usrsctp_bind() failed with EAFNOSUPPORT (newlib 106), killing the SCTP
    # transport right after "DTLS handshake finished".
    usrsctp_h = usrsctp_dir / "usrsctplib/usrsctp.h"
    replace_once(
        usrsctp_h,
        "#if defined(__APPLE__) || defined(__Bitrig__) || defined(__DragonFly__) || \\\n"
        "    defined(__FreeBSD__) || defined(__OpenBSD__) || defined(__NetBSD__)",
        "#if defined(__APPLE__) || defined(__Bitrig__) || defined(__DragonFly__) || \\\n"
        "    defined(__FreeBSD__) || defined(__OpenBSD__) || defined(__NetBSD__) || \\\n"
        "    defined(__SWITCH__)",
        "defined(__SWITCH__)\nstruct sockaddr_conn",
        "usrsctp.h sockaddr_conn BSD layout for Switch",
    )
    replace_once(
        usrsctp_h,
        "struct sockaddr_conn {\n"
        "\tuint8_t sconn_len;\n"
        "\tuint8_t sconn_family;\n"
        "\tuint16_t sconn_port;\n"
        "\tvoid *sconn_addr;\n"
        "};",
        "struct sockaddr_conn {\n"
        "\tuint8_t sconn_len;\n"
        "\tuint8_t sconn_family;\n"
        "\tuint16_t sconn_port;\n"
        "\tvoid *sconn_addr;\n"
        "};\n"
        "#if defined(__SWITCH__) && !defined(HAVE_SCONN_LEN)\n"
        "/* SWITCH-HAVE-SCONN-LEN: ensure both usrsctp and libdatachannel populate sconn_len=16 */\n"
        "#define HAVE_SCONN_LEN 1\n"
        "#endif",
        "SWITCH-HAVE-SCONN-LEN",
        "usrsctp.h define HAVE_SCONN_LEN for Switch",
    )

    user_malloc = usrsctp_dir / "usrsctplib/user_malloc.h"
    replace_once(
        user_malloc,
        "#include <sys/types.h>",
        "#include <sys/types.h>\n"
        "#if defined(__SWITCH__)\n"
        "#ifndef _U_TYPES_DEFINED\n"
        "#define _U_TYPES_DEFINED\n"
        "typedef unsigned char u_char;\n"
        "typedef unsigned short u_short;\n"
        "typedef unsigned int u_int;\n"
        "typedef unsigned long u_long;\n"
        "#endif\n"
        "#endif",
        "_U_TYPES_DEFINED",
        "usrsctp user_malloc.h",
    )

    socketvar = usrsctp_dir / "usrsctplib/user_socketvar.h"
    replace_once(
        socketvar,
        "#if !defined(__DragonFly__) && !defined(__FreeBSD__) && !defined(__NetBSD__) && !defined(_WIN32) && !defined(__native_client__)\n"
        "#include <sys/uio.h>\n"
        "#endif",
        "#if defined(__SWITCH__)\n"
        "#include <sys/_iovec.h>\n"
        "#elif !defined(__DragonFly__) && !defined(__FreeBSD__) && !defined(__NetBSD__) && !defined(_WIN32) && !defined(__native_client__)\n"
        "#include <sys/uio.h>\n"
        "#endif",
        "<sys/_iovec.h>",
        "usrsctp user_socketvar.h iovec",
    )
    replace_once(
        socketvar,
        "#if defined(__APPLE__) || defined(__DragonFly__) || defined(__FreeBSD__) || defined(__OpenBSD__) || defined(_WIN32) || defined(__native_client__)",
        "#if defined(__APPLE__) || defined(__DragonFly__) || defined(__FreeBSD__) || defined(__OpenBSD__) || defined(_WIN32) || defined(__native_client__) || defined(__SWITCH__)",
        "defined(__native_client__) || defined(__SWITCH__)",
        "usrsctp user_socketvar.h UIO_MAXIOV",
    )

    os_userspace = usrsctp_dir / "usrsctplib/netinet/sctp_os_userspace.h"
    text = read_text(os_userspace)
    if "SWITCH-USRSCTP-PATCH" in text:
        print("[skip] usrsctp sctp_os_userspace.h: already patched")
    else:
        text = (
            "/* SWITCH-USRSCTP-PATCH */\n"
            "#if defined(__SWITCH__)\n"
            "#ifndef _GNU_SOURCE\n"
            "#define _GNU_SOURCE 1\n"
            "#endif\n"
            "#ifndef _POSIX_C_SOURCE\n"
            "#define _POSIX_C_SOURCE 200809L\n"
            "#endif\n"
            "#endif\n"
            + text
        )

        replacements = [
            (
                "#if defined(_WIN32) || defined(__native_client__)\n\n"
                "#define IFNAMSIZ 64\n\n"
                "#define random() rand()\n"
                "#define srandom(s) srand(s)",
                "#if defined(__SWITCH__)\n"
                "#include <netinet/in.h>\n"
                "#include <arpa/inet.h>\n"
                "#ifndef _U_TYPES_DEFINED\n"
                "#define _U_TYPES_DEFINED\n"
                "typedef unsigned char u_char;\n"
                "typedef unsigned short u_short;\n"
                "typedef unsigned int u_int;\n"
                "typedef unsigned long u_long;\n"
                "#endif\n"
                "#endif\n"
                "#if defined(_WIN32) || defined(__native_client__) || defined(__SWITCH__)\n\n"
                "#define IFNAMSIZ 64\n\n"
                "#if defined(_WIN32)\n"
                "#define random() rand()\n"
                "#define srandom(s) srand(s)\n"
                "#endif",
            ),
            (
                "struct iovec {\n\tsize_t len;\n\tchar *buf;\n};\n\n#define iov_base buf\n#define iov_len\tlen",
                "#if !defined(__SWITCH__)\nstruct iovec {\n\tsize_t len;\n\tchar *buf;\n};\n\n#define iov_base buf\n#define iov_len\tlen\n#endif",
            ),
            (
                "struct ifa_msghdr {\n"
                "\tuint16_t         ifam_msglen;\n"
                "\tunsigned char    ifam_version;\n"
                "\tunsigned char    ifam_type;\n"
                "\tuint32_t         ifam_addrs;\n"
                "\tuint32_t         ifam_flags;\n"
                "\tuint16_t         ifam_index;\n"
                "\tuint32_t         ifam_metric;\n"
                "};",
                "#if !defined(__SWITCH__)\n"
                "struct ifa_msghdr {\n"
                "\tuint16_t         ifam_msglen;\n"
                "\tunsigned char    ifam_version;\n"
                "\tunsigned char    ifam_type;\n"
                "\tuint32_t         ifam_addrs;\n"
                "\tuint32_t         ifam_flags;\n"
                "\tuint16_t         ifam_index;\n"
                "\tuint32_t         ifam_metric;\n"
                "};\n"
                "#endif",
            ),
            (
                "#if !defined(_WIN32) && !defined(__native_client__)\n"
                "#include <net/if.h>\n"
                "#include <netinet/in.h>\n"
                "#include <netinet/in_systm.h>\n"
                "#include <netinet/ip.h>\n"
                "#endif",
                "#if defined(__SWITCH__)\n"
                "#include <net/if.h>\n"
                "#include <netinet/in.h>\n"
                "#elif !defined(_WIN32) && !defined(__native_client__)\n"
                "#include <net/if.h>\n"
                "#include <netinet/in.h>\n"
                "#include <netinet/in_systm.h>\n"
                "#include <netinet/ip.h>\n"
                "#endif",
            ),
            (
                "#if !defined(_WIN32)\n#if defined(INET) || defined(INET6)\n#include <ifaddrs.h>",
                "#if !defined(_WIN32) && !defined(__SWITCH__)\n#if defined(INET) || defined(INET6)\n#include <ifaddrs.h>",
            ),
            (
                "#if defined(__DragonFly__) || defined(__FreeBSD__) || defined(__OpenBSD__) || defined(__native_client__)",
                "#if defined(__DragonFly__) || defined(__FreeBSD__) || defined(__OpenBSD__) || defined(__native_client__) || defined(__SWITCH__)",
            ),
            (
                "#if defined(__native_client__)\n#define\ttimercmp",
                "#if defined(__native_client__) || defined(__SWITCH__)\n#define\ttimercmp",
            ),
            (
                "#if defined(__APPLE__) || defined(__DragonFly__) || defined(__linux__) || defined(__native_client__) || defined(__NetBSD__) || defined(_WIN32) || defined(__Fuchsia__) || defined(__EMSCRIPTEN__)",
                "#if defined(__APPLE__) || defined(__DragonFly__) || defined(__linux__) || defined(__native_client__) || defined(__NetBSD__) || defined(_WIN32) || defined(__Fuchsia__) || defined(__EMSCRIPTEN__) || defined(__SWITCH__)",
            ),
        ]
        for old, new in replacements:
            if old not in text:
                raise RuntimeError(f"[FAIL] usrsctp sctp_os_userspace.h anchor not found:\n{old}")
            text = text.replace(old, new, 1)
        write_text(os_userspace, text)
        print("[ok]   usrsctp sctp_os_userspace.h")

    user_env = usrsctp_dir / "usrsctplib/user_environment.c"
    replace_once(
        user_env,
        "#else\n#error \"Unknown platform. Please provide platform specific RNG.\"\n#endif",
        "#elif defined(__SWITCH__)\n"
        "#include <switch.h>\n"
        "#include <stdlib.h>\n"
        "#include <stdint.h>\n"
        "void init_random(void) {}\n"
        "void read_random(void *buf, size_t size) {\n"
        "\tif (R_SUCCEEDED(csrngInitialize())) {\n"
        "\t\tResult rc = csrngGetRandomBytes(buf, size);\n"
        "\t\tcsrngExit();\n"
        "\t\tif (R_SUCCEEDED(rc)) {\n"
        "\t\t\treturn;\n"
        "\t\t}\n"
        "\t}\n"
        "\tuint8_t *p = (uint8_t *)buf;\n"
        "\tfor (size_t i = 0; i < size; i++) {\n"
        "\t\tp[i] = (uint8_t)(rand() & 0xFF);\n"
        "\t}\n"
        "}\n"
        "void finish_random(void) {}\n"
        "#else\n"
        "#error \"Unknown platform. Please provide platform specific RNG.\"\n"
        "#endif",
        "#elif defined(__SWITCH__)",
        "usrsctp user_environment.c RNG",
    )


def patch_libjuice_rx_mmsg(juice_dir: Path) -> None:
    """Zero-allocation direct bsdRecvMMsg(32) receive loop for RX probe builds (9009 v3).

    Same wire format and batch size as 9007/9008, with three reliability fixes:
    1. Raw BSD socket fd lookup uses official sys/iosupport.h __handle,
       __get_handle(), devoptab_list[] (const devoptab_t*[], STD_MAX=35 slots)
       indexed directly by handle->device (never declaring devoptab_list as a
       single void*).
    2. bsdRecvMMsg n<0 is only treated as end-of-drain when converted errno is
       EAGAIN/EWOULDBLOCK. Any real BSD error disables MMSG for this socket,
       emits runtime MMSG_MODE=0 (so [RX4] mmsgMode reflects actual mode), and
       runs the legacy recvfrom loop in the SAME poll round. Parse/pack/raw-fd
       failures do the same. A 64-round POLLIN no-delivery watchdog also disables
       MMSG so MMSG can never strand the session at WaitingFirstFrame.
    3. Payload length uses rx_mmsg_effective_data_len(dataLen, msgLen) so a
       server that updates only one length field never leaves untouched capacity
       bytes inside the RTP/SRTP payload, and logs ONE first informative batch
       summary per socket for wire ground-truth verification.

    Apply on a clean libjuice tree (after patch_libjuice, patch_libjuice_rx_probe,
    patch_libjuice_rx_sched) — main() already calls them in that order. To rebuild
    an already-MMSG32-patched deps tree, re-copy clean libjuice sources first so
    the function never performs a partial in-place edit.
    """
    conn_poll = juice_dir / "src/conn_poll.c"
    repo_root = Path(__file__).resolve().parents[2]
    wire_src = repo_root / "app/src/levelup/rx_mmsg_wire.h"
    wire_dst = juice_dir / "src/rx_mmsg_wire.h"
    wire_text = read_text(wire_src)
    if not wire_dst.exists() or read_text(wire_dst) != wire_text:
        write_text(wire_dst, wire_text)
        print("[ok]   libjuice rx_mmsg_wire.h copied")
    else:
        print("[skip] libjuice rx_mmsg_wire.h already up to date")

    sentinel = "SWITCH-RX-MMSG32-NO-STALL"
    text = read_text(conn_poll)
    if sentinel in text:
        print("[skip] libjuice conn_poll.c MMSG32 NO-STALL v3: already patched")
        return
    if "SWITCH-RX-MMSG32" in text:
        raise RuntimeError(
            "[FAIL] patch_libjuice_rx_mmsg refuses partial upgrade of an already-MMSG32 "
            "conn_poll.c; restore clean libjuice source and run patch_libjuice + rx_probe + "
            "rx_sched + rx_mmsg (or libjuice main chain) cleanly"
        )
    if "SWITCH-RX-PROBE" not in text:
        raise RuntimeError("[FAIL] patch_libjuice_rx_mmsg requires patch_libjuice_rx_probe first")

    inc_anchor = (
        "#else\n"
        "#define SWITCH_RX_EV(kind, a, b, c, d) ((void)0)\n"
        "#endif"
    )
    inc_new = inc_anchor + (
        "\n\n#if defined(__SWITCH__)\n"
        "// SWITCH-RX-MMSG32-INC: direct bsdRecvMMsg service call without libnx heap churn\n"
        "#include <switch/services/bsd.h>\n"
        "#include <sys/iosupport.h>\n"
        "#include <malloc.h>\n"
        "#include <stdio.h>\n"
        "#include <stdlib.h>\n"
        "#include \"rx_mmsg_wire.h\"\n"
        "// SWITCH-RX-MMSG32-DEVOP-FIX: devoptab_list is const devoptab_t*[], not a single pointer\n"
        "extern int _convert_errno(int bsdErrno);\n"
        "#endif"
    )
    replace_once(
        conn_poll, inc_anchor, inc_new,
        "SWITCH-RX-MMSG32-INC", "libjuice conn_poll.c MMSG32 includes",
    )

    struct_anchor = (
        "\tint send_ds;\n"
        "\ttimestamp_t next_timestamp;\n"
        "} conn_impl_t;"
    )
    struct_new = (
        "\tint send_ds;\n"
        "\ttimestamp_t next_timestamp;\n"
        "#if defined(__SWITCH__)\n"
        "\tvoid *switch_rx_wire;          // SWITCH-RX-MMSG32 per-socket wire buffer\n"
        "\tint switch_rx_mmsg;            // 1=MMSG32 active, 0=legacy single recvfrom\n"
        "\tint switch_rx_empty_rounds;    // consecutive POLLIN rounds with 0 delivered pkts\n"
        "\tint switch_rx_first_logged;    // one-shot first-batch log guard per socket\n"
        "#endif\n"
        "} conn_impl_t;"
    )
    replace_once(
        conn_poll, struct_anchor, struct_new,
        "SWITCH-RX-MMSG32 per-socket wire buffer", "libjuice conn_impl_t MMSG32 fields",
    )

    init_anchor = (
        "\tmemset(&conn_impl->tcp_ice_read_context, 0, sizeof(tcp_ice_read_context_t));\n"
        "\n"
        "\tagent->conn_impl = conn_impl;"
    )
    init_new = (
        "\tmemset(&conn_impl->tcp_ice_read_context, 0, sizeof(tcp_ice_read_context_t));\n"
        "#if defined(__SWITCH__)\n"
        "\t// SWITCH-RX-MMSG32 init: allocate wire pages once per socket, never per batch.\n"
        "\t{\n"
        "\t\tint wantMmsg = hosversionAtLeast(7, 0, 0) ? 1 : 0;\n"
        "\t\tFILE *flagFile = fopen(\"sdmc:/switch/levelup-nx/rx-single.flag\", \"rb\");\n"
        "\t\tif (flagFile) {\n"
        "\t\t\tfclose(flagFile);\n"
        "\t\t\twantMmsg = 0;\n"
        "\t\t}\n"
        "\t\tvoid *wire = wantMmsg ? memalign(0x1000, RX_MMSG_WIRE_SIZE) : NULL;\n"
        "\t\tif (wantMmsg && wire) {\n"
        "\t\t\tmemset(wire, 0, RX_MMSG_WIRE_SIZE);\n"
        "\t\t\tconn_impl->switch_rx_wire = wire;\n"
        "\t\t\tconn_impl->switch_rx_mmsg = 1;\n"
        "\t\t} else if (wire) {\n"
        "\t\t\tfree(wire);\n"
        "\t\t}\n"
        "\t\tJLOG_INFO(\"SWITCH-RX-MMSG32 init enabled=%d wireBytes=%u flag=rx-single.flag ver=3\",\n"
        "\t\t\tconn_impl->switch_rx_mmsg, (unsigned)RX_MMSG_WIRE_SIZE);\n"
        "\t\tSWITCH_RX_EV(7 /* MMSG_MODE */, switch_rx_now_ns(), (uint64_t)conn_impl->switch_rx_mmsg,\n"
        "\t\t\t(uint64_t)RX_MMSG_WIRE_SIZE, 0);\n"
        "\t}\n"
        "#endif\n"
        "\n"
        "\tagent->conn_impl = conn_impl;"
    )
    replace_once(
        conn_poll, init_anchor, init_new,
        "SWITCH-RX-MMSG32 init", "libjuice conn_poll_init MMSG32 buffer",
    )

    cleanup_anchor = (
        "\tclosesocket(conn_impl->tcp_sock);\n"
        "\tfree(agent->conn_impl);"
    )
    cleanup_new = (
        "\tclosesocket(conn_impl->tcp_sock);\n"
        "#if defined(__SWITCH__)\n"
        "\tif (conn_impl->switch_rx_wire) {\n"
        "\t\tfree(conn_impl->switch_rx_wire);\n"
        "\t\tconn_impl->switch_rx_wire = NULL;\n"
        "\t}\n"
        "#endif\n"
        "\tfree(agent->conn_impl);"
    )
    replace_once(
        conn_poll, cleanup_anchor, cleanup_new,
        "conn_impl->switch_rx_wire = NULL;", "libjuice conn_poll_cleanup MMSG32 buffer",
    )

    process_anchor = "void conn_poll_process_udp(juice_agent_t *agent, struct pollfd *pfd) {"
    process_text = read_text(conn_poll)
    start = process_text.index(process_anchor)
    end_marker = "\nint conn_poll_recv_udp(socket_t sock,"
    end = process_text.index(end_marker, start)
    old_fn = process_text[start:end]
    if "SWITCH_RX_EV(3 /* BATCH_BEGIN */" not in old_fn:
        raise RuntimeError("[FAIL] probe-patched conn_poll_process_udp anchor missing")

    helper_c = r'''#if defined(__SWITCH__)
// SWITCH-RX-MMSG32-NO-STALL: official libsysbase handle/devoptab lookup + safe fallback.
// Same lookup as libnx's static _socketGetFd: sys/iosupport.h provides __handle,
// __get_handle() and devoptab_list[] (const devoptab_t*[], STD_MAX=35 slots).
static int switch_rx_raw_bsd_fd(socket_t posixSock) {
	const int fd = (int)posixSock;
	if (fd < 0 || fd > 0x3ff)
		return -1;
	__handle *h = __get_handle(fd);
	if (!h || !h->fileStruct || h->device >= (unsigned)STD_MAX)
		return -1;
	const devoptab_t *devop = devoptab_list[h->device];
	if (!devop || !devop->name || strcmp(devop->name, "soc") != 0)
		return -1;
	return *(const int *)h->fileStruct;
}

// Disable MMSG once for this socket, sync runtime mmsgMode telemetry (event 7),
// and never call agent_conn_fail for a receive-path self-fallback.
static void switch_rx_mmsg_disable(conn_impl_t *ci, int reasonCode, int detail) {
	if (!ci->switch_rx_mmsg)
		return;
	ci->switch_rx_mmsg = 0;
	ci->switch_rx_empty_rounds = 0;
	JLOG_WARN("SWITCH-RX-MMSG32 disable -> legacy recvfrom reason=%d detail=%d", reasonCode, detail);
	SWITCH_RX_EV(7 /* MMSG_MODE */, switch_rx_now_ns(), 0u, 0u, (uint64_t)reasonCode);
}
#endif

'''

    new_fn_lines = [
        "#if defined(__SWITCH__)",
        "// SWITCH-RX-MMSG32 helper block precedes this function.",
        "#endif",
        process_anchor,
        "\tconn_impl_t *conn_impl = agent->conn_impl;",
        "",
        "\tif (pfd->revents & POLLNVAL) {",
        "\t\tJLOG_WARN(\"Invalid socket\");",
        "\t\treturn;",
        "\t}",
        "",
        "\tif (pfd->revents & POLLERR) {",
        "\t\tJLOG_WARN(\"UDP socket error\");",
        "\t\tagent_conn_fail(agent);",
        "\t\tconn_impl->state = CONN_STATE_FINISHED;",
        "\t}",
        "",
        "\tif (pfd->revents & POLLIN) {",
        "\t\tchar buffer[BUFFER_SIZE];",
        "\t\taddr_record_t src;",
        "\t\tint ret = 0;",
        "\t\tint left = 1000; // limit for fairness between sockets",
        "#if defined(__SWITCH__)",
        "\t\tuint64_t switch_rx_batch_ns = switch_rx_now_ns();",
        "\t\tuint64_t switch_rx_packets = 0;",
        "\t\tint batchHitCap = 0;",
        "\t\tint runLegacy = 1;",
        "\t\tSWITCH_RX_EV(3 /* BATCH_BEGIN */, switch_rx_batch_ns, (uint64_t)conn_impl->udp_sock, 0, 0);",
        "\t\tif (switch_rx_probe != NULL && conn_impl->switch_rx_mmsg && conn_impl->switch_rx_wire) {",
        "\t\t\trunLegacy = 0;",
        "\t\t\twhile (left > 0) {",
        "\t\t\t\tconst unsigned want = (left < (int)RX_MMSG_MAX_VLEN) ? (unsigned)left : RX_MMSG_MAX_VLEN;",
        "\t\t\t\tif (!rx_mmsg_pack_request((uint8_t *)conn_impl->switch_rx_wire, RX_MMSG_WIRE_SIZE, want)) {",
        "\t\t\t\t\tswitch_rx_mmsg_disable(conn_impl, 1, (int)want);",
        "\t\t\t\t\tret = -SEAGAIN;",
        "\t\t\t\t\trunLegacy = 1;",
        "\t\t\t\t\tbreak;",
        "\t\t\t\t}",
        "\t\t\t\tconst int rawFd = switch_rx_raw_bsd_fd(conn_impl->udp_sock);",
        "\t\t\t\tif (rawFd < 0) {",
        "\t\t\t\t\tswitch_rx_mmsg_disable(conn_impl, 2, rawFd);",
        "\t\t\t\t\tret = -SEAGAIN;",
        "\t\t\t\t\trunLegacy = 1;",
        "\t\t\t\t\tbreak;",
        "\t\t\t\t}",
        "\t\t\t\tstruct timespec switch_rx_ts0 = {0, 0};",
        "\t\t\t\tconst uint64_t switch_rx_t0 = switch_rx_now_ns();",
        "\t\t\t\tconst int n = bsdRecvMMsg(rawFd, conn_impl->switch_rx_wire, RX_MMSG_WIRE_SIZE, want, 0, &switch_rx_ts0);",
        "\t\t\t\tconst uint64_t switch_rx_t1 = switch_rx_now_ns();",
        "\t\t\t\tconst int bsdErr = (n < 0) ? g_bsdErrno : 0;",
        "\t\t\t\tconst int convErr = (n < 0) ? _convert_errno(bsdErr) : 0;",
        "\t\t\t\tconst uint64_t ev6err = (n < 0) ? (uint64_t)(unsigned)convErr : (n == 0 ? (uint64_t)EAGAIN : 0u);",
        "\t\t\t\tSWITCH_RX_EV(6 /* MMSG_IPC */, switch_rx_t1, (uint64_t)(switch_rx_t1 - switch_rx_t0),",
        "\t\t\t\t\t(uint64_t)(n > 0 ? n : 0), ev6err);",
        "\t\t\t\tif (n < 0) {",
        "\t\t\t\t\tif (convErr == EAGAIN || convErr == EWOULDBLOCK) {",
        "\t\t\t\t\t\tret = -SEAGAIN;",
        "\t\t\t\t\t\tSWITCH_RX_EV(4 /* PACKET */, switch_rx_t1, (uint64_t)(switch_rx_t1 - switch_rx_t0), 0,",
        "\t\t\t\t\t\t\t(uint64_t)(int64_t)-1);",
        "\t\t\t\t\t\tbreak;",
        "\t\t\t\t\t}",
        "\t\t\t\t\tif (!conn_impl->switch_rx_first_logged) {",
        "\t\t\t\t\t\tconn_impl->switch_rx_first_logged = 1;",
        "\t\t\t\t\t\tJLOG_WARN(\"SWITCH-RX-MMSG32 first-error ret=%d rawFd=%d want=%u bsdErr=%d convErr=%d\",",
        "\t\t\t\t\t\t\tn, rawFd, want, bsdErr, convErr);",
        "\t\t\t\t\t}",
        "\t\t\t\t\tswitch_rx_mmsg_disable(conn_impl, 3, convErr);",
        "\t\t\t\t\tret = -SEAGAIN;",
        "\t\t\t\t\trunLegacy = 1;",
        "\t\t\t\t\tbreak;",
        "\t\t\t\t}",
        "\t\t\t\tif (n == 0) {",
        "\t\t\t\t\tret = -SEAGAIN;",
        "\t\t\t\t\tSWITCH_RX_EV(4 /* PACKET */, switch_rx_t1, (uint64_t)(switch_rx_t1 - switch_rx_t0), 0,",
        "\t\t\t\t\t\t(uint64_t)(int64_t)-1);",
        "\t\t\t\t\tbreak;",
        "\t\t\t\t}",
        "\t\t\t\tstruct rx_mmsg_view views[RX_MMSG_MAX_VLEN];",
        "\t\t\t\tif (rx_mmsg_parse_response((const uint8_t *)conn_impl->switch_rx_wire,",
        "\t\t\t\t\t\tRX_MMSG_WIRE_SIZE, n, views, want) < 0) {",
        "\t\t\t\t\tJLOG_WARN(\"SWITCH-RX-MMSG32 parse failed n=%d want=%u (fallback now)\", n, want);",
        "\t\t\t\t\tswitch_rx_mmsg_disable(conn_impl, 4, n);",
        "\t\t\t\t\tret = -SEAGAIN;",
        "\t\t\t\t\trunLegacy = 1;",
        "\t\t\t\t\tbreak;",
        "\t\t\t\t}",
        "\t\t\t\tif (!conn_impl->switch_rx_first_logged) {",
        "\t\t\t\t\tconn_impl->switch_rx_first_logged = 1;",
        "\t\t\t\t\tconst struct rx_mmsg_view *v0 = &views[0];",
        "\t\t\t\t\tconst uint32_t eff0 = rx_mmsg_effective_data_len(v0->len, v0->msgLen);",
        "\t\t\t\t\tuint32_t nh0 = 0, dh0 = 0;",
        "\t\t\t\t\tconst size_t nn = v0->nameLen < 4u ? v0->nameLen : 4u;",
        "\t\t\t\t\tconst size_t dn = eff0 < 4u ? eff0 : 4u;",
        "\t\t\t\t\tif (v0->name && nn) memcpy(&nh0, v0->name, nn);",
        "\t\t\t\t\tif (v0->data && dn) memcpy(&dh0, v0->data, dn);",
        "\t\t\t\t\tJLOG_INFO(\"SWITCH-RX-MMSG32 first-batch n=%d rawFd=%d want=%u nameLen=%u dLen=%u msgLen=%d effLen=%u nameHex=%08x dataHex=%08x\",",
        "\t\t\t\t\t\tn, rawFd, want, v0->nameLen, v0->len, (int)v0->msgLen, eff0, nh0, dh0);",
        "\t\t\t\t}",
        "\t\t\t\tleft -= n;",
        "\t\t\t\tmemset(&src, 0, sizeof(src));",
        "\t\t\t\tconst uint64_t amortizedNs = (uint64_t)(switch_rx_t1 - switch_rx_t0) / (uint64_t)n;",
        "\t\t\t\tint breakBatch = 0;",
        "\t\t\t\tfor (int i = 0; i < n; ++i) {",
        "\t\t\t\t\tconst struct rx_mmsg_view *v = &views[i];",
        "\t\t\t\t\tconst uint32_t pktLen = rx_mmsg_effective_data_len(v->len, v->msgLen);",
        "\t\t\t\t\tif (pktLen == 0 || !v->data || !v->name)",
        "\t\t\t\t\t\tcontinue; // skip empty/missing datagrams like conn_poll_recv_udp",
        "\t\t\t\t\tif (pktLen > (uint32_t)sizeof(buffer) || v->nameLen > (uint32_t)sizeof(src.addr))",
        "\t\t\t\t\t\tcontinue;",
        "\t\t\t\t\tmemcpy(buffer, v->data, pktLen);",
        "\t\t\t\t\tmemcpy(&src.addr, v->name, v->nameLen);",
        "\t\t\t\t\tsrc.len = (socklen_t)v->nameLen;",
        "\t\t\t\t\tsrc.socktype = SOCK_DGRAM;",
        "\t\t\t\t\taddr_unmap_inet6_v4mapped((struct sockaddr *)&src.addr, &src.len);",
        "\t\t\t\t\tconst uint64_t switch_rx_p1 = switch_rx_now_ns();",
        "\t\t\t\t\tconst int ar = agent_conn_recv(agent, buffer, (size_t)pktLen, &src);",
        "\t\t\t\t\tconst uint64_t switch_rx_p2 = switch_rx_now_ns();",
        "\t\t\t\t\tif (ar != 0) {",
        "\t\t\t\t\t\tSWITCH_RX_EV(4 /* PACKET */, switch_rx_p2, amortizedNs, switch_rx_p2 - switch_rx_p1,",
        "\t\t\t\t\t\t\t(uint64_t)pktLen);",
        "\t\t\t\t\t\tJLOG_WARN(\"Agent receive failed\");",
        "\t\t\t\t\t\tconn_impl->state = CONN_STATE_FINISHED;",
        "\t\t\t\t\t\tbreakBatch = 1;",
        "\t\t\t\t\t\tbreak;",
        "\t\t\t\t\t}",
        "\t\t\t\t\tSWITCH_RX_EV(4 /* PACKET */, switch_rx_p2, amortizedNs, switch_rx_p2 - switch_rx_p1,",
        "\t\t\t\t\t\t(uint64_t)pktLen);",
        "\t\t\t\t\tswitch_rx_packets++;",
        "\t\t\t\t}",
        "\t\t\t\tret = 1;",
        "\t\t\t\tif (breakBatch) {",
        "\t\t\t\t\tbreak;",
        "\t\t\t\t}",
        "\t\t\t\tif (left <= 0) {",
        "\t\t\t\t\tbatchHitCap = (n == (int)want) ? 1 : 0;",
        "\t\t\t\t\tbreak;",
        "\t\t\t\t}",
        "\t\t\t}",
        "\t\t\tif (conn_impl->switch_rx_mmsg && runLegacy == 0) {",
        "\t\t\t\tif (switch_rx_packets == 0) {",
        "\t\t\t\t\tconn_impl->switch_rx_empty_rounds++;",
        "\t\t\t\t\tif (conn_impl->switch_rx_empty_rounds >= 64) {",
        "\t\t\t\t\t\t// POLLIN fired 64 consecutive rounds with zero packets delivered",
        "\t\t\t\t\t\t// by MMSG: never strand WaitingFirstFrame on a stuck MMSG path.",
        "\t\t\t\t\t\tJLOG_WARN(\"SWITCH-RX-MMSG32 no-delivery watchdog triggered on POLLIN (rounds=%d)\",",
        "\t\t\t\t\t\t\tconn_impl->switch_rx_empty_rounds);",
        "\t\t\t\t\t\tswitch_rx_mmsg_disable(conn_impl, 5, conn_impl->switch_rx_empty_rounds);",
        "\t\t\t\t\t\tret = -SEAGAIN;",
        "\t\t\t\t\t\trunLegacy = 1;",
        "\t\t\t\t\t}",
        "\t\t\t\t} else {",
        "\t\t\t\t\tconn_impl->switch_rx_empty_rounds = 0;",
        "\t\t\t\t}",
        "\t\t\t}",
        "\t\t}",
        "\t\tif (runLegacy) {",
        "#endif",
        "\t\twhile (left--) {",
        "#if defined(__SWITCH__)",
        "\t\t\tuint64_t switch_rx_t0 = switch_rx_now_ns();",
        "#endif",
        "\t\t\tif ((ret = conn_poll_recv_udp(conn_impl->udp_sock, buffer, BUFFER_SIZE,",
        "\t\t\t\t\t\t\t&src)) <= 0) {",
        "#if defined(__SWITCH__)",
        "\t\t\t\tuint64_t switch_rx_t1 = switch_rx_now_ns();",
        "\t\t\t\tSWITCH_RX_EV(4 /* PACKET */, switch_rx_t1, switch_rx_t1 - switch_rx_t0, 0,",
        "\t\t\t\t\t\t\t (uint64_t)(int64_t)ret);",
        "#endif",
        "\t\t\t\tbreak;",
        "\t\t\t}",
        "#if defined(__SWITCH__)",
        "\t\t\tuint64_t switch_rx_t1 = switch_rx_now_ns();",
        "#endif",
        "",
        "\t\t\tif (agent_conn_recv(agent, buffer, (size_t)ret, &src) != 0) {",
        "#if defined(__SWITCH__)",
        "\t\t\t\tuint64_t switch_rx_t2 = switch_rx_now_ns();",
        "\t\t\t\tSWITCH_RX_EV(4 /* PACKET */, switch_rx_t2, switch_rx_t1 - switch_rx_t0,",
        "\t\t\t\t\t\t\t switch_rx_t2 - switch_rx_t1, (uint64_t)ret);",
        "#endif",
        "\t\t\t\tJLOG_WARN(\"Agent receive failed\");",
        "\t\t\t\tconn_impl->state = CONN_STATE_FINISHED;",
        "\t\t\t\tbreak;",
        "\t\t\t}",
        "#if defined(__SWITCH__)",
        "\t\t\tuint64_t switch_rx_t2 = switch_rx_now_ns();",
        "\t\t\tSWITCH_RX_EV(4 /* PACKET */, switch_rx_t2, switch_rx_t1 - switch_rx_t0,",
        "\t\t\t\t\t switch_rx_t2 - switch_rx_t1, (uint64_t)ret);",
        "\t\t\tswitch_rx_packets++;",
        "#endif",
        "\t\t}",
        "#if defined(__SWITCH__)",
        "\t\t\tbatchHitCap = (left < 0 && switch_rx_packets == 1000 && ret > 0) ? 1 : 0;",
        "\t\t}",
        "",
        "\t\tSWITCH_RX_EV(5 /* BATCH_END */, switch_rx_now_ns(), switch_rx_packets,",
        "\t\t\t\t (uint64_t)batchHitCap, (uint64_t)(int64_t)ret);",
        "#endif",
        "",
        "\t\tif (conn_impl->state == CONN_STATE_FINISHED)",
        "\t\t\treturn;",
        "",
        "\t\tif (ret > 0) {",
        "\t\t\t// There are more datagrams but we need to give other sockets a turn",
        "\t\t\tJLOG_VERBOSE(\"Fairness limit reached, will continue on next poll\");",
        "\t\t} else if (ret == -SEAGAIN || ret == -SEWOULDBLOCK) {",
        "\t\t\tJLOG_VERBOSE(\"No more datagrams to receive\");",
        "\t\t} else {",
        "\t\t\tagent_conn_fail(agent);",
        "\t\t\tconn_impl->state = CONN_STATE_FINISHED;",
        "\t\t\treturn;",
        "\t\t}",
        "",
        "\t\tif (agent_conn_update(agent, &conn_impl->next_timestamp) != 0) {",
        "\t\t\tJLOG_WARN(\"Agent update failed\");",
        "\t\t\tconn_impl->state = CONN_STATE_FINISHED;",
        "\t\t\treturn;",
        "\t\t}",
        "",
        "\t} else if (conn_impl->next_timestamp <= current_timestamp()) {",
        "\t\tif (agent_conn_update(agent, &conn_impl->next_timestamp) != 0) {",
        "\t\t\tJLOG_WARN(\"Agent update failed\");",
        "\t\t\tconn_impl->state = CONN_STATE_FINISHED;",
        "\t\t\treturn;",
        "\t\t}",
        "\t}",
        "",
        "}",
        "",
    ]
    new_block = helper_c + "\n".join(new_fn_lines)
    write_text(conn_poll, process_text[:start] + new_block + process_text[end:])
    print("[ok]   libjuice conn_poll.c MMSG32 NO-STALL v3 receive loop")

def patch_libjuice_rx_fair_cap(juice_dir: Path) -> None:
    """Bound per-round UDP receive work and make single-packet recvfrom the default (9011).

    Applied after patch_libjuice_rx_mmsg on the already-patched conn_poll.c.
    1. Single-packet recvfrom is the default receive mode (switch_rx_mmsg=0);
       MMSG32 is opt-in via sdmc:/switch/levelup-nx/rx-mmsg.flag, while
       rx-single.flag keeps forcing legacy mode for backwards compatibility.
    2. The conn_poll_process_udp fairness cap drops from 1000 to 128 packets
       (sentinel SWITCH-RX-FAIRCAPP) so one round cannot hold registry->mutex
       for hundreds of milliseconds at 1020 MHz. sdmc:/switch/levelup-nx/rx-cap1000.flag
       restores 1000 for same-binary A/B.
    3. batchHitCap telemetry compares against the configured cap.
    """
    conn_poll = juice_dir / "src/conn_poll.c"
    text = read_text(conn_poll)
    sentinel = "SWITCH-RX-FAIRCAPP"
    if sentinel in text:
        print("[skip] libjuice conn_poll.c RX fair cap: already patched")
        return
    if "SWITCH-RX-MMSG32-NO-STALL" not in text:
        raise RuntimeError("[FAIL] patch_libjuice_rx_fair_cap requires patch_libjuice_rx_mmsg first")

    struct_old = (
        "\tint switch_rx_first_logged;    // one-shot first-batch log guard per socket\n"
        "#endif\n"
        "} conn_impl_t;"
    )
    struct_new = (
        "\tint switch_rx_first_logged;    // one-shot first-batch log guard per socket\n"
        "\tint switch_rx_fair_cap;        // SWITCH-RX-FAIRCAPP per-round UDP recv cap (128; 1000 via rx-cap1000.flag)\n"
        "#endif\n"
        "} conn_impl_t;"
    )
    if struct_old not in text:
        raise RuntimeError("[FAIL] libjuice conn_poll.c fair-cap struct anchor not found")
    text = text.replace(struct_old, struct_new, 1)

    init_old = (
        "\t\tint wantMmsg = hosversionAtLeast(7, 0, 0) ? 1 : 0;\n"
        "\t\tFILE *flagFile = fopen(\"sdmc:/switch/levelup-nx/rx-single.flag\", \"rb\");\n"
        "\t\tif (flagFile) {\n"
        "\t\t\tfclose(flagFile);\n"
        "\t\t\twantMmsg = 0;\n"
        "\t\t}\n"
    )
    init_new = (
        "\t\t// SWITCH-RX-FAIRCAPP: single-packet recvfrom is the default; MMSG32 is opt-in.\n"
        "\t\tint wantMmsg = 0;\n"
        "\t\tFILE *flagFile = fopen(\"sdmc:/switch/levelup-nx/rx-mmsg.flag\", \"rb\");\n"
        "\t\tif (flagFile) {\n"
        "\t\t\tfclose(flagFile);\n"
        "\t\t\twantMmsg = hosversionAtLeast(7, 0, 0) ? 1 : 0;\n"
        "\t\t}\n"
        "\t\tFILE *singleFlag = fopen(\"sdmc:/switch/levelup-nx/rx-single.flag\", \"rb\");\n"
        "\t\tif (singleFlag) {\n"
        "\t\t\tfclose(singleFlag);\n"
        "\t\t\twantMmsg = 0;\n"
        "\t\t}\n"
        "\t\tint fairCap = 128;\n"
        "\t\tFILE *capFlag = fopen(\"sdmc:/switch/levelup-nx/rx-cap1000.flag\", \"rb\");\n"
        "\t\tif (capFlag) {\n"
        "\t\t\tfclose(capFlag);\n"
        "\t\t\tfairCap = 1000;\n"
        "\t\t}\n"
        "\t\tconn_impl->switch_rx_fair_cap = fairCap;\n"
    )
    if init_old not in text:
        raise RuntimeError("[FAIL] libjuice conn_poll.c fair-cap init anchor not found")
    text = text.replace(init_old, init_new, 1)

    log_old = (
        "\t\tJLOG_INFO(\"SWITCH-RX-MMSG32 init enabled=%d wireBytes=%u flag=rx-single.flag ver=3\",\n"
        "\t\t\tconn_impl->switch_rx_mmsg, (unsigned)RX_MMSG_WIRE_SIZE);\n"
    )
    log_new = (
        "\t\tJLOG_INFO(\"SWITCH-RX-MMSG32 init enabled=%d wireBytes=%u flag=rx-mmsg.flag ver=3\",\n"
        "\t\t\tconn_impl->switch_rx_mmsg, (unsigned)RX_MMSG_WIRE_SIZE);\n"
        "\t\tJLOG_INFO(\"SWITCH-RX-FAIRCAPP init cap=%d flag=rx-cap1000.flag\", fairCap);\n"
    )
    if log_old not in text:
        raise RuntimeError("[FAIL] libjuice conn_poll.c fair-cap log anchor not found")
    text = text.replace(log_old, log_new, 1)

    left_old = (
        "\t\tint ret = 0;\n"
        "\t\tint left = 1000; // limit for fairness between sockets\n"
        "#if defined(__SWITCH__)\n"
        "\t\tuint64_t switch_rx_batch_ns = switch_rx_now_ns();\n"
    )
    left_new = (
        "\t\tint ret = 0;\n"
        "\t\tint left = 1000; // limit for fairness between sockets\n"
        "#if defined(__SWITCH__)\n"
        "\t\t// SWITCH-RX-FAIRCAPP: bound one poll round's hold on registry->mutex.\n"
        "\t\tleft = (conn_impl->switch_rx_fair_cap > 0) ? conn_impl->switch_rx_fair_cap : 128;\n"
        "\t\tuint64_t switch_rx_batch_ns = switch_rx_now_ns();\n"
    )
    if left_old not in text:
        raise RuntimeError("[FAIL] libjuice conn_poll.c fair-cap left anchor not found")
    text = text.replace(left_old, left_new, 1)

    hit_old = "\t\t\tbatchHitCap = (left < 0 && switch_rx_packets == 1000 && ret > 0) ? 1 : 0;"
    hit_new = (
        "\t\t\tbatchHitCap = (left < 0 && switch_rx_packets == "
        "(uint64_t)(conn_impl->switch_rx_fair_cap > 0 ? conn_impl->switch_rx_fair_cap : 128) && ret > 0) ? 1 : 0;"
    )
    if hit_old not in text:
        raise RuntimeError("[FAIL] libjuice conn_poll.c fair-cap batchHitCap anchor not found")
    text = text.replace(hit_old, hit_new, 1)

    write_text(conn_poll, text)
    print("[ok]   libjuice conn_poll.c RX fair cap (default cap=128, recvfrom default, rx-cap1000/rx-mmsg flags)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mbedtls-dir", required=True, type=Path)
    parser.add_argument("--libdatachannel-dir", required=True, type=Path)
    args = parser.parse_args()

    patch_mbedtls(args.mbedtls_dir)
    patch_libdatachannel(args.libdatachannel_dir)
    patch_libjuice(args.libdatachannel_dir / "deps/libjuice")
    patch_libjuice_rx_probe(args.libdatachannel_dir / "deps/libjuice")
    patch_libjuice_rx_sched(args.libdatachannel_dir / "deps/libjuice")
    patch_libjuice_rx_mmsg(args.libdatachannel_dir / "deps/libjuice")
    patch_libjuice_rx_fair_cap(args.libdatachannel_dir / "deps/libjuice")
    patch_libsrtp(args.libdatachannel_dir / "deps/libsrtp")
    patch_usrsctp(args.libdatachannel_dir / "deps/usrsctp")
    print("All Switch 1 WebRTC dependency patches applied cleanly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
