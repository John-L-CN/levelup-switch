#!/usr/bin/env python3
"""Unit tests for tools/rx_mmsg_report.py (ANSI, units, 9005/9007 formats)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rx_mmsg_report as r  # noqa: E402


class RxMmsgReportTest(unittest.TestCase):
    def test_9005_and_9007_formats_with_inline_ansi(self):
        lines = [
            "23:29:00.000\x1b[0;32m[INFO]\x1b[0m [BOOT] 1. main start: hos=0x170600",
            "23:29:00.100\x1b[0;34m[INFO]\x1b[0m [juice] JLOG SWITCH-RX-MMSG32 init enabled=1 wireBytes=139264",
            "23:29:04.900\x1b[0;34m[INFO]\x1b[0m [RX] udp rcvbuf requested=1048576 actual=1048576 setErr=0",
            "23:29:05.000\x1b[0;34m[INFO]\x1b[0m [RX] cpu/gpu/emcMHz=1020/307/1331 n/p95us/p99us udp=10/1024/4096 srtp=10/32/32 videoCb=10/64/256 decode=60/16384/16384 decodeQ=60/32/64 maxGapUs(udp/video)=1000/2000 reorderPeak=0 repeatedNack=0 recoveryMaxMs=0 empty=0 recvErr=0 srtpErr=0",
            "23:29:05.001\x1b[0;34m[INFO]\x1b[0m [RX2] mediaPkts=1000 mediaBytes=1125000 eagain=10 batches=30 capHits=1 pollRounds=31 pollTimeouts=0 fionReadN=5 nackCalls=0 nackSeqs=0 rr=5 remb=4 rxThread=tid=1 prio=38 core=1 mask=0x2",
            "23:29:05.002\x1b[0;34m[INFO]\x1b[0m [RX3] recvUs=1000/1024/4096/200 pollWaitUs=30/8192/16384/5000 roundBusyUs=30/262144/524288/30000 pktsPerBatch=30/32/32/32 pktsPerRound=30/32/32/32 pktGapUs=1000/2000/3000/500 agentRecvUs=1000/32/64/10 trackCbUs=10/64/64/10 lockWaitUs=10/1/1/0 depackUs=10/64/64/8 nackSendUs=0/0/0/0 rrSendUs=5/1024/1024/100 maxUs[lock/agent/track/poll/rb]=1/2/3/4/5",
            "23:29:05.003\x1b[0;34m[INFO]\x1b[0m [RX4] mmsgMode=1 mmsgIpcUs=31/8192/16384/900 mmsgPktsPerIpc=31/32/32/32.25 emptyIpcUs=1/4096/4096/3000 otherErr=0 lastErrno=0",
            "23:29:05.004\x1b[0;34m[INFO]\x1b[0m [RTC] alive t=1000ms ice=1 ctl=1 rtt=20ms echo=1 dcRecv=5 rtp=1000 kbps=18000 lost=10 rr=10 remb=10 pli=0 nack=0 sig=1 rec=0 frame=1",
            "23:29:05.005\x1b[0;34m[INFO]\x1b[0m [Perf] aud(dec=50) avq(sz=2 drop=4 pskip=5 ovf=0 fps=60)",
            # Second window without RX4 (9005-style fallback), 5.1s later.
            "23:29:10.100 [INFO] [RX] cpu/gpu/emcMHz=1020/307/1331 n/p95us/p99us udp=10/1024/4096 srtp=10/32/32 videoCb=10/64/256 decode=305/16384/16384 decodeQ=60/32/64 maxGapUs(udp/video)=1000/2000 reorderPeak=0 repeatedNack=0 recoveryMaxMs=0 empty=0 recvErr=0 srtpErr=0",
            "23:29:10.101 [INFO] [RX2] mediaPkts=15300 mediaBytes=17000000 eagain=50 batches=100 capHits=3 pollRounds=101 pollTimeouts=0 fionReadN=5 nackCalls=0 nackSeqs=0 rr=20 remb=18 rxThread=tid=1 prio=38 core=1 mask=0x2",
            "23:29:10.102 [INFO] [RX3] recvUs=15300/1024/4096/285 pollWaitUs=100/8192/16384/3000 roundBusyUs=100/524288/524288/40000 pktsPerBatch=100/512/1024/150 pktsPerRound=100/512/1024/150 pktGapUs=15300/2048/4096/320 agentRecvUs=15300/16/64/10 trackCbUs=10/64/64/10 lockWaitUs=10/1/1/0 depackUs=10/64/64/8 nackSendUs=0/0/0/0 rrSendUs=20/1024/1024/2000 maxUs[lock/agent/track/poll/rb]=1/2/3/4/5",
            "23:29:10.103 [INFO] [RTC] alive t=6100ms ice=1 ctl=1 rtt=30ms echo=2 dcRecv=6 rtp=16000 kbps=27000 lost=15 rr=30 remb=28 pli=0 nack=0 sig=1 rec=0 frame=1",
            "23:29:10.104 [INFO] [Perf] aud(dec=90) avq(sz=2 drop=8 pskip=9 ovf=0 fps=58)",
            "23:29:11.000 [WARNING] [Video] reference broken (RTP seq gap (1 pkts)): stopping P-frames",
        ]
        rows, meta = r.parse_lines(lines)
        self.assertEqual(len(rows), 2)
        self.assertEqual(meta["mmsg_init_modes"], [1])
        self.assertEqual(meta["first_reference_broken"], "23:29:11.000")
        r0, r1 = rows
        self.assertEqual(r0["mmsg_mode"], "1")
        self.assertEqual(r0["mmsg_ipc_avg_us"], 900.0)
        self.assertEqual(r0["rr_per_s"], "")  # first window has no previous RTC sample
        self.assertEqual(r0["lost_delta"], "")
        self.assertEqual(r1["mmsg_mode"], "")
        self.assertEqual(r1["recv_avg_us"], 285.0)
        self.assertEqual(r1["lost_delta"], 5)
        self.assertAlmostEqual(r1["rr_per_s"], (30 - 10) * 1000.0 / (6100 - 1000), places=3)
        self.assertAlmostEqual(r1["avq_drop_per_s"], 4 / 5.1, places=2)
        # Counter rollback must be flagged rather than reported as negative loss.
        self.assertEqual(r.num("t=123ms"), 123)
        bad_lines = [
            "10:00:05.000 [INFO] [RX] cpu/gpu/emcMHz=1020/307/1331 decode=1/1/1",
            "10:00:05.010 [INFO] [RTC] alive t=1000ms rtt=20ms rr=50 lost=100 nack=0 kbps=1",
            "10:00:10.000 [INFO] [RX] cpu/gpu/emcMHz=1020/307/1331 decode=1/1/1",
            "10:00:10.010 [INFO] [RTC] alive t=6000ms rtt=20ms rr=40 lost=20 nack=0 kbps=1",
        ]
        b_rows, _ = r.parse_lines(bad_lines)
        self.assertEqual(len(b_rows), 2)
        self.assertEqual(b_rows[1]["lost_delta"], -1)
        self.assertEqual(b_rows[1]["rr_per_s"], "")


if __name__ == "__main__":
    unittest.main()
