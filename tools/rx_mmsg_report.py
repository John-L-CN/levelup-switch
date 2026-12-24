#!/usr/bin/env python3
"""Per-window report for 9005-9007+ receive diagnostics (RX/RX2/RX3/RX4/RTC/Perf).

Complements tools/rx_report.py (which preserves the 9002 CSV schema) with the
fields needed to judge MMSG32 batching, RR/REMB gating, BSD wall-time stalls and
AV render-queue drops. Handles Switch logs whose ANSI colour codes sit directly
between the timestamp and [INFO] with no intervening space.

Usage:
    python tools/rx_mmsg_report.py levelup.log --csv windows.csv --summary
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
LINE_RE = re.compile(r"^(\d{1,2}:\d{2}:\d{2}\.\d{3})\s*\[(?:INFO|WARNING)\]\s*(.*)$")
KV_RE = re.compile(r"([A-Za-z0-9_]+)=([^\s]+)")
NUM_RE = re.compile(r"-?\d+")


def ts_ms(hms: str) -> int:
    h, m, rest = hms.split(":")
    s, ms = rest.split(".")
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)


def kv(line: str) -> dict[str, str]:
    return dict(KV_RE.findall(line))


def num(value: str | None, default: int = 0) -> int:
    if not value:
        return default
    m = NUM_RE.search(value)
    return int(m.group(0)) if m else default


def avg4(field: str | None) -> float:
    if not field:
        return 0.0
    parts = field.split("/")
    if len(parts) < 4:
        return 0.0
    return float(parts[3])


def dist_count(field: str | None) -> int:
    return int(field.split("/")[0]) if field else 0


def parse_lines(lines) -> list[dict]:
    windows: list[dict] = []
    cur: dict | None = None
    init_modes: list[int] = []
    first_broken: str | None = None
    prev_rtc_t = prev_rr = prev_lost = prev_nack = None
    prev_perf_t = prev_drop = prev_pskip = None

    for raw in lines:
        clean = ANSI_RE.sub("", raw.rstrip("\r\n"))
        m = LINE_RE.match(clean)
        if not m:
            continue
        stamp, body = m.group(1), m.group(2)
        tms = ts_ms(stamp)
        if "SWITCH-RX-MMSG32 init enabled=" in body:
            init_modes.append(num(kv(body).get("enabled")))
        if first_broken is None and "reference broken" in body:
            first_broken = stamp
        if body.startswith("[RX] cpu/gpu/emcMHz="):
            cur = {"end": stamp, "end_ms": tms, "rx": body, "lines": {}}
            windows.append(cur)
            continue
        if cur is None:
            continue
        tag = body.split(" ", 1)[0]
        if body.startswith("[RX2] ") or body.startswith("[RX3] ") or body.startswith("[RX4] "):
            cur["lines"][tag] = body
        elif body.startswith("[RTC] alive"):
            cur["lines"]["rtc"] = body
            rtc = kv(body)
            rt = num(rtc.get("t"))
            rr = num(rtc.get("rr"))
            lost = num(rtc.get("lost"))
            nack = num(rtc.get("nack"))
            if prev_rtc_t is not None and rt > prev_rtc_t and rr >= prev_rr:
                cur["rr_per_s"] = round((rr - prev_rr) * 1000.0 / (rt - prev_rtc_t), 3)
                cur["rtc_dt_ms"] = rt - prev_rtc_t
            if prev_lost is not None and lost >= prev_lost:
                cur["lost_delta"] = lost - prev_lost
            elif prev_lost is not None:
                cur["lost_delta"] = -1  # counter rollback flag
            if prev_nack is not None and nack >= prev_nack:
                cur["nack_delta"] = nack - prev_nack
            prev_rtc_t, prev_rr, prev_lost, prev_nack = rt, rr, lost, nack
        elif body.startswith("[Perf] ") and "avq(" in body:
            md = re.search(r"drop=(\d+).*?pskip=(\d+)", body)
            mf = re.search(r"fps=(\d+)", body)
            if md and mf:
                drop, pskip = int(md.group(1)), int(md.group(2))
                cur["perf_fps_est"] = int(mf.group(1))
                if prev_perf_t is not None and tms > prev_perf_t and drop >= prev_drop:
                    ds = (tms - prev_perf_t) / 1000.0
                    cur["avq_drop_per_s"] = round((drop - prev_drop) / ds, 3)
                    cur["avq_pskip_per_s"] = round((pskip - prev_pskip) / ds, 3)
                prev_perf_t, prev_drop, prev_pskip = tms, drop, pskip

    out = []
    prev_end = None
    for i, w in enumerate(windows):
        L = w["lines"]
        rx = kv(w["rx"])
        rx2 = kv(L.get("[RX2]", ""))
        rx3 = kv(L.get("[RX3]", ""))
        rx4 = kv(L.get("[RX4]", ""))
        dt_s = (w["end_ms"] - prev_end) / 1000.0 if prev_end is not None and w["end_ms"] > prev_end else 0.0
        prev_end = w["end_ms"]
        media_bytes = num(rx2.get("mediaBytes"))
        dec_n = dist_count(rx.get("decode"))
        row = {
            "i": i,
            "end": w["end"],
            "dur_s": round(dt_s, 3),
            "media_mbps": round(media_bytes * 8.0 / 1e6 / dt_s, 3) if dt_s else 0.0,
            "rr_per_s": w.get("rr_per_s", ""),
            "lost_delta": w.get("lost_delta", ""),
            "nack_delta": w.get("nack_delta", ""),
            "media_pkts": num(rx2.get("mediaPkts")),
            "eagain_rx2": num(rx2.get("eagain")),
            "cap_hits": num(rx2.get("capHits")),
            "batches": num(rx2.get("batches")),
            "poll_rounds": num(rx2.get("pollRounds")),
            "recv_avg_us": round(avg4(rx3.get("recvUs")), 1),
            "round_busy_avg_us": round(avg4(rx3.get("roundBusyUs")), 1),
            "pkt_gap_avg_us": round(avg4(rx3.get("pktGapUs")), 1),
            "mmsg_mode": rx4.get("mmsgMode", ""),
            "mmsg_ipc_avg_us": round(avg4(rx4.get("mmsgIpcUs")), 1),
            "mmsg_pkts_per_ipc_avg": round(avg4(rx4.get("mmsgPktsPerIpc")), 2),
            "empty_ipc_avg_us": round(avg4(rx4.get("emptyIpcUs")), 1),
            "empty_ipc_count": dist_count(rx4.get("emptyIpcUs")),
            "mmsg_other_err": num(rx4.get("otherErr")),
            "mmsg_last_errno": num(rx4.get("lastErrno")),
            "decode_n": dec_n,
            "decode_fps": round(dec_n / dt_s, 2) if dt_s else 0.0,
            "perf_fps_est": w.get("perf_fps_est", ""),
            "avq_drop_per_s": w.get("avq_drop_per_s", ""),
            "avq_pskip_per_s": w.get("avq_pskip_per_s", ""),
        }
        out.append(row)
    meta = {"mmsg_init_modes": init_modes, "first_reference_broken": first_broken}
    return out, meta


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("log", type=Path)
    ap.add_argument("--csv", type=Path)
    ap.add_argument("--summary", action="store_true")
    args = ap.parse_args()

    rows, meta = parse_lines(args.log.read_text(encoding="utf-8", errors="replace").splitlines())
    if args.csv:
        fields = list(rows[0].keys()) if rows else []
        with args.csv.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
    print(f"windows={len(rows)} mmsg_init_modes={meta['mmsg_init_modes']} first_reference_broken={meta['first_reference_broken']}")
    cols = ["end", "media_mbps", "rr_per_s", "lost_delta", "cap_hits", "batches",
            "recv_avg_us", "mmsg_ipc_avg_us", "mmsg_pkts_per_ipc_avg", "round_busy_avg_us",
            "decode_fps", "avq_drop_per_s"]
    print("\t".join(cols))
    for r in rows:
        print("\t".join(str(r[c]) for c in cols))
    return 0


if __name__ == "__main__":
    sys.exit(main())
