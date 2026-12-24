#!/usr/bin/env python3
"""Offline checks for tools/rx_report.py using synthetic console lines."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rx_report  # noqa: E402


def rx_line(t_ms, cpu, kbps_udp_n=100, empty=0):
    return (
        f"10:{t_ms // 60000:02d}:{(t_ms % 60000) // 1000:02d}.{t_ms % 1000:03d} [RX] "
        f"cpu/gpu/emcMHz={cpu}/307/1331 n/p95us/p99us "
        f"udp={kbps_udp_n}/512/4096 srtp=100/32/32 videoCb=100/64/256 "
        f"decode=60/16384/16384 decodeQ=60/512/8192 maxGapUs(udp/video)=12000/13000 "
        f"reorderPeak=0 repeatedNack=0 recoveryMaxMs=0 empty={empty} recvErr=0 srtpErr=0"
    )


def rtc_line(t_ms, kbps, lost, nack, rr, pli):
    return (
        f"10:00:{t_ms // 1000:02d}.{t_ms % 1000:03d} [RTC] alive t=5000ms ice=1 ctl=1 "
        f"rtt=20ms echo=5 dcRecv=15 rtp=5000 kbps={kbps} lost={lost} rr={rr} remb={rr} "
        f"pli={pli} nack={nack} sig=1 rec=0 frame=0"
    )


class RxReportTest(unittest.TestCase):
    def test_sessions_phases_rollback_and_missing_rtc(self):
        lines = [
            "09:59:50.000 \x1b[0;34m[INFO]\x1b[0m [BOOT] 1. main start: hos=0x170600",
            "10:00:00.000 [Perf] first frame after apply 100ms",
        ]
        # 30s warmup, then default 1020 for 2 windows, 1581 for 2 windows.
        for sec in range(5, 31, 5):
            lines.append(rx_line(sec * 1000, 1020, empty=sec))
            lines.append(rtc_line(sec * 1000, 25000, sec * 10, sec * 100, sec, sec // 5))
        lines.append(rx_line(36_000, 1581))
        lines.append(rtc_line(36_000, 29000, 0, 0, 40, 8))
        sessions = rx_report.parse_lines(lines)
        self.assertEqual(len(sessions), 1)
        windows, notes = rx_report.build_windows(sessions[0])
        self.assertEqual(len(windows), 7)
        self.assertEqual([w["phase"] for w in windows],
                         ["warmup", "warmup", "warmup", "warmup", "warmup", "warmup", "transition"])
        self.assertEqual(windows[-1]["cpu"], 1581)
        self.assertEqual(windows[-1]["udp_n"], 100)
        self.assertEqual(windows[-1]["udp_p95_upper_us"], 512)

        # A second BOOT resets the session; a missing RTC line is reported.
        lines2 = [
            "10:00:00.000 [BOOT] 1. main start: hos=0x170600",
            rx_line(0, 1020),
            "10:01:00.000 [BOOT] 1. main start: hos=0x170600",
            rx_line(60_000, 1020),
        ]
        s2 = rx_report.parse_lines(lines2)
        self.assertEqual(len(s2), 2)
        w2, n2 = rx_report.build_windows(s2[1])
        self.assertEqual(len(w2), 1)
        self.assertEqual(w2[0]["rtt_ms"], -1)
        self.assertIn("no rtc sample", w2[0]["notes"])
        self.assertTrue(any("no rtc sample" in n for n in n2))

    def test_rollback_is_flagged(self):
        lines = [
            "10:00:00.000 [BOOT] 1. main start: hos=0x170600",
            "10:00:00.100 [Perf] first frame after apply 100ms",
            "10:00:31.000 [RX] cpu/gpu/emcMHz=1020/307/1331 n/p95us/p99us udp=1/1/1 srtp=1/1/1 videoCb=1/1/1 decode=1/1/1 decodeQ=1/1/1 maxGapUs(udp/video)=1/1 reorderPeak=0 repeatedNack=0 recoveryMaxMs=0 empty=0 recvErr=0 srtpErr=0",
            "10:00:31.010 [RTC] alive t=100ms ice=1 ctl=1 rtt=10ms echo=1 dcRecv=1 rtp=100 kbps=1000 lost=5 rr=10 remb=10 pli=1 nack=100 sig=1 rec=0 frame=0",
            "10:00:36.000 [RX] cpu/gpu/emcMHz=1020/307/1331 n/p95us/p99us udp=1/1/1 srtp=1/1/1 videoCb=1/1/1 decode=1/1/1 decodeQ=1/1/1 maxGapUs(udp/video)=1/1 reorderPeak=0 repeatedNack=0 recoveryMaxMs=0 empty=0 recvErr=0 srtpErr=0",
            "10:00:36.010 [RTC] alive t=5100ms ice=1 ctl=1 rtt=10ms echo=1 dcRecv=1 rtp=10 kbps=1000 lost=6 rr=2 remb=2 pli=2 nack=3 sig=1 rec=0 frame=0",
        ]
        sessions = rx_report.parse_lines(lines)
        windows, _ = rx_report.build_windows(sessions[0])
        self.assertIn("rollback", windows[1]["notes"])
        self.assertEqual(windows[1]["nack_delta"], 3)


if __name__ == "__main__":
    unittest.main()
