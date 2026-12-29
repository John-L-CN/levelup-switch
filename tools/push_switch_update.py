#!/usr/bin/env python3
"""Push a LevelUp-NX update NRO to the Switch update HTTP server (port 18080).

Standard library only. The package is validated locally (file name, size,
NRO0 magic, ASET/NACP version) and then sent with a single direct
PUT /update: no proxy, no redirect following, only HTTP 201 is success.
Neither key is ever printed; diagnostics go to stderr.
"""

import argparse
import hashlib
import hmac
import http.client
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_switch_log as log_http  # noqa: E402  (sibling tool in tools/)

PORT = 18080
UPDATE_PATH = "/update"
DEFAULT_KEY_FILE = log_http.DEFAULT_KEY_FILE
UPDATE_KEY_FILE = "~/.levelup-nx/lan-update.key"
TIMEOUT = 100.0
MIN_SIZE = 1
MAX_SIZE = 32 * 1024 * 1024
CHUNK = 65536

NRO_HEADER_LEN = 0x20
NRO_MAGIC_OFFSET = 0x10
NRO_SIZE_OFFSET = 0x18
NRO_MIN_SIZE = 0x80
ASET_HEADER_LEN = 0x28
NACP_OFFSET_FIELD = 0x18
NACP_SIZE_FIELD = 0x20
NACP_VERSION_OFFSET = 0x3060
NACP_MIN_SIZE = 0x3070
NACP_VERSION_LEN = 16

_NAME_RE = re.compile(
    r"LevelUp-NX-v(0|[1-9][0-9]{0,4})\."
    r"(0|[1-9][0-9]{0,4})\."
    r"(0|[1-9][0-9]{0,4})\.nro"
)


def die(message, code=2):
    sys.stderr.write("push_switch_update: {}\n".format(message))
    sys.stderr.flush()
    raise SystemExit(code)


# The reused helpers (parse_host/load_key/init_key) report failures through the
# module-level die(); route those messages through this tool's prefix instead.
log_http.die = die


def version_from_name(path):
    """'LevelUp-NX-vX.Y.Z.nro' -> 'X.Y.Z'; each part is 1-5 digits, no leading zero."""
    name = os.path.basename(path)
    match = _NAME_RE.fullmatch(name)
    if not match:
        die(
            "file name {!r} must be LevelUp-NX-vX.Y.Z.nro "
            "(1-5 digits per part, no leading zeros)".format(name)
        )
    return "{}.{}.{}".format(*match.groups())


def nacp_display_version(path, size):
    """Read NacpStruct.display_version from the NRO asset (0x3060 in the NACP)."""
    raw = b""
    try:
        with open(path, "rb") as handle:
            header = handle.read(NRO_HEADER_LEN)
            if len(header) != NRO_HEADER_LEN:
                die("{} is too small for an NRO header".format(path))
            if header[NRO_MAGIC_OFFSET : NRO_MAGIC_OFFSET + 4] != b"NRO0":
                die(
                    "{} has no NRO0 magic at 0x{:x}".format(path, NRO_MAGIC_OFFSET)
                )
            nro_size = int.from_bytes(
                header[NRO_SIZE_OFFSET : NRO_SIZE_OFFSET + 4], "little"
            )
            if nro_size < NRO_MIN_SIZE or nro_size + ASET_HEADER_LEN > size:
                die("{} has an invalid NRO size field".format(path))
            handle.seek(nro_size)
            aset = handle.read(ASET_HEADER_LEN)
            if len(aset) != ASET_HEADER_LEN or aset[:4] != b"ASET":
                die("{} has no ASET asset header at 0x{:x}".format(path, nro_size))
            nacp_offset = int.from_bytes(
                aset[NACP_OFFSET_FIELD : NACP_OFFSET_FIELD + 8], "little"
            )
            nacp_size = int.from_bytes(
                aset[NACP_SIZE_FIELD : NACP_SIZE_FIELD + 8], "little"
            )
            if (
                nacp_size < NACP_MIN_SIZE
                or nro_size + nacp_offset + NACP_MIN_SIZE > size
            ):
                die("{} has an invalid NACP offset/size".format(path))
            handle.seek(nro_size + nacp_offset + NACP_VERSION_OFFSET)
            raw = handle.read(NACP_VERSION_LEN)
    except OSError as exc:
        die("cannot read {}: {}".format(path, exc.strerror or exc), 1)
    if len(raw) != NACP_VERSION_LEN:
        die("{} has a truncated NACP version".format(path))
    text = raw.split(b"\0", 1)[0].rstrip()
    try:
        return text.decode("ascii")
    except UnicodeDecodeError:
        die("{} has a non-ASCII NACP version".format(path))


