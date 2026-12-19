"""reika-ctl — Suzu's client for summon, quick actions (Phase 6) and gaming mode.

Runs as Suzu. Talks to these, all local:
  - reika-desktopd on its Unix socket (summon context, key-press captures), as before;
  - the Hermes desktop backend's /api/ws, with the desktop app's own session token
    (~/.config/Hermes/connection.json, written by the app's launcher; never printed);
  - llama-swap and its container (gaming mode, model checks).

  reika-ctl summon                 capture context, focus the Hermes app; Suzu types (Mod+G)
  reika-ctl summon --action <id>   capture, start a new chat with the action, show it in the app
  reika-ctl capture [--region]     key-press capture only (held with the summon context)
  reika-ctl status
  reika-ctl gpu-free | gpu-back    gaming mode: park `deep` and free the GPU / bring it back

The system-wide knob commands (volume, mic-gain, brightness, displays-toggle) never reach this file:
the wrapper in default.nix sends them to system-controls.sh.

A quick action: POST /summon {action} (+ /screen/user_capture for looks) → session.create →
command.dispatch of the action's skill (when it has one) → prompt.submit → `hermes-desktop
hermes://open/<id>` + niri focus → stay connected until the turn ends, so the session never has
zero clients while the app attaches. This client never sends `client.capabilities`, so Hermes never
routes approvals or other server→client requests to it: the app answers them.
"""
from __future__ import annotations

import asyncio
import fcntl
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.parse
from dataclasses import dataclass
from typing import Any, Optional

SOCK = os.environ.get("REIKA_DESKTOPD_SOCKET", "/run/reika/desktopd.sock")
CONN = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "Hermes", "connection.json")
APP_ID = "hermes"
PROVIDER = "llama-swap"  # Hermes provider name of the local models (modules/ai/hermes/default.nix)
T0 = time.monotonic()  # process start ≈ the key press: Gate 6 timings count from here (review M5)
# llama-swap on host loopback (modules/ai/companion/docker-compose.yml); the same base_url Hermes uses.
LLAMA_SWAP = os.environ.get("REIKA_LLAMA_SWAP", "http://127.0.0.1:8080")
LOCK_DIR = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
# Timings of every quick action (no content: action, effort, timings, status), so real key presses
# count as Gate 6 measurements (review M5).
# Gaming mode. llama-swap reads its config through the `active` symlink (bind-mounted by the compose file);
# default.nix sets all three paths.
LLAMA_ACTIVE = os.environ.get("REIKA_LLAMA_ACTIVE", "")
LLAMA_GPU_CONFIG = os.environ.get("REIKA_LLAMA_GPU_CONFIG", "")
LLAMA_CPU_CONFIG = os.environ.get("REIKA_LLAMA_CPU_CONFIG", "")
LLAMA_CONTAINER = "companion-llama-swap-1"
LLAMA_UP_WAIT = 60.0  # llama-swap answering again after its restart
RUNS_LOG = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
                        "reika-ctl", "runs.jsonl")
WINDOW_WAIT = 10.0  # the app is running: its window is there or appears at once
WINDOW_WAIT_LAUNCH = 30.0  # this press started the app: a cold Electron start (review M6)
READY_NOTICE_AFTER = 20.0  # a turn longer than this says "ready" if Hermes is not focused (review L1)
RESULT_RE = re.compile(r"<result>(.*?)</result>", re.S)
TURN_WAIT = 600  # seconds to stay attached; an approval can keep a turn waiting for Suzu


@dataclass(frozen=True)
class Action:
    label: str  # what Suzu reads: notifications, chat title (OpenDeck LCD wording)
    prompt: str
    skill: Optional[str] = None
    capture: Optional[str] = None  # "screen" | "region"
    model: Optional[str] = None  # chat model override (llama-swap name); None = Hermes' default (`fast`)
    needs_grant: bool = False  # refine: no Zen text box at summon → stop before any chat (review H3)
    copy_result: bool = False  # polish: put the last <result> on the clipboard (Suzu, 2026-12-14, review M2)
    # Suzu, 2026-12-14: writing actions use this model when `deep` is already loaded and ready (much
    # better writing); they never load it. Otherwise `fast`. `deep-quick` = the same deep process with
    # thinking off (llama-swap.yaml setParamsByID).
    warm_model: Optional[str] = None
    reasoning: Optional[str] = None  # per-chat effort; beats Hermes' reasoning_overrides (agent_factory.py:694)


