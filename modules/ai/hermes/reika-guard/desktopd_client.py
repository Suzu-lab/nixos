"""Tiny HTTP-over-Unix-socket client for reika-desktopd.

No token: the daemon identifies the caller by SO_PEERCRED uid (Suzu, 2026-12-08). Every call has a
short timeout because hooks run on Hermes' hot path (pre_tool_call fails closed on timeout).
"""

from __future__ import annotations

import http.client
import json
import os
import socket
from typing import Any


def socket_path() -> str:
    return os.environ.get("REIKA_DESKTOPD_SOCKET", "/run/reika/desktopd.sock")


class _UnixConnection(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float) -> None:
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self) -> None:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect(self._path)
        self.sock = s


class DesktopdError(RuntimeError):
    pass


def post(endpoint: str, body: dict[str, Any] | None = None, timeout: float = 3.0) -> dict[str, Any]:
    """POST JSON, return the decoded JSON body. Raises DesktopdError on any failure or non-2xx."""
    conn = _UnixConnection(socket_path(), timeout)
    try:
        payload = json.dumps(body or {}).encode()
        conn.request("POST", endpoint, body=payload, headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        raw = resp.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            raise DesktopdError(f"{endpoint}: response too large")
        try:
            data = json.loads(raw or b"{}")
        except ValueError as err:
            raise DesktopdError(f"{endpoint}: bad JSON from daemon") from err
        if not 200 <= resp.status < 300:
            msg = data.get("error") if isinstance(data, dict) else None
            raise DesktopdError(f"{endpoint}: HTTP {resp.status}: {msg or 'error'}")
        if not isinstance(data, dict):
            raise DesktopdError(f"{endpoint}: unexpected response shape")
        return data
    except (OSError, http.client.HTTPException) as err:
        raise DesktopdError(f"{endpoint}: {err}") from err
    finally:
        conn.close()
