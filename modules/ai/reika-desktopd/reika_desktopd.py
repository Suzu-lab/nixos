#!/usr/bin/env python3
"""reika-desktopd — the only component that touches Suzu's desktop session (spec §3, Phases 3-4).

Runs as Suzu (systemd user unit). Serves HTTP on a Unix socket; the caller's role comes from the
kernel (SO_PEERCRED), not from a token (Suzu, 2026-12-08):

  uid == the daemon's own uid  → "suzu"    POST /summon, /summon/cancel, /screen/user_capture, /status
  uid == the hermes user       → "hermes"  POST /context/take, /screen/capture,
                                                /browser/get_page, /browser/get_draft, /browser/put_draft
  anyone else                  → 403

A second socket (/run/reika/extension.sock, 0600, Suzu's uid only) carries the link to the Zen
extension (Phase 4, Suzu 2026-12-09: native messaging). Zen starts the extension's native host as
Suzu; the host connects there and relays JSON lines. The hermes side never reaches that socket.

The hermes side is reachable by anything running as `hermes`, including the agent's own terminal.
So this daemon enforces every sensitive decision itself:
  - /screen/capture asks Suzu with a desktop yes/no dialog (no answer in 60 s = no);
  - /browser/put_draft needs a live summon grant: same tab, same field, same turn, unused, < 300 s.
It never clicks, types, submits or injects input; there is no endpoint that could.
Summon context lives in memory only, for 60 s (180 s for a plain summon), and is handed out once.
"""

from __future__ import annotations

import grp
import http.server
import json
import logging
import os
import pwd
import re
import secrets
import socket
import socketserver
import stat
import struct
import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

log = logging.getLogger("reika-desktopd")

CONTEXT_TTL = 60.0  # quick actions: the chat starts at once
# Suzu, 2026-12-14 (review M4): a plain summon (Mod+G) waits for Suzu to type, so it holds longer.
SUMMON_CONTEXT_TTL = 180.0
EXCERPT_CHARS = 50  # what reika-ctl shows of the selection (chat title), so Suzu sees what was taken
RECENT_GRANTS = 8  # grant ids remembered after replacement, so a refused write-back still notifies
GRANT_TTL = 300.0  # Suzu, 2026-12-09: slow fast-model turns ran past 120 s
SELECTION_CAP = 16 * 1024
# Suzu, 2026-12-14: looks carry no text (selection, draft): it is useless for a look and confuses the
# model. Window metadata (niri app_id/title, Zen page title/url) stays.
NO_TEXT_ACTIONS = frozenset({"look", "look-region"})
BODY_CAP = 256 * 1024
CONFIRM_TIMEOUT = 60
CAPTURE_KEEP = 600.0
CMD_TIMEOUT = 3.0
# Agent capture requests: at most one per CAPTURE_MIN_GAP, and a longer cooldown after a deny,
# so a looping or injected agent cannot keep a dialog in Suzu's face (review finding 10).
CAPTURE_MIN_GAP = 30.0
CAPTURE_DENY_COOLDOWN = 120.0
REQUEST_TIMEOUT = 10.0
MAX_CONNECTIONS = 16
# Extension link (Phase 4)
EXT_LINE_CAP = 2 * 1024 * 1024
PAGE_CHARS = 24000
EXT_TIMEOUTS = {"snapshot": 1.5, "getPage": 15.0, "getDraft": 3.0, "putDraft": 5.0}
# Hermes-side reads (get_page/get_draft): one at a time, at least this far apart (review H1/L1):
# anything running as `hermes` can call them, so they must not become a live feed of Suzu's
# browser, nor crowd out the snapshot a summon needs.
READ_MIN_GAP = 3.0


# ---------------------------------------------------------------------------------------------
# Browser extension (Phase 4). `Extension` is the interface and the "not connected" default;
# `ExtensionBridge` is the live link. Tests inject fakes.
# ---------------------------------------------------------------------------------------------

class ExtensionUnavailable(RuntimeError):
    """No extension connected, or it did not answer in time → 503."""


class ExtensionRefused(RuntimeError):
    """The extension answered with an error (not a web page, field gone, refused) → 409."""


class Extension:
    def connected(self) -> bool:
        return False

    def snapshot(self) -> Optional[dict[str, Any]]:
        """{"tab_id", "field_id", "url", "title", "draft", "selection", "focused"} for the active tab
        and its focused text field (field_id/draft None when no text field is focused), or None."""
        return None

    def get_page(self) -> dict[str, Any]:
        """Readable text of the ACTIVE tab. There is no way to name another tab."""
        raise ExtensionUnavailable("Zen extension not connected")

    def get_draft(self) -> dict[str, Any]:
        """Text of the focused text field in the active tab."""
        raise ExtensionUnavailable("Zen extension not connected")

    def put_draft(self, tab_id: Any, field_id: Any, text: str) -> dict[str, Any]:
        raise ExtensionUnavailable("Zen extension not connected")