def sha256_of(path, size):
    digest = hashlib.sha256()
    total = 0
    try:
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(CHUNK)
                if not chunk:
                    break
                total += len(chunk)
                digest.update(chunk)
    except OSError as exc:
        die("cannot read {}: {}".format(path, exc.strerror or exc), 1)
    if total != size:
        die("file size changed while hashing ({} != {})".format(total, size), 1)
    return digest.hexdigest()


def sign(update_key, version, size, sha256_hex):
    """HMAC-SHA256 over ASCII "LevelUp-NX\\n<ver>\\n<size>\\n<sha256>" (no trailing newline).

    The key is used as 64 literal ASCII bytes; it is never hex-decoded.
    """
    message = "LevelUp-NX\n{}\n{}\n{}".format(version, size, sha256_hex)
    return hmac.new(
        update_key.encode("ascii"), message.encode("ascii"), hashlib.sha256
    ).hexdigest()


def push(host, auth_key, update_key, path, size, version, sha256_hex):
    headers = {
        "Authorization": "Bearer " + auth_key,
        "Content-Length": str(size),
        "Content-Type": "application/octet-stream",
        "Connection": "close",
        "X-Version": version,
        "X-SHA256": sha256_hex,
        "X-Signature": sign(update_key, version, size, sha256_hex),
    }
    try:
        body = open(path, "rb")
    except OSError as exc:
        die("cannot read {}: {}".format(path, exc.strerror or exc), 1)
    conn = http.client.HTTPConnection(host, PORT, timeout=TIMEOUT)
    status = None
    detail = b""
    try:
        with body:
            conn.request("PUT", UPDATE_PATH, body=body, headers=headers)
            response = conn.getresponse()
            status = response.status
            if status != 201:
                try:
                    detail = response.read(256)
                except (OSError, http.client.HTTPException):
                    detail = b""
    except (OSError, http.client.HTTPException) as exc:
        die("PUT to {}:{} failed: {!r}".format(host, PORT, exc), 1)
    finally:
        conn.close()
    if status != 201:
        note = detail.split(b"\n", 1)[0].strip().decode("ascii", "replace")
        die(
            "server answered {}{} (only 201 accepted, redirects are not followed)".format(
                status, " " + note if note else ""
            ),
            1,
        )


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="push_switch_update.py",
        description="Push a LevelUp-NX update NRO to the Switch on port {}.".format(PORT),
    )
    parser.add_argument("ip", nargs="?", help="Switch IPv4 address (RFC1918 or 127.0.0.1)")
    parser.add_argument("nro", nargs="?", help="local LevelUp-NX-vX.Y.Z.nro to push")
    parser.add_argument(
        "--key",
        default=DEFAULT_KEY_FILE,
        metavar="FILE",
        help="log/authorisation key file (default: %(default)s)",
    )
    parser.add_argument(
        "--update-key",
        default=UPDATE_KEY_FILE,
        metavar="FILE",
        help="update signing key file (default: %(default)s)",
    )
    parser.add_argument(
        "--init", action="store_true", help="create the update key file if missing, then exit"
    )
    args = parser.parse_args(argv)

    log_key_path = os.path.expanduser(args.key)
    update_key_path = os.path.expanduser(args.update_key)
    if args.init:
        # Reuses fetch_switch_log.init_key: writes a fresh 64-hex key with mode
        # 0600, never overwrites an existing file, and prints its own one-line
        # confirmation (kept as-is so the helper stays untouched).
        return log_http.init_key(update_key_path)

    if not args.ip or not args.nro:
        parser.error("an IP address and an NRO path are required (only --init works without them)")
    if os.path.realpath(log_key_path) == os.path.realpath(update_key_path):
        die("--key and --update-key must point at different files")

    host = log_http.parse_host(args.ip)
    auth_key = log_http.load_key(log_key_path)
    update_key = log_http.load_key(update_key_path)
    if auth_key == update_key:
        die("the update key must differ from the log key")

    version = version_from_name(args.nro)
    try:
        size = os.path.getsize(args.nro)
    except OSError as exc:
        die("cannot stat {}: {}".format(args.nro, exc.strerror or exc), 1)
    if size < MIN_SIZE or size > MAX_SIZE:
        die(
            "{} is {} bytes, expected {}..{} (32 MiB max)".format(
                args.nro, size, MIN_SIZE, MAX_SIZE
            )
        )
    nacp_version = nacp_display_version(args.nro, size)
    if nacp_version != version:
        die(
            "NACP version {!r} does not match file name version {!r}".format(
                nacp_version, version
            )
        )

    sha256_hex = sha256_of(args.nro, size)
    push(host, auth_key, update_key, args.nro, size, version, sha256_hex)
    sys.stdout.write(
        "{} ({} bytes, v{}) -> {}:{}{}: 201\n".format(
            os.path.basename(args.nro), size, version, host, PORT, UPDATE_PATH
        )
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
