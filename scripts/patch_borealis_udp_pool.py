#!/usr/bin/env python3
"""Idempotent Switch UDP socket pool enlargement for Borealis switch_wrapper.c.

Ports the large-UDP-pool socket initialization used by upstream Moonlight-Switch:
  Source: https://github.com/XITRIX/borealis
  File:   library/lib/platforms/switch/switch_wrapper.c
  Commit: f1d672b9d9bb644feddd230ce4313abfd8f49484 (pinned by XITRIX/Moonlight-Switch 5a53717)
  License: Apache License, Version 2.0 (original copyright natinusala, WerWolv, p-sam
           preserved in switch_wrapper.c's existing header; this adaptation adds
           an SD A/B opt-out flag and status accessors).

Upstream's userAppInit sets udp_rx_buf_size to 1 MiB -> 512 KiB -> 256 KiB and runs
udpProbe (4 real UDP sockets with SO_RCVBUF + loopback check) before keeping a size,
falling back to the libnx default (0xA500 = 42,240 B) if none work. Our LevelUp Borealis
pin (ecd896f0) only set num_bsd_sessions/sb_efficiency, leaving udp_rx_buf_size at 0xA500.

A/B opt-out without rebuilding: create empty file
    sdmc:/switch/levelup-nx/udp-pool-default.flag
before launching to force the default udp_rx_buf_size pool (mode=-1 in the boot log).
libnx __appInit runs fsdevMountSdmc() before userAppInit(), so reading sdmc: here is safe.

Usage: python3 patch_borealis_udp_pool.py <path to switch_wrapper.c>
Returns non-zero if the expected switch_wrapper.c anchors are missing so CMake fails
loudly instead of silently producing a binary without the configured pool.
"""

from __future__ import annotations

import sys

SENTINEL = "LEVELUP_UDP_LARGE_POOL"

INC_ANCHOR = "#include <stdio.h>\n#include <switch.h>\n#include <unistd.h>\n"