def _hangup(conn: socket.socket) -> None:
    """shutdown() before close(): a makefile() reader keeps the fd open past a plain close()."""
    for fn in (lambda: conn.shutdown(socket.SHUT_RDWR), conn.close):
        try:
            fn()
        except OSError:
            pass


def _str(v: Any, cap: int) -> Optional[str]:
    return v[:cap] if isinstance(v, str) else None


class ExtensionBridge(Extension):
    """The live link to the Zen extension. Its native host (started by Zen, as Suzu) connects to
    a socket only Suzu can open (0600 + SO_PEERCRED uid check); one JSON object per line.
    The newest connection wins (a Zen restart replaces the old one). The extension is on Suzu's
    side; what it returns is still page content and is treated as untrusted by reika-guard."""

    def __init__(self, path: str, owner_uid: int) -> None:
        self.path = path
        self.owner_uid = owner_uid
        self._lock = threading.Lock()
        self._send_lock = threading.Lock()
        self._conn: Optional[socket.socket] = None
        self._hello: Optional[dict[str, Any]] = None
        self._pending: dict[int, tuple[threading.Event, list]] = {}
        self._next_id = 0

    # -- listener -----------------------------------------------------------------------------
    def listen(self) -> socket.socket:
        if os.path.exists(self.path):
            if not stat.S_ISSOCK(os.lstat(self.path).st_mode):
                raise SystemExit(f"{self.path} exists and is not a socket")
            os.unlink(self.path)
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        old = os.umask(0o177)  # 0600 from the start: the hermes group must never connect
        try:
            s.bind(self.path)
        finally:
            os.umask(old)
        os.chmod(self.path, 0o600)
        s.listen(4)
        return s

    def serve_forever(self, lsock: socket.socket) -> None:
        while True:
            try:
                conn, _ = lsock.accept()
            except OSError as err:
                log.warning("extension accept failed: %s", err)
                time.sleep(0.5)
                continue
            try:
                uid = peer_uid(conn)
            except OSError:
                uid = -1
            if uid != self.owner_uid:
                log.warning("extension socket: refused uid %d", uid)
                conn.close()
                continue
            self._attach(conn)
            threading.Thread(target=self._reader, args=(conn,), daemon=True).start()

    def _attach(self, conn: socket.socket) -> None:
        # Writes to a stalled host must not hang a request forever.
        conn.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack("ll", 5, 0))
        with self._lock:
            old, self._conn, self._hello = self._conn, conn, None
            self._fail_pending("the Zen extension reconnected")
        if old is not None:
            log.warning("a new extension host connection replaces the previous one (Zen restarted, or a "
                        "second Zen instance/profile is running)")
        if old is not None:
            _hangup(old)  # its reader thread then exits and closes it
        log.info("Zen extension host connected")

    def _fail_pending(self, why: str) -> None:  # caller holds self._lock
        for ev, slot in self._pending.values():
            slot.append({"_unavailable": why})
            ev.set()
        self._pending.clear()

    def _reader(self, conn: socket.socket) -> None:
        f = conn.makefile("rb")
        try:
            while True:
                line = f.readline(EXT_LINE_CAP + 1)
                if not line or len(line) > EXT_LINE_CAP:
                    break
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(msg, dict):
                    continue
                if isinstance(msg.get("id"), int):
                    with self._lock:
                        waiter = self._pending.pop(msg["id"], None) if self._conn is conn else None
                    if waiter is not None:
                        waiter[1].append(msg)
                        waiter[0].set()
                elif msg.get("type") == "hello":
                    with self._lock:
                        if self._conn is conn:
                            self._hello = {"version": _str(msg.get("version"), 32)}
                    log.info("Zen extension says hello (version %s)", _str(msg.get("version"), 32))
        except OSError:
            pass
        finally:
            with self._lock:
                if self._conn is conn:
                    self._conn, self._hello = None, None
                    self._fail_pending("the Zen extension disconnected")
            _hangup(conn)
            log.info("Zen extension host disconnected")

    # -- requests -----------------------------------------------------------------------------
    def connected(self) -> bool:
        with self._lock:
            return self._conn is not None and self._hello is not None

    def call(self, method: str, params: dict[str, Any]) -> Any:
        ev, slot = threading.Event(), []
        with self._lock:
            conn = self._conn
            if conn is None or self._hello is None:
                raise ExtensionUnavailable("Zen extension not connected")
            self._next_id += 1
            rid = self._next_id
            self._pending[rid] = (ev, slot)
        raw = json.dumps({"id": rid, "method": method, "params": params}).encode() + b"\n"
        try:
            with self._send_lock:
                conn.sendall(raw)
        except OSError as err:
            with self._lock:
                self._pending.pop(rid, None)
            raise ExtensionUnavailable(f"Zen extension link failed: {err}") from err
        if not ev.wait(EXT_TIMEOUTS.get(method, 5.0)):
            with self._lock:
                self._pending.pop(rid, None)
            raise ExtensionUnavailable(f"Zen extension did not answer {method} in time")
        msg = slot[0]
        if "_unavailable" in msg:
            raise ExtensionUnavailable(msg["_unavailable"])
        if "error" in msg:
            raise ExtensionRefused(str(msg["error"])[:300])
        return msg.get("result")

    def snapshot(self) -> Optional[dict[str, Any]]:
        try:
            r = self.call("snapshot", {})
        except (ExtensionUnavailable, ExtensionRefused) as err:
            log.info("extension snapshot: %s", err)
            return None
        if not isinstance(r, dict) or not isinstance(r.get("tab_id"), int):
            return None
        return {"tab_id": r["tab_id"], "field_id": _str(r.get("field_id"), 64), "url": _str(r.get("url"), 4096),
                "title": _str(r.get("title"), 1024), "draft": _str(r.get("draft"), SELECTION_CAP),
                "selection": _str(r.get("selection"), SELECTION_CAP), "focused": r.get("focused") is True}

    def get_page(self) -> dict[str, Any]:
        r = self.call("getPage", {"max_chars": PAGE_CHARS})
        if not isinstance(r, dict):
            raise ExtensionRefused("the page could not be read")
        return {"url": _str(r.get("url"), 4096), "title": _str(r.get("title"), 1024),
                "byline": _str(r.get("byline"), 512), "text": _str(r.get("text"), PAGE_CHARS) or "",
                "truncated": bool(r.get("truncated"))}

    def get_draft(self) -> dict[str, Any]:
        r = self.call("getDraft", {})
        if not isinstance(r, dict):
            raise ExtensionRefused("the draft could not be read")
        return {"found": bool(r.get("found")), "text": _str(r.get("text"), SELECTION_CAP) or "",
                "kind": _str(r.get("kind"), 16), "url": _str(r.get("url"), 4096), "title": _str(r.get("title"), 1024)}

    def put_draft(self, tab_id: Any, field_id: Any, text: str) -> dict[str, Any]:
        r = self.call("putDraft", {"tab_id": tab_id, "field_id": field_id, "text": text})
        if not isinstance(r, dict) or r.get("ok") is not True:
            raise ExtensionRefused("the extension did not confirm the write")
        return {"ok": True, "message": _str(r.get("message"), 300) or "Put the new text in the box."}


