#!/usr/bin/env python3
"""Turn LevelUp-NX console logs into per-window RX/RTC CSV reports.

The tool understands the [RX] / [RTC] alive / [Perf] lines emitted by the
Switch 1 diagnostic builds (9002 and later), strips ANSI colour codes, splits
the file into sessions at the "[BOOT] 1. main start" marker, detects cumulative
counter rollbacks and missing RTC samples, and labels CPU frequency phases.

Usage:
    python tools/rx_report.py levelup.log --csv windows.csv
    python tools/rx_report.py a.log b.log --summary

The default CSV keeps the 9002 column order first, then appends session,
duration and phase notes so the output can be compared file-to-file with the
handoff's 9002-windows.csv.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
TS_RE = re.compile(r"^(\d{1,2}):(\d{2}):(\d{2})\.(\d{3})")
BOOT_RE = re.compile(r"\[BOOT\] 1\. main start")
FIRST_FRAME_RE = re.compile(r"\[Perf\] first frame")
PERF_RE = re.compile(r"\[Perf\] ")

RX_RE = re.compile(
    r"\[RX\] cpu/gpu/emcMHz=(\d+|\?)/(\d+|\?)/(\d+|\?) "
    r"n/p95us/p99us udp=(\d+)/(\d+)/(\d+) srtp=(\d+)/(\d+)/(\d+) "
    r"videoCb=(\d+)/(\d+)/(\d+) decode=(\d+)/(\d+)/(\d+) "
    r"decodeQ=(\d+)/(\d+)/(\d+) maxGapUs\(udp/video\)=(\d+)/(\d+) "
    r"reorderPeak=(\d+) repeatedNack=(\d+) recoveryMaxMs=(\d+) "
    r"empty=(\d+) recvErr=(\d+) srtpErr=(\d+)"
)
RTC_RE = re.compile(r"\[RTC\] alive (.+)$")
KV_RE = re.compile(r"([A-Za-z0-9_]+)=(-?\d+)")
RX2_RE = re.compile(r"\[RX2\] (.+)$")
RX3_RE = re.compile(r"\[RX3\] (.+)$")
PRE_RE = re.compile(r"\[RX-PRE\] (.+)$")

BASE_COLUMNS = [
    "i", "end", "phase", "cpu", "gpu", "emc", "kbps", "rtt_ms",
    "lost_delta", "nack_delta", "rr_delta", "pli_delta",
    "udp_n", "udp_p95_upper_us", "udp_p99_upper_us",
    "srtp_n", "srtp_p95_upper_us", "srtp_p99_upper_us",
    "videoCb_n", "videoCb_p95_upper_us", "videoCb_p99_upper_us",
    "decode_n", "decode_p95_upper_us", "decode_p99_upper_us",
    "decodeQ_n", "decodeQ_p95_upper_us", "decodeQ_p99_upper_us",
    "udp_gap_us", "video_gap_us", "reorderPeak", "repeatedNack",
    "recoveryMaxMs", "empty", "recvErr", "srtpErr",
]
EXTRA_COLUMNS = ["session", "dur_ms", "notes"]


@dataclass
class Event:
    kind: str
    t_ms: int
    line: str
    data: dict = field(default_factory=dict)


@dataclass
class Session:
    index: int
    events: list[Event] = field(default_factory=list)


def _ms(h: str, m: str, s: str, ms: str) -> int:
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)


def _fmt_ms(t_ms: int) -> str:
    t_ms %= 86_400_000
    hours, rem = divmod(t_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def parse_lines(lines: Iterable[str]) -> list[Session]:
    sessions: list[Session] = []
    current = Session(index=0)
    last_ms = -1
    for raw in lines:
        line = ANSI_RE.sub("", raw.rstrip("\r\n"))
        if BOOT_RE.search(line):
            if current.events:
                sessions.append(current)
                current = Session(index=len(sessions))
            last_ms = -1
        ts = TS_RE.match(line)
        if not ts:
            continue
        t_ms = _ms(*ts.groups())
        if last_ms >= 0 and t_ms + 12 * 3_600_000 < last_ms:
            # Time crossed midnight while the same session kept logging.
            day_offset = 86_400_000
        else:
            day_offset = 0
        if last_ms >= 0 and t_ms < last_ms:
            # Clock moved backwards without a BOOT line: treat as a new session.
            if current.events:
                sessions.append(current)
                current = Session(index=len(sessions))
        last_ms = t_ms + day_offset
        if m := RX_RE.search(line):
            g = m.groups()
            data = {
                "cpu": int(g[0]) if g[0] != "?" else -1,
                "gpu": int(g[1]) if g[1] != "?" else -1,
                "emc": int(g[2]) if g[2] != "?" else -1,
                "udp_n": int(g[3]), "udp_p95_upper_us": int(g[4]), "udp_p99_upper_us": int(g[5]),
                "srtp_n": int(g[6]), "srtp_p95_upper_us": int(g[7]), "srtp_p99_upper_us": int(g[8]),
                "videoCb_n": int(g[9]), "videoCb_p95_upper_us": int(g[10]),
                "videoCb_p99_upper_us": int(g[11]),
                "decode_n": int(g[12]), "decode_p95_upper_us": int(g[13]),
                "decode_p99_upper_us": int(g[14]),
                "decodeQ_n": int(g[15]), "decodeQ_p95_upper_us": int(g[16]),
                "decodeQ_p99_upper_us": int(g[17]),
                "udp_gap_us": int(g[18]), "video_gap_us": int(g[19]),
                "reorderPeak": int(g[20]), "repeatedNack": int(g[21]),
                "recoveryMaxMs": int(g[22]), "empty": int(g[23]),
                "recvErr": int(g[24]), "srtpErr": int(g[25]),
            }
            current.events.append(Event("rx", t_ms, line, data))
        elif m := RTC_RE.search(line):
            data = {k: int(v) for k, v in KV_RE.findall(m.group(1))}
            current.events.append(Event("rtc", t_ms, line, data))
        elif m := RX2_RE.search(line):
            current.events.append(Event("rx2", t_ms, line, dict(KV_RE.findall(m.group(1)))))
        elif m := RX3_RE.search(line):
            current.events.append(Event("rx3", t_ms, line, dict(KV_RE.findall(m.group(1)))))
        elif m := PRE_RE.search(line):
            current.events.append(Event("pre", t_ms, line, {}))
        elif FIRST_FRAME_RE.search(line):
            current.events.append(Event("first_frame", t_ms, line, {}))
        elif PERF_RE.search(line):
            current.events.append(Event("perf", t_ms, line, {}))
    if current.events:
        sessions.append(current)
    return sessions


def build_windows(session: Session, pair_window_ms: int = 1000) -> tuple[list[dict], list[str]]:
    rx_events = [e for e in session.events if e.kind == "rx"]
    rtc_events = [e for e in session.events if e.kind == "rtc"]
    notes: list[str] = []
    if not rx_events:
        return [], notes

    first_rx_ms = rx_events[0].t_ms
    first_frame_ms = min(
        (e.t_ms for e in session.events if e.kind == "first_frame"), default=None
    )
    warmup_until = first_rx_ms + 30_000
    if first_frame_ms is not None:
        warmup_until = max(warmup_until, first_frame_ms)

    windows: list[dict] = []
    prev_rx_ms: int | None = None
    prev_rtc: dict | None = None
    prev_cpu: int | None = None
    phase_letter = "A"
    phase_started = False

    for idx, rx in enumerate(rx_events):
        t = rx.t_ms
        # The first RTC sample at or after the RX sample, within tolerance.
        rtc = None
        best_delta = None
        for cand in rtc_events:
            delta = cand.t_ms - t
            if delta < -50:
                continue
            if delta > pair_window_ms:
                break
            if best_delta is None or abs(delta) < abs(best_delta):
                best_delta = delta
                rtc = cand
            if delta >= 0:
                break

        row = {c: "" for c in BASE_COLUMNS + EXTRA_COLUMNS}
        row.update(rx.data)
        row["i"] = idx
        row["end"] = _fmt_ms(t)
        row["session"] = str(session.index)
        row["dur_ms"] = 0 if prev_rx_ms is None else t - prev_rx_ms
        row["cpu"] = rx.data["cpu"]
        row["gpu"] = rx.data["gpu"]
        row["emc"] = rx.data["emc"]

        phase_notes: list[str] = []
        if t < warmup_until:
            row["phase"] = "warmup"
            prev_cpu = rx.data["cpu"]
        elif not phase_started:
            if prev_cpu is not None and rx.data["cpu"] != prev_cpu:
                row["phase"] = "transition"
                phase_notes.append(f"cpu {prev_cpu}->{rx.data['cpu']}")
                prev_cpu = rx.data["cpu"]
                phase_letter = chr(ord(phase_letter) + 1)
            else:
                row["phase"] = phase_letter
                prev_cpu = rx.data["cpu"]
            phase_started = True
        elif prev_cpu is not None and rx.data["cpu"] != prev_cpu:
            row["phase"] = "transition"
            phase_notes.append(f"cpu {prev_cpu}->{rx.data['cpu']}")
            prev_cpu = rx.data["cpu"]
            phase_letter = chr(ord(phase_letter) + 1)
        else:
            row["phase"] = phase_letter
            if prev_cpu is None:
                prev_cpu = rx.data["cpu"]

        if rtc is None:
            row["kbps"] = 0
            row["rtt_ms"] = -1
            for key in ("lost_delta", "nack_delta", "rr_delta", "pli_delta"):
                row[key] = 0
            phase_notes.append("no rtc sample")
        else:
            d = rtc.data
            row["kbps"] = d.get("kbps", 0)
            row["rtt_ms"] = d.get("rtt", -1)
            if prev_rtc is None:
                row["lost_delta"] = d.get("lost", 0)
                row["nack_delta"] = d.get("nack", 0)
                row["rr_delta"] = d.get("rr", 0)
                row["pli_delta"] = d.get("pli", 0)
            else:
                for out_key, rtc_key in (
                    ("lost_delta", "lost"),
                    ("nack_delta", "nack"),
                    ("rr_delta", "rr"),
                    ("pli_delta", "pli"),
                ):
                    cur = d.get(rtc_key, 0)
                    prev = prev_rtc.get(rtc_key, 0)
                    if cur < prev and rtc_key != "lost":
                        phase_notes.append(f"{rtc_key} rollback {prev}->{cur}")
                        row[out_key] = cur
                    else:
                        row[out_key] = cur - prev
            # Detect rollbacks even when no RX sample matched this RTC sample.
            prev_rtc = d
        notes.extend(f"i={idx} {' '.join(phase_notes)}" for _ in [0] if phase_notes)
        row["notes"] = "; ".join(phase_notes)
        windows.append(row)
        prev_rx_ms = t

    return windows, notes


def summarize(windows: list[dict]) -> str:
    lines: list[str] = []
    phases: dict[str, list[dict]] = {}
    for w in windows:
        phases.setdefault(str(w["phase"]), []).append(w)
    lines.append(
        "phase  n  dur_s  avgMbps  rtt_ms(min-max)  lost  nack  repeatedNack  "
        "peak  empty  decode  fps"
    )
    for phase, rows in phases.items():
        rows = [r for r in rows if isinstance(r.get("kbps"), (int, float))]
        if not rows:
            continue
        dur_ms = sum(int(r["dur_ms"]) for r in rows)
        dur_s = max(dur_ms / 1000.0, 1e-9)
        mbps = sum(float(r["kbps"]) for r in rows) / len(rows) / 1000.0
        rtts = [int(r["rtt_ms"]) for r in rows if int(r["rtt_ms"]) >= 0]
        rtt = f"{min(rtts)}-{max(rtts)}" if rtts else "-"
        lost = sum(int(r["lost_delta"]) for r in rows)
        nack = sum(int(r["nack_delta"]) for r in rows)
        repeated = sum(int(r["repeatedNack"]) for r in rows)
        peak = max(int(r["reorderPeak"]) for r in rows)
        empty = sum(int(r["empty"]) for r in rows)
        decode = sum(int(r["decode_n"]) for r in rows)
        fps = decode / dur_s
        lines.append(
            f"{phase:>6} {len(rows):>3} {dur_s:6.1f} {mbps:8.2f} {rtt:>15} "
            f"{lost:>5} {nack:>5} {repeated:>13} {peak:>5} {empty:>6} {decode:>6} {fps:6.1f}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    parser.add_argument("--csv", type=Path, help="write per-window CSV to this path")
    parser.add_argument("--summary", action="store_true", help="print phase summary")
    parser.add_argument("--pair-window-ms", type=int, default=1000)
    args = parser.parse_args(argv)

    all_windows: list[dict] = []
    all_notes: list[str] = []
    sessions_total = 0
    for path in args.logs:
        text = path.read_text(encoding="utf-8", errors="replace").splitlines()
        sessions = parse_lines(text)
        sessions_total += len(sessions)
        for s in sessions:
            windows, notes = build_windows(s, args.pair_window_ms)
            all_windows.extend(windows)
            all_notes.extend(f"{path.name} session={s.index}: {n}" for n in notes)
        print(
            f"{path.name}: {len(sessions)} session(s), "
            f"{sum(1 for s in sessions for e in s.events if e.kind == 'rx')} RX sample(s)",
            file=sys.stderr,
        )

    if args.csv:
        with args.csv.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=BASE_COLUMNS + EXTRA_COLUMNS)
            writer.writeheader()
            for row in all_windows:
                writer.writerow({k: row.get(k, "") for k in writer.fieldnames})
        print(f"wrote {len(all_windows)} windows to {args.csv}", file=sys.stderr)
    if all_notes:
        print(f"{len(all_notes)} note(s):", file=sys.stderr)
        for note in all_notes[:40]:
            print("  " + note, file=sys.stderr)
    if args.summary or not args.csv:
        print(summarize(all_windows))
    if sessions_total == 0:
        print("error: no sessions found", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
