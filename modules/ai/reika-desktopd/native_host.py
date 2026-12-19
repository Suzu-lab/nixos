#!/usr/bin/env python3
"""reika_desktopd native-messaging host (spec Phase 4, Suzu 2026-12-09: native messaging).

Zen starts this as Suzu when the "Reika for Zen" extension calls runtime.connectNative. It relays
between the extension (stdio, 4-byte little-endian length + JSON) and reika-desktopd's extension
socket (one JSON object per line). It adds nothing and decides nothing: the daemon checks this
process's uid (SO_PEERCRED) and enforces every grant.

To the extension it sends {"type": "status", "daemon": bool, "error"?}: whether the socket is up.
Reconnects every 2 s while the daemon is down. Exits when Zen closes stdin.
"""

from __future__ import annotations

import json
import os
import socket
import struct
import sys
import threading
import time

SOCK = os.environ.get("REIKA_EXTENSION_SOCKET", "/run/reika/extension.sock")
MSG_CAP = 2 * 1024 * 1024 - 1  # extension → host; matches the daemon's line cap (page text ≤ 60k chars)
TO_EXT_CAP = 1024 * 1024  # Firefox's limit for host → extension
LINE_CAP = 1024 * 1024
RETRY = 2.0

_out_lock = threading.Lock()
_sock_lock = threading.Lock()
_sock: socket.socket | None = None


def to_extension(obj: dict) -> None:
    raw = json.dumps(obj, separators=(",", ":")).encode()
    if len(raw) > TO_EXT_CAP:
        return
    with _out_lock:
        sys.stdout.buffer.write(struct.pack("<I", len(raw)) + raw)
        sys.stdout.buffer.flush()


def read_extension() -> dict | None:
    """One message from Zen, or None at EOF. Oversized or broken messages are skipped."""
    while True:
        head = sys.stdin.buffer.read(4)
        if len(head) < 4:
            return None
        (n,) = struct.unpack("<I", head)
        if n > MSG_CAP:
            # Drain and drop: never hold an oversized message in memory at once.
            left = n
            while left > 0:
                chunk = sys.stdin.buffer.read(min(left, 65536))
                if not chunk:
                    return None
                left -= len(chunk)
            continue
        raw = sys.stdin.buffer.read(n)
        if len(raw) < n:
            return None
        try:
            msg = json.loads(raw)
        except ValueError:
            continue
        if isinstance(msg, dict):
            return msg


def socket_loop() -> None:
    """Keep a connection to the daemon; forward its lines to the extension."""
    global _sock
    announced: bool | None = None
    while True:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.connect(SOCK)
        except OSError as err:
            s.close()
            if announced is not False:
                to_extension({"type": "status", "daemon": False, "error": f"reika-desktopd is not reachable ({err.strerror or err})."})
                announced = False
            time.sleep(RETRY)
            continue
        with _sock_lock:
            _sock = s
        to_extension({"type": "status", "daemon": True})
        announced = True
        try:
            f = s.makefile("rb")
            while True:
                line = f.readline(LINE_CAP + 1)
                if not line or len(line) > LINE_CAP:
                    break
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if isinstance(msg, dict):
                    to_extension(msg)
        except OSError:
            pass
        finally:
            with _sock_lock:
                _sock = None
            s.close()
        to_extension({"type": "status", "daemon": False, "error": "reika-desktopd closed the connection."})
        announced = False
        time.sleep(RETRY)


def to_daemon(msg: dict) -> None:
    raw = json.dumps(msg, separators=(",", ":")).encode() + b"\n"
    with _sock_lock:
        s = _sock
        if s is None:
            return  # daemon down: its pending request has already failed on its side
        try:
            s.sendall(raw)
        except OSError:
            pass


def main() -> None:
    threading.Thread(target=socket_loop, daemon=True).start()
    while True:
        msg = read_extension()
        if msg is None:
            return
        to_daemon(msg)


if __name__ == "__main__":
    main()