# ---------------------------------------------------------------------------------------------
# Desktop access (each a separate function so tests can replace it)
# ---------------------------------------------------------------------------------------------

def _run(argv: list[str], timeout: float = CMD_TIMEOUT, input_: bytes | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(argv, input=input_, capture_output=True, timeout=timeout, check=False)


def focused_window() -> Optional[dict[str, Any]]:
    try:
        p = _run(["niri", "msg", "-j", "focused-window"])
        data = json.loads(p.stdout or b"null") if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError) as err:
        log.warning("focused-window failed: %s", err)
        return None
    if not isinstance(data, dict):
        return None
    return {"app_id": data.get("app_id"), "title": data.get("title")}


def niri_windows() -> Optional[list[dict[str, Any]]]:
    """All windows with niri id, app_id and the time each was last focused (niri's monotonic clock)."""
    try:
        p = _run(["niri", "msg", "-j", "windows"])
        data = json.loads(p.stdout or b"null") if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError) as err:
        log.warning("niri windows failed: %s", err)
        return None
    if not isinstance(data, list):
        return None
    out = []
    for w in data:
        if not isinstance(w, dict):
            continue
        ts = w.get("focus_timestamp")
        out.append({"id": w.get("id"), "app_id": w.get("app_id"), "focused": w.get("is_focused") is True,
                    "focus_ts": (ts.get("secs", 0), ts.get("nanos", 0)) if isinstance(ts, dict) else None})
    return out


def meaningful(text: str) -> bool:
    """At least 2 non-space characters: a lone dead-key accent (´, `, ~) is not a selection."""
    return len("".join(text.split())) >= 2


def primary_selection() -> Optional[str]:
    try:
        p = _run(["wl-paste", "--primary", "--no-newline", "--type", "text/plain"])
    except (OSError, subprocess.TimeoutExpired) as err:
        log.warning("wl-paste failed: %s", err)
        return None
    if p.returncode != 0 or not p.stdout:
        return None
    return p.stdout[:SELECTION_CAP].decode("utf-8", errors="replace")


def desktop_notify(text: str) -> None:
    """Tell Suzu on the desktop (Phase 6: write-back outcomes). Never blocks a request for long."""
    try:
        _run(["notify-send", "--app-name=Reika", "Reika", text])
    except (OSError, subprocess.TimeoutExpired) as err:
        log.warning("notify-send failed: %s", err)