# Prompts from Clawd's quick actions (src/shared/quick-actions.ts @ 21248d9b, MIT), adapted.
ACTIONS: dict[str, Action] = {
    "refine": Action(
        label="Refine",
        skill="comment-refine",
        prompt="Refine what I am writing in the text box on this page, in the context of the page: fix grammar, "
               "capitalisation and spelling, make it clear and natural, keep my voice.",
        needs_grant=True, warm_model="deep",  # deep at low: 12 s vs fast 21 s (runs.jsonl)
        # Suzu, 2026-12-14 A/B (polish, 3 runs each): low read best; same time as high on fast (~11 s).
        reasoning="low"),
    "polish": Action(
        label="Polish",
        skill="writing-polish",
        prompt="Polish the selected text: clearer and more natural, correct grammar, capitalisation and spelling, "
               "same meaning and voice.",
        # deep at low thought 700-1,500 tokens per polish (44-110 s): thinking off instead.
        copy_result=True, warm_model="deep-quick", reasoning="low"),
    "research": Action(
        label="Research",
        skill="web-research",
        prompt="Research the text I selected. If nothing is selected, research the topic of the page I am on.",
        # Suzu, 2026-12-09: on `fast` the skill took up to 539 s and 9 approvals and never listed sources.
        model="deep"),
    # Suzu, 2026-12-12: looks run on `deep` end to end — it sees the capture natively (vision_analyze fast
    # path, supports_vision in the Hermes module). On `fast` it was fast → deep describes → fast answers: 137 s.
    "look": Action(label="Look", capture="screen", prompt="Briefly tell me what I am looking at on my screen.",
                   model="deep"),
    "look-region": Action(label="Look at region", capture="region",
                          prompt="Briefly tell me what is in the part of my screen I selected.", model="deep"),
}
DEFAULT_MODEL = "fast"  # Hermes' default chat model (modules/ai/hermes/default.nix)
WARM_MODEL = "deep"
# llama-swap names that ride on another model's process; /v1/models and /running list only the base.
BASE_MODEL = {"deep-quick": "deep"}


class CtlError(Exception):
    """Ends reika-ctl with a desktop notification. `str(err)` is for Suzu: plain words, no codes;
    `detail` goes to stderr only (review L6)."""
    def __init__(self, message: str, detail: str = ""):
        super().__init__(message)
        self.detail = detail


class Cancelled(Exception):
    """Suzu cancelled (Esc in slurp): stop quietly."""


# -- reika-desktopd -------------------------------------------------------------------------------

class _UnixHTTP(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float):
        super().__init__("reika", timeout=timeout)
        self._path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self._path)


def desktopd(path: str, body: dict[str, Any], timeout: float = 90) -> dict[str, Any]:
    conn = _UnixHTTP(SOCK, timeout)
    try:
        conn.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
        resp = conn.getresponse()
        data = resp.read().decode(errors="replace")
    except OSError as err:
        raise CtlError("The Reika desktop service is not running.", f"reika-desktopd: {err}") from err
    finally:
        conn.close()
    if resp.status == 409 and '"cancelled"' in data:
        raise Cancelled(path)
    if resp.status != 200:
        raise CtlError(f"The Reika desktop service refused the request ({path}).",
                       f"reika-desktopd {path}: HTTP {resp.status} {data.strip()[:200]}")
    return json.loads(data) if data.strip() else {}


def cancel_hold() -> None:
    """Drop the held summon context + grant after a failure, so they never reach another chat."""
    try:
        desktopd("/summon/cancel", {}, timeout=5)
    except (CtlError, Cancelled) as err:
        print(f"reika-ctl: could not clear the summon context: {err}", file=sys.stderr)


# -- desktop app ----------------------------------------------------------------------------------

def _niri_json(*args: str) -> Any:
    try:
        out = subprocess.run(["niri", "msg", "-j", *args], capture_output=True, text=True, timeout=5)
        return json.loads(out.stdout) if out.returncode == 0 and out.stdout.strip() else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


