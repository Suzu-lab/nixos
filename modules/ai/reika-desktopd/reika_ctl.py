"""reika-ctl — Suzu's client for summon and quick actions (Phase 6).

Runs as Suzu. Talks to two things, both local:
  - reika-desktopd on its Unix socket (summon context, key-press captures), as before;
  - the Hermes desktop backend's /api/ws, with the desktop app's own session token
    (~/.config/Hermes/connection.json, written by the app's launcher; never printed).

  reika-ctl summon                 capture context, focus the Hermes app; Suzu types (Mod+G)
  reika-ctl summon --action <id>   capture, start a new chat with the action, show it in the app
  reika-ctl capture [--region]     key-press capture only (held with the summon context)
  reika-ctl status

A quick action: POST /summon {action} (+ /screen/user_capture for looks) → session.create →
command.dispatch of the action's skill (when it has one) → prompt.submit → `hermes-desktop
hermes://open/<id>` + niri focus → stay connected until the turn ends, so the session never has
zero clients while the app attaches. This client never sends `client.capabilities`, so Hermes never
routes approvals or other server→client requests to it: the app answers them.
"""
from __future__ import annotations

import asyncio
import http.client
import json
import os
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
TURN_WAIT = 600  # seconds to stay attached; an approval can keep a turn waiting for Suzu


@dataclass(frozen=True)
class Action:
    prompt: str
    skill: Optional[str] = None
    capture: Optional[str] = None  # "screen" | "region"


# Prompts from Clawd's quick actions (src/shared/quick-actions.ts @ 21248d9b, MIT), adapted.
ACTIONS: dict[str, Action] = {
    "refine": Action(
        skill="comment-refine",
        prompt="Refine what I am writing in the text box on this page, in the context of the page: fix grammar, "
               "capitalisation and spelling, make it clear and natural, keep my voice."),
    "polish": Action(
        skill="writing-polish",
        prompt="Refine the selected text: clearer and more natural, correct grammar, capitalisation and spelling, "
               "same meaning and voice."),
    "research": Action(
        skill="web-research",
        prompt="Research the text I selected. If nothing is selected, research the topic of the page I am on."),
    "look": Action(capture="screen", prompt="Briefly tell me what I am looking at on my screen."),
    "look-region": Action(capture="region", prompt="Briefly tell me what is in the part of my screen I selected."),
}


class CtlError(Exception):
    pass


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
        raise CtlError(f"reika-desktopd unreachable ({err})") from err
    finally:
        conn.close()
    if resp.status != 200:
        raise CtlError(f"reika-desktopd {path}: HTTP {resp.status} {data.strip()[:200]}")
    return json.loads(data) if data.strip() else {}


# -- desktop app ----------------------------------------------------------------------------------

def hermes_window() -> Optional[int]:
    out = subprocess.run(["niri", "msg", "-j", "windows"], capture_output=True, text=True, timeout=5)
    if out.returncode != 0:
        return None
    for w in json.loads(out.stdout or "[]"):
        if w.get("app_id") == APP_ID:
            return int(w["id"])
    return None


def show_app(stored_id: Optional[str] = None) -> None:
    """Point the app at a chat (deep link through its single-instance relaunch; starts it if it is not
    running) and focus its window. Focus comes from niri: Electron cannot raise itself on Wayland."""
    if stored_id is not None or hermes_window() is None:
        argv = ["hermes-desktop"] + ([f"hermes://open/{stored_id}"] if stored_id else [])
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    for _ in range(40):  # a cold start takes a few seconds to map its window
        if (wid := hermes_window()) is not None:
            subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(wid)], timeout=5)
            return
        time.sleep(0.25)
    raise CtlError("the Hermes window did not appear")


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
                    raise CtlError(f"{method}: {err.get('message', err) if isinstance(err, dict) else err}")
                return frame.get("result") or {}


async def run_action(name: str, action: Action, log=print) -> dict[str, Any]:
    import websockets  # only quick actions need it

    t0 = time.monotonic()
    stamp = lambda: round(time.monotonic() - t0, 2)  # noqa: E731
    async with websockets.connect(backend_ws_url(), max_size=None, open_timeout=10) as ws:
        rpc = Rpc(ws)
        created = await rpc.call("session.create", {})
        sid = created["session_id"]
        stored = created.get("stored_session_id") or sid
        text = action.prompt
        if action.skill:
            res = await rpc.call("command.dispatch", {"session_id": sid, "name": action.skill, "arg": action.prompt})
            if res.get("type") != "skill" or not isinstance(res.get("message"), str):
                raise CtlError(f"skill {action.skill!r} is not installed (command.dispatch → {res.get('type')!r})")
            text = res["message"]
        await rpc.call("prompt.submit", {"session_id": sid, "text": text, "title_preview": action.prompt[:80]})
        log(f"[{stamp()}] {name}: submitted to {stored}")
        show_app(stored)
        first, end = None, None
        deadline = time.monotonic() + TURN_WAIT
        while time.monotonic() < deadline:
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
            if kind in ("message.complete", "error"):
                end = kind
                break
        log(f"[{stamp()}] {name}: first token {first} s, end {end}")
        return {"session": stored, "first_token_s": first, "end": end, "total_s": stamp()}


# -- CLI ------------------------------------------------------------------------------------------

def notify(msg: str) -> None:
    subprocess.run(["notify-send", "--app-name=Reika", "reika-ctl", msg], timeout=5, check=False)


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else ""
    if cmd == "status":
        print(json.dumps(desktopd("/status", {})))
        return 0
    if cmd == "capture":
        print(json.dumps(desktopd("/screen/user_capture", {"region": argv[1:] == ["--region"]})))
        return 0
    if cmd != "summon":
        print("usage: reika-ctl summon [--action <%s>] | capture [--region] | status" % "|".join(ACTIONS),
              file=sys.stderr)
        return 2
    if len(argv) == 1:
        print(json.dumps(desktopd("/summon", {})))
        show_app()
        return 0
    if len(argv) != 3 or argv[1] != "--action" or argv[2] not in ACTIONS:
        print(f"reika-ctl: unknown action; one of: {', '.join(ACTIONS)}", file=sys.stderr)
        return 2
    name, action = argv[2], ACTIONS[argv[2]]
    print(json.dumps(desktopd("/summon", {"action": name})))
    if action.capture:
        print(json.dumps(desktopd("/screen/user_capture", {"region": action.capture == "region"})))
    print(json.dumps(asyncio.run(run_action(name, action))))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except CtlError as err:
        print(f"reika-ctl: {err}", file=sys.stderr)
        notify(str(err))
        sys.exit(1)