def confirm(question: str) -> bool:
    """Ask Suzu on the desktop. True only on an explicit yes."""
    try:
        # --default-cancel: Enter/Space while Suzu is typing elsewhere must mean Deny.
        p = _run(["zenity", "--question", "--no-markup", "--default-cancel", "--title=Reika",
                  f"--text={question}", f"--timeout={CONFIRM_TIMEOUT}", "--ok-label=Allow",
                  "--cancel-label=Deny"],
                 timeout=CONFIRM_TIMEOUT + 5)
    except (OSError, subprocess.TimeoutExpired) as err:
        log.warning("confirm dialog failed: %s", err)
        return False
    return p.returncode == 0


# Long-edge cap for captures (Suzu, 2026-12-14). Hermes embeds a native image at <= 1568 px
# (tools/vision_tools.py:366 _EMBED_MAX_DIMENSION) and gets there by HALVING (:483): 3840 -> 1920 (too
# big) -> 960x540, a quarter of what fits. Capturing at <= 1568 px means Hermes only re-encodes.
CAPTURE_MAX_EDGE = 1568


def focused_output() -> tuple[str, int, int]:
    """Name and logical size of the output niri reports as focused (e.g. ("DP-1", 3840, 2160)).
    Raises instead of guessing: a bare `grim` would capture every monitor, which is what this
    exists to prevent."""
    try:
        p = _run(["niri", "msg", "-j", "focused-output"])
        data = json.loads(p.stdout or b"null") if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError) as err:
        raise RuntimeError(f"focused output unknown: {err}") from err
    name = data.get("name") if isinstance(data, dict) else None
    if not isinstance(name, str) or not name:
        raise RuntimeError("focused output unknown: niri returned no output name")
    logical = data.get("logical") if isinstance(data.get("logical"), dict) else {}
    w, h = logical.get("width"), logical.get("height")
    if not (isinstance(w, int) and isinstance(h, int) and w > 0 and h > 0):
        raise RuntimeError(f"focused output unknown: niri gave no logical size for {name}")
    return name, w, h


def _scale_args(width: int, height: int) -> list[str]:
    """`-s <factor>` so the long edge lands on CAPTURE_MAX_EDGE; nothing if it already fits. grim's
    factor is relative to logical size, so this holds on any output scale."""
    edge = max(width, height)
    return [] if edge <= CAPTURE_MAX_EDGE else ["-s", f"{CAPTURE_MAX_EDGE / edge:.6f}"]


def grim_capture(path: str, region: bool = False) -> None:
    """Region: the rectangle Suzu picks with slurp. Otherwise: the focused output only, never all
    monitors (Suzu, 2026-12-12). Either way scaled down to CAPTURE_MAX_EDGE on the long edge."""
    argv = ["grim"]
    if region:
        sel = _run(["slurp"], timeout=60)
        if sel.returncode != 0 or not sel.stdout.strip():
            raise RuntimeError("region selection cancelled")
        geometry = sel.stdout.decode().strip()
        m = re.fullmatch(r"-?\d+,-?\d+ (\d+)x(\d+)", geometry)
        if not m:
            raise RuntimeError(f"unexpected region from slurp: {geometry!r}")
        argv += ["-g", geometry] + _scale_args(int(m.group(1)), int(m.group(2)))
    else:
        name, w, h = focused_output()
        argv += ["-o", name] + _scale_args(w, h)
    p = _run(argv + [path], timeout=10)
    if p.returncode != 0:
        raise RuntimeError(f"grim failed: {p.stderr.decode(errors='replace').strip()}")


def png_size(path: str) -> tuple[int, int]:
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return (0, 0)
    w, h = struct.unpack(">II", head[16:24])
    return (w, h)


# ---------------------------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------------------------

@dataclass
class GrantRec:
    id: str
    tab_id: Any
    field_id: Any
    expires_at: float
    turn_id: Optional[str] = None
    used: bool = False
    # Put-side focus tracking (Phase 6): the niri id of the Zen window focused at summon, and the
    # last-focus time of every Zen window then. None = not tracked (tests without browser_app_ids).
    window_id: Any = None
    focus_marks: Optional[dict[Any, Any]] = None


@dataclass
class Held:
    context: dict[str, Any]
    created_at: float
    grant: Optional[GrantRec] = None
    ttl: float = CONTEXT_TTL