def hermes_window() -> Optional[int]:
    for w in _niri_json("windows") or []:
        if isinstance(w, dict) and w.get("app_id") == APP_ID:
            return int(w["id"])
    return None


def hermes_focused() -> bool:
    w = _niri_json("focused-window")
    return isinstance(w, dict) and w.get("app_id") == APP_ID


def show_app(stored_id: Optional[str] = None) -> bool:
    """Point the app at a chat (deep link through its single-instance relaunch; starts it if it is not
    running) and focus its window. Focus comes from niri: Electron cannot raise itself on Wayland.
    False = no window in time (the caller decides whether that is an error)."""
    launching = hermes_window() is None
    if stored_id is not None or launching:
        argv = ["hermes-desktop"] + ([f"hermes://open/{stored_id}"] if stored_id else [])
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    deadline = time.monotonic() + (WINDOW_WAIT_LAUNCH if launching else WINDOW_WAIT)
    while time.monotonic() < deadline:
        if (wid := hermes_window()) is not None:
            subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(wid)], timeout=5, check=False)
            return True
        time.sleep(0.25)
    return False


# -- Hermes desktop backend -----------------------------------------------------------------------

def backend_ws_url() -> str:
    try:
        with open(CONN) as f:
            remote = json.load(f)["remote"]
        token = remote["token"]["value"]
        base = urllib.parse.urlsplit(remote["url"])
    except (OSError, KeyError, TypeError, ValueError) as err:
        raise CtlError(f"cannot read the desktop connection ({CONN}): start the Hermes app once") from err
    if base.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise CtlError(f"desktop backend is not local ({base.hostname}); refusing to send the token there")
    return f"ws://{base.netloc}/api/ws?" + urllib.parse.urlencode({"token": token})


class Rpc:
    def __init__(self, ws: Any):
        self.ws, self.n = ws, 0

    async def call(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self.n += 1
        rid = f"reika-ctl-{self.n}"
        await self.ws.send(json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}))
        while True:
            frame = json.loads(await asyncio.wait_for(self.ws.recv(), timeout=30))
            if frame.get("id") == rid:
                if "error" in frame:
                    err = frame["error"]
                    raise CtlError(f"Hermes refused the request ({method}).",
                                   f"{method}: {err.get('message', err) if isinstance(err, dict) else err}")
                return frame.get("result") or {}


async def run_action(name: str, action: Action, log=print, state: Optional[dict[str, Any]] = None,
                     title: Optional[str] = None, reasoning: Optional[str] = None,
                     model: Optional[str] = None) -> dict[str, Any]:
    """`state["submitted"]` turns True once the prompt is in: after that, failing must not drop the
    held context (the turn may still be taking it)."""
    import websockets  # only quick actions need it

    state = {} if state is None else state
    try:
        async with websockets.connect(backend_ws_url(), max_size=None, open_timeout=10) as ws:
            return await _drive(name, action, Rpc(ws), ws, log, state, title, reasoning, model or action.model)
    except CtlError:
        raise
    except (OSError, asyncio.TimeoutError, KeyError, ValueError,
            websockets.exceptions.WebSocketException) as err:
        detail = f"{type(err).__name__}: {err}"
        if state.get("submitted"):
            raise CtlError(f"{action.label}: lost the connection to Hermes while Reika was working. "
                           "The chat may still finish in the app.", detail) from err
        raise CtlError("The Hermes backend is not reachable. Is the Hermes app running?", detail) from err


