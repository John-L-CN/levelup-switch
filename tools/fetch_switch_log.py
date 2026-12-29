#!/usr/bin/env python3
"""Fetch levelup.log from the Switch log HTTP server (port 18080).

Standard library only. Talks HTTP to the given address directly (no proxy, no
redirect following), authorises with a 64-hex shared key read from a dedicated
file, and never prints that key. Log bytes go to stdout; diagnostics to stderr.
"""

import argparse
import http.client
import ipaddress
import os
import secrets
import sys
import time

PORT = 18080
LOG_PATH = "/levelup.log"
DEFAULT_KEY_FILE = "~/.levelup-nx/log-http.key"
FOLLOW_INTERVAL = 2.0
TIMEOUT = 15.0
CHUNK = 65536

_RFC1918 = tuple(
    ipaddress.IPv4Network(net)
    for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)
_LOOPBACK = ipaddress.IPv4Address("127.0.0.1")
_HEX = frozenset("0123456789abcdefABCDEF")


def die(message, code=2):
    sys.stderr.write("fetch_switch_log: {}\n".format(message))
    sys.stderr.flush()
    raise SystemExit(code)


def parse_host(text):
    """Accept only RFC1918 addresses or 127.0.0.1."""
    try:
        ip = ipaddress.IPv4Address(text)
    except ValueError:
        die("not an IPv4 address: {!r}".format(text))
    if ip != _LOOPBACK and not any(ip in net for net in _RFC1918):
        die("refusing {}: RFC1918 or 127.0.0.1 only".format(ip))
    return str(ip)


def load_key(path):
    try:
        with open(path, "r", encoding="ascii") as handle:
            raw = handle.read()
    except UnicodeDecodeError:
        die("key file {} is not ASCII".format(path))
    except OSError as exc:
        die("cannot read key file {}: {}".format(path, exc.strerror or exc))
    key = raw.strip()
    if len(key) != 64 or any(ch not in _HEX for ch in key):
        die("key file {} must hold exactly 64 hex characters".format(path))
    return key


def init_key(path):
    """Create the key file if missing; never overwrite an existing one."""
    directory = os.path.dirname(path) or "."
    try:
        os.makedirs(directory, exist_ok=True)
    except OSError as exc:
        die("cannot create {}: {}".format(directory, exc.strerror or exc), 1)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        die("key file {} already exists, left unchanged".format(path), 0)
    except OSError as exc:
        die("cannot create {}: {}".format(path, exc.strerror or exc), 1)
    with os.fdopen(fd, "w", encoding="ascii") as handle:
        handle.write(secrets.token_hex(32) + "\n")
    sys.stderr.write("fetch_switch_log: wrote new key to {}\n".format(path))
    return 0


def open_stream(host, key, offset):
    headers = {
        "Authorization": "Bearer " + key,
        "Accept-Encoding": "identity",
        "Connection": "close",
    }
    if offset > 0:
        headers["Range"] = "bytes={}-".format(offset)
    conn = http.client.HTTPConnection(host, PORT, timeout=TIMEOUT)
    try:
        conn.request("GET", LOG_PATH, headers=headers)
        response = conn.getresponse()
    except (OSError, http.client.HTTPException) as exc:
        conn.close()
        die("request to {}:{} failed: {}".format(host, PORT, exc), 1)
    return conn, response


def content_range_total(value):
    """Total file size from a Content-Range such as 'bytes */1234' or 'bytes 0-9/20'."""
    if not value:
        return None
    text = value.strip()
    if not text.lower().startswith("bytes "):
        return None
    _, _, spec = text.partition(" ")
    if "/" not in spec:
        return None
    total = spec.rsplit("/", 1)[1].strip()
    if not total.isdigit():
        return None
    return int(total)


def print_chunks(response, out, skip):
    """Stream the body to stdout, dropping the first `skip` bytes. Returns bytes written."""
    written = 0
    while True:
        try:
            chunk = response.read(CHUNK)
        except (OSError, http.client.HTTPException) as exc:
            die("transfer failed: {}".format(exc), 1)
        if not chunk:
            return written
        if skip:
            if len(chunk) <= skip:
                skip -= len(chunk)
                continue
            chunk = chunk[skip:]
            skip = 0
        try:
            out.write(chunk)
            out.flush()
        except BrokenPipeError:
            os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
            raise SystemExit(0)
        written += len(chunk)


def stream(host, key, follow):
    out = sys.stdout.buffer
    offset = 0
    while True:
        conn, response = open_stream(host, key, offset)
        try:
            status = response.status
            total = content_range_total(response.getheader("Content-Range"))
            if status == 416:
                # Caught up, or the log on the Switch was truncated/rotated.
                if total is not None and total < offset:
                    offset = 0
                    continue
            elif status in (200, 206):
                # A 200 answer to a Range request means Range was ignored:
                # skip what was already printed.
                offset += print_chunks(response, out, offset if status == 200 else 0)
            else:
                die(
                    "unexpected HTTP status {} (redirects are not followed)".format(status),
                    1,
                )
        finally:
            conn.close()
        if not follow:
            return 0
        time.sleep(FOLLOW_INTERVAL)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="fetch_switch_log.py",
        description="Fetch levelup.log from the Switch log HTTP server on port {}.".format(
            PORT
        ),
    )
    parser.add_argument("ip", nargs="?", help="Switch IPv4 address (RFC1918 or 127.0.0.1)")
    parser.add_argument(
        "--key",
        default=DEFAULT_KEY_FILE,
        metavar="FILE",
        help="shared key file (default: %(default)s)",
    )
    parser.add_argument(
        "--init", action="store_true", help="create the key file if missing, then exit"
    )
    parser.add_argument(
        "--follow",
        action="store_true",
        help="poll every {:g}s and print only new bytes".format(FOLLOW_INTERVAL),
    )
    args = parser.parse_args(argv)

    key_path = os.path.expanduser(args.key)
    if args.init:
        return init_key(key_path)
    if not args.ip:
        parser.error("an IP address is required (only --init works without one)")
    host = parse_host(args.ip)
    return stream(host, load_key(key_path), args.follow)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