@dataclass
class Daemon:
    hermes_uid: int
    suzu_uid: int = field(default_factory=os.getuid)
    capture_dir: str = "/run/reika/captures"
    capture_gid: int = -1
    grant_actions: frozenset[str] = frozenset({"refine", "rewrite"})
    # Page/draft are captured at summon only when the focused window is one of these (Zen).
    # None = no check (tests). main() sets it from REIKA_BROWSER_APP_IDS.
    browser_app_ids: Optional[frozenset[str]] = None
    extension: Extension = field(default_factory=Extension)
    clock: Callable[[], float] = time.monotonic
    # replaceable desktop access
    get_window: Callable[[], Optional[dict]] = focused_window
    get_selection: Callable[[], Optional[str]] = primary_selection
    get_windows: Callable[[], Optional[list[dict[str, Any]]]] = niri_windows
    ask: Callable[[str], bool] = confirm
    # None = silent (tests); main() sets desktop_notify.
    notify: Callable[[str], None] = lambda text: None
    capture: Callable[[str, bool], None] = grim_capture

    def __post_init__(self) -> None:
        self._lock = threading.Lock()
        self._confirm_lock = threading.Lock()
        self._held: Optional[Held] = None
        self._grant: Optional[GrantRec] = None
        self._recent_grants: list[str] = []  # ids replaced or cancelled, newest last
        self._next_capture_at = float("-inf")
        self._read_lock = threading.Lock()
        self._next_read_at = float("-inf")

    # -- roles ------------------------------------------------------------------------------
    def role_of(self, uid: int) -> Optional[str]:
        if uid == self.suzu_uid:
            return "suzu"
        if uid == self.hermes_uid:
            return "hermes"
        return None

    # -- suzu side --------------------------------------------------------------------------
    def summon(self, body: dict[str, Any]) -> dict[str, Any]:
        action = body.get("action") if isinstance(body.get("action"), str) else None
        ctx: dict[str, Any] = {"captured_at": time.time()}
        if action:
            ctx["action"] = action
        w = self.get_window()
        if w is not None:
            ctx["window"] = w
        text = action not in NO_TEXT_ACTIONS
        # Suzu, 2026-12-14 (review H2): refine works on the draft, never on a selection.
        want_selection = text and action not in self.grant_actions
        snap = None
        # Only what Suzu is looking at: no page when another app is focused.
        browser_focused = self.browser_app_ids is None or (w is not None and w.get("app_id") in self.browser_app_ids)
        try:
            snap = self.extension.snapshot() if browser_focused else None
        except Exception as err:  # the extension must never break a summon
            log.warning("extension snapshot failed: %s", err)
        if isinstance(snap, dict) and snap.get("focused") is not True:
            # The extension's tab is not in the focused Zen window (e.g. Suzu is in a private
            # window, which the extension cannot see): it is not what Suzu is looking at (review M3).
            snap = None
        if isinstance(snap, dict):
            ctx["page"] = {"url": snap.get("url"), "title": snap.get("title")}
            # Suzu, 2026-12-14 (review H2): in Zen only the tab's own selection counts, an empty one
            # included. Wayland's primary selection outlives a deselect: it is the last highlight in
            # any app, maybe hours old.
            if want_selection and isinstance(snap.get("selection"), str) and meaningful(snap["selection"]):
                ctx["selection"] = snap["selection"][:SELECTION_CAP]
            if text and isinstance(snap.get("draft"), str):
                ctx["draft"] = snap["draft"][:SELECTION_CAP]
        elif want_selection and (sel := self.get_selection()) is not None and meaningful(sel):
            # Outside Zen (or Zen without a usable extension view): the primary selection. reika-ctl
            # shows an excerpt in the chat title so a stale one is visible.
            ctx["selection"] = sel
        grant = None
        if action in self.grant_actions and isinstance(snap, dict) \
                and snap.get("tab_id") is not None and snap.get("field_id") is not None:
            grant = GrantRec(id=secrets.token_hex(16), tab_id=snap["tab_id"], field_id=snap["field_id"],
                             expires_at=self.clock() + GRANT_TTL)
            if self.browser_app_ids is not None:
                wins = self._browser_windows()
                focused = [x for x in wins or [] if x["focused"]]
                if not focused:
                    grant = None  # cannot tell which Zen window this is: no grant rather than a loose one
                else:
                    grant.window_id = focused[0]["id"]
                    grant.focus_marks = {x["id"]: x["focus_ts"] for x in wins or []}
        with self._lock:
            self._retire_grant()  # a new summon replaces any older grant
            self._held = Held(context=ctx, created_at=self.clock(), grant=grant,
                              ttl=CONTEXT_TTL if action else SUMMON_CONTEXT_TTL)
            self._grant = grant
        out: dict[str, Any] = {"held": True, "grant": grant is not None,
                               "fields": sorted(k for k in ctx if k != "captured_at")}
        if isinstance(ctx.get("selection"), str):
            out["selection_excerpt"] = " ".join(ctx["selection"].split())[:EXCERPT_CHARS]
        return out

    def cancel(self, body: dict[str, Any]) -> dict[str, Any]:
        """reika-ctl gave up after /summon (no grant for refine, capture cancelled, backend down):
        drop the held context and its grant, so they never reach an unrelated chat (review M4)."""
        with self._lock:
            held, self._held = self._held, None
            if held is not None and held.grant is not None and held.grant is self._grant:
                self._retire_grant()
                self._grant = None
        return {"cancelled": held is not None}

    def _retire_grant(self) -> None:
        """Caller holds _lock. Remember the current grant's id: a turn may still try to use it."""
        if self._grant is not None:
            self._recent_grants = (self._recent_grants + [self._grant.id])[-RECENT_GRANTS:]

    def user_capture(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """Suzu pressed Mod+A / Mod+Shift+A: capture now, no dialog — the key press is consent.
        The image is held with the summon context; reika-guard names it in the chat turn."""
        try:
            path = self._capture_file(region=bool(body.get("region")))
        except RuntimeError as err:
            if str(err) == "region selection cancelled":
                return 409, {"cancelled": True}  # Esc in slurp: reika-ctl stops quietly (review L3)
            return 500, {"error": str(err)}
        w, h = png_size(path)
        with self._lock:
            held = self._held if self._held and self._fresh(self._held) else None
            ctx = held.context if held else {"captured_at": time.time()}
            ctx["image"] = {"path": path, "width": w, "height": h}
            self._held = Held(context=ctx, created_at=self.clock(), grant=held.grant if held else None,
                              ttl=held.ttl if held else CONTEXT_TTL)
        return 200, {"held": True, "path": path}

    # -- hermes side ------------------------------------------------------------------------
    def _fresh(self, held: Held) -> bool:
        return self.clock() - held.created_at < held.ttl

    def take_context(self, body: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            held, self._held = self._held, None
        if held is None or not self._fresh(held):
            return {}
        out: dict[str, Any] = {"context": held.context}
        g = held.grant
        if g is not None and not g.used and self.clock() < g.expires_at:
            turn = body.get("turn_id")
            g.turn_id = turn if isinstance(turn, str) and turn else None
            out["grant"] = {"id": g.id, "expires_in": round(g.expires_at - self.clock(), 1)}
        return out

    def _read(self, fn: Callable[[], dict[str, Any]]) -> tuple[int, dict[str, Any]]:
        if not self._read_lock.acquire(blocking=False):
            return 429, {"error": "another browser read is in progress"}
        try:
            wait = self._next_read_at - self.clock()
            if wait > 0:
                return 429, {"error": f"too soon after the last browser read; retry in {int(wait) + 1} s"}
            self._next_read_at = self.clock() + READ_MIN_GAP
            return 200, fn()
        finally:
            self._read_lock.release()

    def get_page(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        # Active tab only; caller-supplied tab ids are ignored (no reading background tabs).
        return self._read(self.extension.get_page)

    def get_draft(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        return self._read(self.extension.get_draft)

    def put_draft(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """Replace the draft — only with a live grant, and only if the extension reports that the
        tab and field focused NOW are the ones captured at summon. Caller-supplied tab/field ids
        are ignored: the caller may be the agent's own terminal."""
        text = body.get("text")
        if not isinstance(text, str):
            return 400, {"error": "text is required"}
        try:
            now = self.extension.snapshot()
        except Exception as err:
            log.warning("extension snapshot failed: %s", err)
            now = None
        with self._lock:
            g = self._grant
            ok, why = self._grant_ok(g, body, now)
            if not ok:
                log.warning("put_draft refused: %s", why)
                gid = body.get("grant_id")
                if g is not None and gid == g.id:
                    # Only for real grants, so a hermes-uid caller with a wrong id can't spam Suzu.
                    self.notify(f"Reika's version was NOT put in the box ({why}). Copy it from the chat.")
                elif isinstance(gid, str) and gid in self._recent_grants:
                    # Review M1: a newer summon replaced (or a failed action cancelled) this grant.
                    self._recent_grants.remove(gid)  # once per grant
                    self.notify("Reika's version was NOT put in the box (a newer summon replaced it). "
                                "Copy it from the chat.")
                return 403, {"error": f"refused: {why}"}
            assert g is not None
            g.used = True  # consumed even if the extension then fails: one attempt per grant
        try:
            out = self.extension.put_draft(g.tab_id, g.field_id, text)
        except ExtensionUnavailable as err:
            self.notify(f"Reika's version was NOT put in the box (Zen not reachable). Copy it from the chat.")
            return 503, {"error": str(err)}
        except Exception as err:
            self.notify(f"Reika's version was NOT put in the box ({err}). Copy it from the chat.")
            raise
        self.notify("Reika put her version in the box. Nothing was posted; the Reika button can restore yours.")
        return 200, out

    def _grant_ok(self, g: Optional[GrantRec], body: dict[str, Any],
                  now: Optional[dict[str, Any]]) -> tuple[bool, str]:
        if g is None:
            return False, "no summon grant"
        if body.get("grant_id") != g.id:
            return False, "grant id does not match"
        if g.used:
            return False, "grant already used"
        if self.clock() >= g.expires_at:
            return False, "grant expired"
        if g.turn_id is None or body.get("turn_id") != g.turn_id:
            return False, "different turn"
        if not isinstance(now, dict):
            return False, "cannot see the focused tab"
        if g.focus_marks is not None:
            # Phase 6 (Suzu, 2026-12-09): Zen need not be focused now (the Hermes composer usually is),
            # but no OTHER Zen window may have been focused since the summon, private ones included —
            # niri sees those, the extension does not (review M3, put side).
            why = self._zen_focus_changed(g)
            if why:
                return False, why
        elif now.get("focused") is not True:
            return False, "Zen window not focused"
        if now.get("tab_id") != g.tab_id:
            return False, "different tab"
        if now.get("field_id") != g.field_id:
            return False, "different field"
        return True, ""

    def _browser_windows(self) -> Optional[list[dict[str, Any]]]:
        wins = self.get_windows()
        if wins is None:
            return None
        return [w for w in wins if self.browser_app_ids is None or w.get("app_id") in self.browser_app_ids]

    def _zen_focus_changed(self, g: GrantRec) -> str:
        wins = self._browser_windows()
        if wins is None:
            return "cannot see the window list"
        if not any(w["id"] == g.window_id for w in wins):
            return "the Zen window from the summon is gone"
        marks = g.focus_marks or {}
        for w in wins:
            if w["id"] == g.window_id or w["focus_ts"] is None:
                continue
            if w["id"] not in marks or marks[w["id"]] is None or w["focus_ts"] > marks[w["id"]]:
                return "another Zen window was focused after the summon"
        return ""

    def agent_capture(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        reason = body.get("reason") if isinstance(body.get("reason"), str) else ""
        reason = " ".join(reason.split())[:300] or "(no reason given)"
        if not self._confirm_lock.acquire(blocking=False):
            return 409, {"error": "another capture request is waiting for Suzu"}
        try:
            wait = self._next_capture_at - self.clock()
            if wait > 0:
                return 429, {"error": f"too soon after the last request; retry in {int(wait) + 1} s"}
            self._next_capture_at = self.clock() + CAPTURE_MIN_GAP
            if not self.ask("Reika asks to take a screenshot of your whole screen.\n\n"
                            f"Reason (text written by Reika, not by the system): {reason}"):
                self._next_capture_at = self.clock() + CAPTURE_DENY_COOLDOWN
                return 403, {"error": "Suzu declined (or did not answer in time)"}
            path = self._capture_file(region=False)
        except RuntimeError as err:
            return 500, {"error": str(err)}
        finally:
            self._confirm_lock.release()
        w, h = png_size(path)
        return 200, {"path": path, "width": w, "height": h}

    # -- captures ---------------------------------------------------------------------------
    def _capture_file(self, region: bool) -> str:
        os.makedirs(self.capture_dir, mode=0o750, exist_ok=True)
        if self.capture_gid >= 0:
            os.chown(self.capture_dir, -1, self.capture_gid)
        os.chmod(self.capture_dir, 0o750)
        self._prune_captures()
        path = os.path.join(self.capture_dir, f"{int(time.time())}-{secrets.token_hex(4)}.png")
        old = os.umask(0o137)
        try:
            self.capture(path, region)
        finally:
            os.umask(old)
        if self.capture_gid >= 0 and os.path.exists(path):
            os.chown(path, -1, self.capture_gid)
            os.chmod(path, 0o640)
        if not os.path.exists(path):
            raise RuntimeError("capture produced no file")
        return path

    def _prune_captures(self) -> None:
        if not os.path.isdir(self.capture_dir):
            return
        now = time.time()
        try:
            for name in os.listdir(self.capture_dir):
                p = os.path.join(self.capture_dir, name)
                if name.endswith(".png") and now - os.stat(p).st_mtime > CAPTURE_KEEP:
                    os.unlink(p)
        except OSError as err:
            log.warning("prune captures: %s", err)

    # -- routing ----------------------------------------------------------------------------
    def routes(self) -> dict[str, tuple[str, Callable[[dict], Any]]]:
        def ok(fn):
            return lambda b: (200, fn(b))
        return {
            "/status": ("suzu", lambda b: (200, {"ok": True, "extension": self.extension.connected()})),
            "/summon": ("suzu", ok(self.summon)),
            "/summon/cancel": ("suzu", ok(self.cancel)),
            "/screen/user_capture": ("suzu", self.user_capture),
            "/context/take": ("hermes", ok(self.take_context)),
            "/screen/capture": ("hermes", self.agent_capture),
            "/browser/get_page": ("hermes", self.get_page),
            "/browser/get_draft": ("hermes", self.get_draft),
            "/browser/put_draft": ("hermes", self.put_draft),
        }

    def handle(self, uid: int, path: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        self._prune_captures()  # every request, so old screenshots never outlive CAPTURE_KEEP by much
        role = self.role_of(uid)
        if role is None:
            return 403, {"error": "unknown caller"}
        route = self.routes().get(path)
        if route is None:
            return 404, {"error": "no such endpoint"}
        need, fn = route
        if role != need:
            return 403, {"error": f"endpoint is for the {need} side"}
        try:
            return fn(body)
        except ExtensionUnavailable as err:
            return 503, {"error": str(err)}
        except ExtensionRefused as err:
            return 409, {"error": str(err)}
        except RuntimeError as err:
            return 500, {"error": str(err)}


# ---------------------------------------------------------------------------------------------
# HTTP over a Unix socket
# ---------------------------------------------------------------------------------------------

def peer_uid(sock: socket.socket) -> int:
    creds = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    _pid, uid, _gid = struct.unpack("3i", creds)
    return uid


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "reika-desktopd"
    daemon: Daemon  # set on the class by make_server
    timeout = REQUEST_TIMEOUT  # socket timeout per connection: no slowloris

    def address_string(self) -> str:  # Unix sockets have no client address
        return "unix"

    def log_message(self, fmt: str, *args: Any) -> None:
        log.info("%s", fmt % args)

    def _send(self, status: int, data: dict[str, Any]) -> None:
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        self._send(405, {"error": "POST only"})

    def do_POST(self) -> None:
        uid = peer_uid(self.connection)
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._send(400, {"error": "bad Content-Length"})
        if length < 0 or length > BODY_CAP:
            return self._send(413, {"error": "body too large"})
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self._send(400, {"error": "bad JSON"})
        if not isinstance(body, dict):
            return self._send(400, {"error": "JSON object expected"})
        status, data = self.daemon.handle(uid, self.path, body)
        self._send(status, data)


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """Connections are capped PER ROLE, so a hermes-uid process holding its whole pool can never
    lock Suzu out of /summon or Mod+A (review follow-up A). Unknown uids are dropped at accept."""
    daemon_threads = True
    roles: Callable[[int], Optional[str]] = staticmethod(lambda uid: None)

    def __init__(self, *a: Any, **kw: Any) -> None:
        super().__init__(*a, **kw)
        self._slots = {"suzu": threading.BoundedSemaphore(MAX_CONNECTIONS // 2),
                       "hermes": threading.BoundedSemaphore(MAX_CONNECTIONS // 2)}

    def _pool(self, request: Any) -> Optional[threading.BoundedSemaphore]:
        try:
            role = self.roles(peer_uid(request))
        except OSError:
            return None
        return self._slots.get(role) if role else None

    def process_request(self, request: Any, client_address: Any) -> None:
        pool = self._pool(request)
        if pool is None or not pool.acquire(blocking=False):
            log.warning("connection refused (unknown caller or pool full)")
            self.shutdown_request(request)
            return
        try:
            threading.Thread(target=self._serve, args=(request, client_address, pool), daemon=True).start()
        except Exception:
            pool.release()
            self.shutdown_request(request)
            raise

    def _serve(self, request: Any, client_address: Any, pool: threading.BoundedSemaphore) -> None:
        try:
            self.process_request_thread(request, client_address)
        finally:
            pool.release()


def make_server(daemon: Daemon, path: str, group_gid: int = -1) -> Server:
    if os.path.exists(path):
        if not stat.S_ISSOCK(os.lstat(path).st_mode):
            raise SystemExit(f"{path} exists and is not a socket")
        os.unlink(path)
    handler = type("BoundHandler", (Handler,), {"daemon": daemon})
    old = os.umask(0o117)  # socket created 0660, never briefly world-accessible
    try:
        srv = Server(path, handler)
        srv.roles = daemon.role_of
    finally:
        os.umask(old)
    if group_gid >= 0:
        os.chown(path, -1, group_gid)
    os.chmod(path, 0o660)
    return srv


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    sock_path = os.environ.get("REIKA_DESKTOPD_SOCKET", "/run/reika/desktopd.sock")
    hermes_user = os.environ.get("REIKA_HERMES_USER", "hermes")
    hermes_uid = pwd.getpwnam(hermes_user).pw_uid
    gid = grp.getgrnam(os.environ.get("REIKA_HERMES_GROUP", hermes_user)).gr_gid
    actions = frozenset(a for a in os.environ.get("REIKA_GRANT_ACTIONS", "refine,rewrite").split(",") if a)
    browsers = frozenset(a for a in os.environ.get("REIKA_BROWSER_APP_IDS", "zen-beta,zen").split(",") if a)
    ext_path = os.environ.get("REIKA_EXTENSION_SOCKET", "/run/reika/extension.sock")
    bridge = ExtensionBridge(ext_path, os.getuid())
    ext_sock = bridge.listen()
    threading.Thread(target=bridge.serve_forever, args=(ext_sock,), daemon=True, name="extension").start()
    d = Daemon(hermes_uid=hermes_uid, capture_dir=os.environ.get("REIKA_CAPTURE_DIR", "/run/reika/captures"),
               capture_gid=gid, grant_actions=actions, browser_app_ids=browsers, extension=bridge,
               notify=desktop_notify)
    srv = make_server(d, sock_path, gid)
    log.info("listening on %s (suzu uid %d, hermes uid %d); extension link on %s", sock_path, d.suzu_uid,
             hermes_uid, ext_path)
    try:
        srv.serve_forever()
    finally:
        for p in (sock_path, ext_path):
            try:
                os.unlink(p)
            except OSError:
                pass


if __name__ == "__main__":
    main()