async def _drive(name: str, action: Action, rpc: Rpc, ws: Any, log, state: dict[str, Any],
                 title: Optional[str], reasoning: Optional[str], model: Optional[str]) -> dict[str, Any]:
    stamp = lambda: round(time.monotonic() - T0, 2)  # noqa: E731  (from the key press)
    params: dict[str, Any] = {"model": model, "provider": PROVIDER} if model else {}
    if reasoning:
        params["reasoning_effort"] = reasoning  # Gate 6 A/B (review L8); per chat, no config write
    created = await rpc.call("session.create", params)
    sid = created["session_id"]
    stored = created.get("stored_session_id") or sid
    text = action.prompt
    if action.skill:
        res = await rpc.call("command.dispatch", {"session_id": sid, "name": action.skill, "arg": action.prompt})
        if res.get("type") != "skill" or not isinstance(res.get("message"), str):
            raise CtlError(f"{action.label}: Reika's {action.skill} skill is not installed.",
                           f"command.dispatch → {res.get('type')!r}")
        text = res["message"]
    await rpc.call("prompt.submit", {"session_id": sid, "text": text, "title_preview": (title or action.label)[:80]})
    state["submitted"] = True
    submitted = stamp()
    log(f"[{submitted}] {name}: submitted to {stored}")
    # The window wait runs beside the event stream, so it never delays the timings (review M5) and a
    # slow app start never detaches the client mid-turn (review M6).
    shown = asyncio.ensure_future(asyncio.to_thread(show_app, stored))
    warned = False
    first = first_text = end = status = None
    final = ""
    deadline = time.monotonic() + TURN_WAIT
    while time.monotonic() < deadline:
        if shown.done() and not warned and not shown.result():
            warned = True
            notify(f"{action.label}: Reika is working, but the Hermes window did not appear. "
                   "Open the Hermes app to see the chat.")
        try:
            frame = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
        except asyncio.TimeoutError:
            continue
        p = frame.get("params") or {}
        if frame.get("method") != "event" or p.get("session_id") != sid:
            continue
        kind = p.get("type")
        if first is None and kind in ("message.delta", "thinking.delta", "reasoning.delta"):
            first = stamp()
        if first_text is None and kind == "message.delta":
            first_text = stamp()
        if kind in ("message.complete", "error"):
            end = kind
            payload = p.get("payload") if isinstance(p.get("payload"), dict) else {}
            status = payload.get("status") if kind == "message.complete" else "error"
            final = payload.get("text") if isinstance(payload.get("text"), str) else ""
            break
    total = stamp()
    log(f"[{total}] {name}: first token {first} s, first text {first_text} s, end {end} ({status})")
    if not await shown and not warned:  # a fast turn can end before the window wait does
        notify(f"{action.label}: the Hermes window did not appear. Open the Hermes app to see the chat.")
    finish(action, end, status, final, total)
    return {"session": stored, "model": model or DEFAULT_MODEL, "submitted_s": submitted, "first_token_s": first, "first_text_s": first_text,
            "end": end, "status": status, "total_s": total}


def finish(action: Action, end: Optional[str], status: Optional[str], text: str, total: float) -> None:
    """Tell Suzu how the turn ended when he may not be looking at the chat."""
    if end is None:
        notify(f"{action.label}: still running after {TURN_WAIT // 60} minutes. See the chat in Hermes.")
        return
    if status not in (None, "complete"):
        notify(f"{action.label}: the turn ended with an error. See the chat in Hermes.")
        return
    found = [r.strip() for r in RESULT_RE.findall(text or "") if r.strip()]
    if len(found) > 1 and (action.copy_result or action.needs_grant):
        # reika-guard writes nothing in this case; polish copies nothing (Suzu, 2026-12-14).
        what = "copied" if action.copy_result else "put in your box"
        notify(f"{action.label}: Reika gave more than one version, so nothing was {what}. "
               "Pick the one you want in the chat.")
        return
    if action.copy_result:
        if found and copy_text(found[0]):
            notify(f"{action.label}: the text is on your clipboard. Paste it where you want it.")
        else:
            notify(f"{action.label}: nothing to copy automatically. Copy it from the chat in Hermes.")
        return
    if total >= READY_NOTICE_AFTER and not hermes_focused():
        notify(f"{action.label}: Reika's answer is ready in Hermes.")


def copy_text(text: str) -> bool:
    try:
        return subprocess.run(["wl-copy", "--type", "text/plain"], input=text.encode(), timeout=5,
                              check=False).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _llama_get(path: str) -> Any:
    u = urllib.parse.urlsplit(LLAMA_SWAP)
    try:
        conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=5)
        conn.request("GET", path)
        resp = conn.getresponse()
        data = json.loads(resp.read()) if resp.status == 200 else None
        conn.close()
    except (OSError, ValueError) as err:
        raise CtlError("Reika's local models (llama-swap) are not reachable. Is the companion stack up?",
                       f"llama-swap {path}: {err}") from err
    return data


