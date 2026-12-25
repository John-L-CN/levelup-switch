#!/usr/bin/env python3
"""Regression tests for the pre-__libc_init_array RX link-wrapper gate (9010).

9009's userAppInit large-UDP-pool probe calls setsockopt(SO_RCVBUF) inside
__appInit, before libnx runs __libc_init_array(). brls::Logger::logOut is a C++
dynamic-init inline static (initialized from stdout in .init_array), so its value
is still NULL during userAppInit. 9009 __wrap_setsockopt called levelup::logInfo
-> brls::Logger::info -> fmt::print(NULL, ...) -> _fwrite_r read [NULL+0xb0] and
Data Aborted (Result 0x4A8, PC _fwrite_r+0x48) on the very first probe socket.
"""

from __future__ import annotations

from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]


def extract_block(text: str, signature: str) -> str:
    start = text.index(signature)
    brace = text.index("{", start)
    depth = 0
    for i in range(brace, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[brace : i + 1]
    raise AssertionError(f"unclosed block for {signature}")


class RxEarlyProbeGateTest(unittest.TestCase):
    def test_gate_is_constinit_no_dynamic_initializer(self):
        header = (REPO_ROOT / "app/src/levelup/rx_profile.hpp").read_text(encoding="utf-8")
        self.assertIn("inline constinit std::atomic<bool> probesReady{false};", header)
        self.assertIn("inline bool probesEnabled()", header)
        self.assertIn("inline void setProbesReady(bool ready)", header)

    def test_all_link_wrappers_and_hook_gate_before_counters_or_logs(self):
        src = (REPO_ROOT / "app/src/levelup/rx_profile.cpp").read_text(encoding="utf-8")

        srtp = extract_block(src, "int __wrap_srtp_unprotect(")
        self.assertLess(srtp.index("probesEnabled()"), srtp.index("__real_srtp_unprotect"))
        self.assertLess(srtp.index("probesEnabled()"), srtp.index("srtp.add"))

        recv = extract_block(src, "ssize_t __wrap_recvfrom(")
        self.assertLess(recv.index("probesEnabled()"), recv.index("__real_recvfrom"))
        self.assertLess(recv.index("probesEnabled()"), recv.index("udpGap.add"))

        so = extract_block(src, "int __wrap_setsockopt(")
        self.assertLess(so.index("__real_setsockopt"), so.index("probesEnabled()"))
        cond_line = next(line for line in so.splitlines() if "probesEnabled()" in line)
        self.assertIn("level == SOL_SOCKET", cond_line)
        self.assertIn("opt == SO_RCVBUF", cond_line)
        self.assertLess(so.index("probesEnabled()"), so.index("levelup::logInfo"))
        self.assertLess(so.index("probesEnabled()"), so.index("std::to_string"))

        hook = extract_block(src, "void switch_rx_probe(")
        self.assertLess(hook.index("probesEnabled()"), hook.index("captureRxThread"))

    def test_main_enables_gate_only_after_logger_output_setup(self):
        main_cpp = (REPO_ROOT / "app/src/main.cpp").read_text(encoding="utf-8")
        self.assertIn('#include "levelup/rx_profile.hpp"', main_cpp)
        enable_pos = main_cpp.index("levelup::rx::setProbesReady(true);")
        self.assertLess(main_cpp.index("brls::Logger::setLogOutput(log);"), enable_pos)
        self.assertLess(enable_pos, main_cpp.index("[BOOT] 1. main start"))


if __name__ == "__main__":
    unittest.main()
