#!/usr/bin/env python3
"""Tests for scripts/patch_borealis_udp_pool.py (XITRIX large UDP pool port)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "patch_borealis_udp_pool.py"

FIXTURE = """/*
    Copyright 2019 natinusala
    Copyright 2019 WerWolv
    Copyright 2019 p-sam
*/

#include <stdio.h>
#include <switch.h>
#include <unistd.h>

static int nxlink_sock = -1;

void userAppInit()
{
    printf("userAppInit\\n");
    appletLockExit();

    // Init network
    SocketInitConfig cfg = *(socketGetDefaultInitConfig());
    AppletType at        = appletGetAppletType();
    if (at == AppletType_Application || at == AppletType_SystemApplication)
    {
        cfg.num_bsd_sessions = 12; // default is 3
        cfg.sb_efficiency    = 8; // default is 4
        socketInitialize(&cfg);
    }
}
"""


class BorealisUdpPoolPatchTest(unittest.TestCase):
    def run_script(self, path: Path):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(path)],
            capture_output=True, encoding="utf-8", errors="replace",
        )

    def test_patch_idempotent_and_preserves_license(self):
        with tempfile.TemporaryDirectory(prefix="udp_pool_") as tmp:
            p = Path(tmp) / "switch_wrapper.c"
            p.write_text(FIXTURE, encoding="utf-8", newline="\r\n")
            r1 = self.run_script(p)
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            self.assertIn("patched (crlf)", r1.stdout)
            raw1 = p.read_bytes()
            self.assertIn(b"\r\n", raw1)
            self.assertNotIn(b"\n", raw1.replace(b"\r\n", b""))

            r2 = self.run_script(p)
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            self.assertIn("already patched", r2.stdout)
            self.assertEqual(p.read_bytes(), raw1)

            text = raw1.decode("utf-8")
            self.assertIn("Copyright 2019 natinusala", text)
            self.assertIn("Apache License, Version 2.0", text)
            self.assertIn("f1d672b9d9bb644feddd230ce4313abfd8f49484", text)
            self.assertIn("levelup_socketInitializeLargeUdp(cfg);", text)
            self.assertIn("udp-pool-default.flag", text)
            self.assertIn("{ 1 << 20, 512 << 10, 256 << 10 }", text)
            self.assertIn("UDP_PROBE_SOCKETS 4", text)
            self.assertIn("u32 levelup_udp_pool_size(void)", text)
            self.assertIn("int levelup_udp_pool_mode(void)", text)

    def test_missing_anchor_fails_loudly_without_writing(self):
        with tempfile.TemporaryDirectory(prefix="udp_pool_") as tmp:
            p = Path(tmp) / "switch_wrapper.c"
            bad = FIXTURE.replace("socketInitialize(&cfg);", "socketInitializeOther(&cfg);")
            p.write_text(bad, encoding="utf-8", newline="\n")
            r = self.run_script(p)
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(p.read_text(encoding="utf-8"), bad)


if __name__ == "__main__":
    unittest.main()