def require_model(model: str) -> None:
    """Fail before any capture or chat when llama-swap cannot load `model` at all.

    Gaming mode (`reika-ctl gpu-free`) swaps llama-swap to its CPU config, where `deep` does not
    exist, so a deep action would end in a bare 404 inside the chat (Suzu, 2026-12-14: warn instead).
    A listed but unloaded model is fine: llama-swap loads it on demand."""
    data = _llama_get("/v1/models")
    ids = {m.get("id") for m in (data or {}).get("data") or [] if isinstance(m, dict)}
    if not ids:
        raise CtlError("Reika's local models (llama-swap) listed no model. Is the companion stack up?")
    if model not in ids:
        if model == "deep":
            raise CtlError("The GPU is freed (gaming mode), so the deep model cannot load. "
                           "Run `reika-ctl gpu-back` first, then try again.")
        raise CtlError(f"Reika's `{model}` model is missing from llama-swap. Check the companion stack.")


def model_loaded(model: str, unknown: bool = True) -> bool:
    """`unknown` is the answer when llama-swap cannot be asked."""
    try:
        data = _llama_get("/running")
    except CtlError:
        return unknown
    return any(isinstance(r, dict) and r.get("model") == model and r.get("state") == "ready"
               for r in (data or {}).get("running") or [])


# -- gaming mode ----------------------------------------------------------------------------------

def _point_active(target: str) -> None:
    """Swap the symlink in one step, so it never goes missing."""
    tmp = f"{LLAMA_ACTIVE}.reika-ctl"
    if os.path.lexists(tmp):
        os.unlink(tmp)
    os.symlink(target, tmp)
    os.replace(tmp, LLAMA_ACTIVE)