HELPER_C = INC_ANCHOR + """
// SWITCH-UDP-LARGE-POOL / LEVELUP_UDP_LARGE_POOL
// Adapted from XITRIX/borealis switch_wrapper.c (Apache License, Version 2.0),
// commit f1d672b9d9bb644feddd230ce4313abfd8f49484. Modifications: SD opt-out flag
// udp-pool-default.flag and status getters for levelup.log diagnostics.
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <poll.h>
#include <sys/socket.h>

#define UDP_PROBE_SOCKETS 4
#define UDP_PROBE_WAIT_MS 100

static const u32 levelup_udp_rx_buf_sizes[] = { 1 << 20, 512 << 10, 256 << 10 };
static u32 g_levelup_udp_pool_size = 0;
static int g_levelup_udp_pool_mode = 0;
static int g_levelup_udp_pool_error = 0;

u32 levelup_udp_pool_size(void) { return g_levelup_udp_pool_size; }
int levelup_udp_pool_mode(void) { return g_levelup_udp_pool_mode; }
int levelup_udp_pool_error(void) { return g_levelup_udp_pool_error; }

static int levelup_udpLoopback(int fd)
{
    struct sockaddr_in local;
    socklen_t length = sizeof(local);
    if (getsockname(fd, (struct sockaddr*)&local, &length) != 0)
        return errno;
    local.sin_addr.s_addr = htonl(INADDR_LOOPBACK);

    unsigned char byte = 0x5a;
    if (sendto(fd, &byte, 1, 0, (const struct sockaddr*)&local, sizeof(local)) != 1)
        return errno == ENETUNREACH || errno == EHOSTUNREACH || errno == EADDRNOTAVAIL ? 0 : errno;

    struct pollfd ready = { .fd = fd, .events = POLLIN };
    if (poll(&ready, 1, UDP_PROBE_WAIT_MS) != 1)
        return ETIMEDOUT;
    return recv(fd, &byte, 1, 0) == 1 ? 0 : errno;
}

static int levelup_udpProbe(int size)
{
    int fds[UDP_PROBE_SOCKETS];
    int count = 0;
    int error = 0;
    errno = 0;
    while (count < UDP_PROBE_SOCKETS && error == 0)
    {
        int fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
        if (fd < 0)
        {
            error = errno;
            break;
        }
        fds[count++] = fd;

        struct sockaddr_in local = { .sin_len = sizeof(local), .sin_family = AF_INET };
        if (setsockopt(fd, SOL_SOCKET, SO_RCVBUF, &size, sizeof(size)) != 0
            || bind(fd, (const struct sockaddr*)&local, sizeof(local)) != 0)
            error = errno;
    }
    if (error == 0)
        error = levelup_udpLoopback(fds[0]);
    while (count > 0)
        close(fds[--count]);
    return error;
}

static void levelup_socketInitializeLargeUdp(SocketInitConfig cfg)
{
    FILE *flagFile = fopen("sdmc:/switch/levelup-nx/udp-pool-default.flag", "rb");
    if (flagFile != NULL)
    {
        fclose(flagFile);
        cfg.udp_rx_buf_size = socketGetDefaultInitConfig()->udp_rx_buf_size;
        socketInitialize(&cfg);
        g_levelup_udp_pool_size = cfg.udp_rx_buf_size;
        g_levelup_udp_pool_mode = -1;
        g_levelup_udp_pool_error = 0;
        printf("UDP receive buffer %u: forced default by flag\\n", (unsigned)cfg.udp_rx_buf_size);
        return;
    }

    for (size_t i = 0; i < sizeof(levelup_udp_rx_buf_sizes) / sizeof(levelup_udp_rx_buf_sizes[0]); i++)
    {
        cfg.udp_rx_buf_size = levelup_udp_rx_buf_sizes[i];
        Result rc = socketInitialize(&cfg);
        if (R_FAILED(rc))
        {
            g_levelup_udp_pool_error = (int)rc;
            printf("UDP receive buffer %u: rc=0x%x\\n", (unsigned)cfg.udp_rx_buf_size, (unsigned)rc);
            continue;
        }
        int error = levelup_udpProbe((int)cfg.udp_rx_buf_size);
        if (error == 0)
        {
            g_levelup_udp_pool_size = cfg.udp_rx_buf_size;
            g_levelup_udp_pool_mode = (int)i + 1;
            g_levelup_udp_pool_error = 0;
            printf("UDP receive buffer %u: ok\\n", (unsigned)cfg.udp_rx_buf_size);
            return;
        }
        g_levelup_udp_pool_error = error;
        printf("UDP receive buffer %u: errno=%d\\n", (unsigned)cfg.udp_rx_buf_size, error);
        socketExit();
    }
    cfg.udp_rx_buf_size = socketGetDefaultInitConfig()->udp_rx_buf_size;
    socketInitialize(&cfg);
    g_levelup_udp_pool_size = cfg.udp_rx_buf_size;
    g_levelup_udp_pool_mode = 0;
}
"""

USER_ANCHOR = (
    "        cfg.num_bsd_sessions = 12; // default is 3\n"
    "        cfg.sb_efficiency    = 8; // default is 4\n"
    "        socketInitialize(&cfg);\n"
)
USER_NEW = (
    "        cfg.num_bsd_sessions = 12; // default is 3\n"
    "        cfg.sb_efficiency    = 8; // default is 4\n"
    "        // LEVELUP_UDP_LARGE_POOL: upstream 1 MiB/512 KiB/256 KiB UDP pool with probe\n"
    "        levelup_socketInitializeLargeUdp(cfg);\n"
)


def patch_text(text: str) -> tuple[str, str]:
    """Return (new_text, status), raising ValueError on missing anchors."""
    if SENTINEL in text:
        return text, "already patched"
    if INC_ANCHOR not in text:
        raise ValueError("include anchor not found in switch_wrapper.c")
    if USER_ANCHOR not in text:
        raise ValueError("userAppInit socketInitialize anchor not found")
    out = text.replace(INC_ANCHOR, HELPER_C, 1).replace(USER_ANCHOR, USER_NEW, 1)
    if SENTINEL not in out or "levelup_socketInitializeLargeUdp(cfg);" not in out:
        raise ValueError("post-check failed")
    return out, "patched"


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: patch_borealis_udp_pool.py <switch_wrapper.c>")
        return 2
    path = sys.argv[1]
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            raw = handle.read()
    except OSError as exc:
        print(f"error reading {path}: {exc}")
        return 2

    is_crlf = "\r\n" in raw
    norm = raw.replace("\r\n", "\n")
    try:
        patched, status = patch_text(norm)
    except ValueError as exc:
        print(f"error patching {path}: {exc}")
        return 1

    if patched != norm:
        out = patched.replace("\n", "\r\n") if is_crlf else patched
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(out)
    print(f"{status} ({'crlf' if is_crlf else 'lf'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