def _restart_llama_swap() -> None:
    try:
        done = subprocess.run(["docker", "restart", LLAMA_CONTAINER], capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise CtlError("Could not restart Reika's local models.", f"docker restart: {err}") from err
    if done.returncode != 0:
        raise CtlError("Could not restart Reika's local models. Is the companion stack up?",
                       f"docker restart: {done.stderr.strip()[:200]}")


def _wait_llama_models() -> set[str]:
    deadline = time.monotonic() + LLAMA_UP_WAIT
    while True:
        try:
            ids = {m.get("id") for m in (_llama_get("/v1/models") or {}).get("data") or [] if isinstance(m, dict)}
            if ids:
                return ids
        except CtlError:
            pass
        if time.monotonic() >= deadline:
            raise CtlError("Reika's local models did not come back after the restart.",
                           f"no models from {LLAMA_SWAP} in {LLAMA_UP_WAIT:.0f} s")
        time.sleep(0.5)


def switch_gpu(free: bool) -> None:
    """Point llama-swap at its CPU config (no `deep`: the GPU is free) or back at the GPU one, and
    restart only that container. Hermes keeps its conversations."""
    target = LLAMA_CPU_CONFIG if free else LLAMA_GPU_CONFIG
    if not (LLAMA_ACTIVE and target):
        raise CtlError("Gaming mode is not configured.", "REIKA_LLAMA_* unset: run the installed reika-ctl")
    if not os.path.isfile(target):
        raise CtlError("The local models' configuration file is missing.", target)
    if action_lock("gpu") is None:
        notify("The GPU switch is already running.")
        return
    notify("Freeing the GPU…" if free else "Bringing the GPU models back…")
    try:
        before = os.readlink(LLAMA_ACTIVE)
        _point_active(target)
    except OSError as err:
        raise CtlError("Could not switch the local models' configuration.", str(err)) from err
    try:
        _restart_llama_swap()
    except CtlError:
        _point_active(before)  # or a later restart would switch on its own
        raise
    if (WARM_MODEL in _wait_llama_models()) == free:
        raise CtlError("The local models restarted with the wrong configuration.",
                       f"`{WARM_MODEL}` {'still' if free else 'not'} listed; active → {target}")
    if free:
        notify("The GPU is free. Look and Research need the deep model: "
               "run `reika-ctl gpu-back` when you are done.")
    else:
        notify("The GPU models are back. The deep model loads on its next use.")


# -- CLI ------------------------------------------------------------------------------------------

def notify(msg: str) -> None:
    """One sender name for everything Reika says on the desktop (review L6; the daemon uses it too)."""
    try:
        subprocess.run(["notify-send", "--app-name=Reika", "Reika", msg], timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        pass


def action_lock(name: str) -> Optional[int]:
    """One run per action at a time (review L4). The lock dies with the process."""
    fd = os.open(os.path.join(LOCK_DIR, f"reika-ctl-{name}.lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None
    return fd


def record_run(name: str, reasoning: Optional[str], result: dict[str, Any]) -> None:
    row = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "action": name, "model": result.get("model"),
           "reasoning": reasoning,
           **{k: result.get(k) for k in ("submitted_s", "first_token_s", "first_text_s", "total_s", "end", "status")}}
    try:
        os.makedirs(os.path.dirname(RUNS_LOG), exist_ok=True)
        with open(RUNS_LOG, "a") as f:
            f.write(json.dumps(row) + "\n")
    except OSError as err:
        print(f"reika-ctl: could not record timings: {err}", file=sys.stderr)


USAGE = ("usage: reika-ctl summon [--action <%s> [--reasoning <effort>]] | capture [--region] | status"
         " | gpu-free | gpu-back | volume <ticks> | mic-gain <ticks> | brightness <ticks> | displays-toggle"
         % "|".join(ACTIONS))


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else ""
    if cmd == "status":
        print(json.dumps(desktopd("/status", {})))
        return 0
    if cmd == "capture":
        print(json.dumps(desktopd("/screen/user_capture", {"region": argv[1:] == ["--region"]})))
        return 0
    if cmd in ("gpu-free", "gpu-back") and len(argv) == 1:
        switch_gpu(free=cmd == "gpu-free")
        return 0
    if cmd != "summon":
        print(USAGE, file=sys.stderr)
        return 2
    if len(argv) == 1:
        print(json.dumps(desktopd("/summon", {})))
        if not show_app():
            raise CtlError("The Hermes app did not open. Your context is held for 3 minutes.")
        return 0
    reasoning = None
    if len(argv) == 5 and argv[3] == "--reasoning":
        reasoning, argv = argv[4], argv[:3]
    if len(argv) != 3 or argv[1] != "--action" or argv[2] not in ACTIONS:
        print(f"reika-ctl: unknown action; one of: {', '.join(ACTIONS)}\n{USAGE}", file=sys.stderr)
        return 2
    name, action = argv[2], ACTIONS[argv[2]]
    if action_lock(name) is None:
        notify(f"{action.label} is already running.")
        return 0
    model = action.model or DEFAULT_MODEL
    if action.warm_model and model_loaded(WARM_MODEL, unknown=False):
        model = action.warm_model
    require_model(BASE_MODEL.get(model, model))
    reasoning = reasoning or action.reasoning
    held = desktopd("/summon", {"action": name})
    print(json.dumps(held))
    state: dict[str, Any] = {}
    try:
        if action.needs_grant and not held.get("grant"):
            raise CtlError(f"{action.label}: no text box was focused in Zen. "
                           "Click into your draft and press again.")
        if action.capture:
            print(json.dumps(desktopd("/screen/user_capture", {"region": action.capture == "region"})))
        if model != DEFAULT_MODEL and not model_loaded(BASE_MODEL.get(model, model)):
            notify(f"{action.label}: loading the deep model, about 30 seconds.")
        excerpt = held.get("selection_excerpt")
        title = f"{action.label}: {excerpt}" if isinstance(excerpt, str) and excerpt else action.label
        result = asyncio.run(run_action(name, action, state=state, title=title, reasoning=reasoning,
                                        model=None if model == DEFAULT_MODEL else model))
        print(json.dumps(result))
        record_run(name, reasoning, result)
    except (CtlError, Cancelled):
        if not state.get("submitted"):
            cancel_hold()
        raise
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Cancelled:
        sys.exit(0)
    except CtlError as err:
        print(f"reika-ctl: {err}" + (f" [{err.detail}]" if err.detail else ""), file=sys.stderr)
        notify(str(err))
        sys.exit(1)
    except Exception as err:  # never fail silently from a key press (review H1)
        import traceback
        traceback.print_exc()
        notify(f"Something went wrong ({type(err).__name__}). Run the same reika-ctl command in a terminal "
               "to see the details.")
        sys.exit(1)
