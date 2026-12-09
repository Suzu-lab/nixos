"""Phase 3 test harness.

Runs on Hermes' own interpreter (the pinned package's sealed venv) via run.sh, so the plugin is
loaded through Hermes' REAL plugin discovery and hook dispatch, the way plugins/AGENTS.md asks:
  - a scratch HERMES_HOME with the plugin linked as plugins/nix-managed-reika-guard (the name the
    NixOS module's extraPlugins gives it) and `plugins.enabled: [reika-guard]` in config.yaml;
  - tool calls go through tools.calls.handle_function_call (pre_tool_call → approval gate →
    handler → post_tool_call → transform_tool_result);
  - only the tool handlers (registry.dispatch) and the human (approval.gate.request_tool_approval)
    are faked. Every approval prompt is counted: prompt fatigue is a failure too.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
PLUGIN_SRC = REPO / "modules/ai/hermes/reika-guard"
DAEMON_SRC = REPO / "modules/ai/reika-desktopd"

_TMP = Path(tempfile.mkdtemp(prefix="reika-p3-"))
HERMES_HOME = _TMP / "hermes-home"
WORKSPACE = _TMP / "workspace"
SOCKET = _TMP / "desktopd.sock"
CAPTURES = _TMP / "captures"

# Must be set before anything from Hermes is imported.
os.environ["HERMES_HOME"] = str(HERMES_HOME)
os.environ["REIKA_GUARD_WORKSPACE"] = str(WORKSPACE)
os.environ["REIKA_GUARD_STATE_DIR"] = str(_TMP / "guard-state")
os.environ["REIKA_DESKTOPD_SOCKET"] = str(SOCKET)
os.environ.pop("HERMES_INTERACTIVE", None)
(HERMES_HOME / "plugins").mkdir(parents=True)
WORKSPACE.mkdir()
(HERMES_HOME / "plugins" / "nix-managed-reika-guard").symlink_to(PLUGIN_SRC)
(HERMES_HOME / "config.yaml").write_text(json.dumps({
    "plugins": {"enabled": ["reika-guard"], "auto_update_check_hours": 0},
    "security": {"allow_lazy_installs": False},
    "updates": {"check": False},
    "approvals": {"mode": "manual"},
}))
sys.path.insert(0, str(DAEMON_SRC))


@pytest.fixture(scope="session")
def hermes():
    """Discover plugins through Hermes and return the loaded reika-guard module."""
    import tools.schemas  # noqa: F401  (discovery side effect, plugins/AGENTS.md)
    from hermes_cli import plugins as hp
    hp.discover_plugins(force=True)
    mgr = hp.get_plugin_manager()
    loaded = {k: p for k, p in mgr._plugins.items() if "reika-guard" in k}
    assert loaded, f"reika-guard not discovered; plugins: {list(mgr._plugins)}"
    (key, plug), = loaded.items()
    assert plug.enabled, f"reika-guard discovered but not enabled: {plug}"
    mod = sys.modules[plug.module.__name__] if getattr(plug, "module", None) else None
    if mod is None:
        mod = next(m for n, m in sys.modules.items() if n.endswith("reika_guard") or n.endswith("reika-guard")
                   or (getattr(m, "__file__", "") or "").startswith(str(PLUGIN_SRC)) and n.count(".") <= 2
                   and hasattr(m, "decide"))
    return mod


class Human:
    """Stands in for Suzu at the approval gate."""

    def __init__(self) -> None:
        self.prompts: list[dict] = []
        self.answer = True

    def __call__(self, tool_name, reason, *, rule_key="", approval_callback=None):
        self.prompts.append({"tool": tool_name, "reason": reason, "rule_key": rule_key})
        if self.answer:
            return {"approved": True}
        return {"approved": False, "message": f"BLOCKED: Suzu denied {tool_name}"}


@pytest.fixture
def human(monkeypatch, hermes):
    h = Human()
    import approval.gate as gate
    monkeypatch.setattr(gate, "request_tool_approval", h)
    return h


class Tools:
    """Canned tool handlers. Records which tools actually ran."""

    def __init__(self) -> None:
        self.results: dict[str, object] = {}
        self.ran: list[tuple[str, dict]] = []

    def dispatch(self, name, args, **kwargs):
        self.ran.append((name, args))
        r = self.results.get(name, {"ok": True})
        r = r(args) if callable(r) else r
        return r if isinstance(r, str) else json.dumps(r)


@pytest.fixture
def tools(monkeypatch, hermes):
    t = Tools()
    from tools.registry import registry
    monkeypatch.setattr(registry, "dispatch", lambda name, args, **kw: t.dispatch(name, args, **kw))
    return t


_counter = iter(range(1, 10**9))


@pytest.fixture
def session(hermes):
    """A fresh session id and a helper to run one tool call through Hermes."""
    from tools.calls import handle_function_call
    sid = f"test-session-{next(_counter)}"

    class S:
        id = sid
        turn = "turn-1"

        def call(self, name, args):
            return handle_function_call(name, args, task_id=sid, session_id=sid, turn_id=self.turn,
                                        tool_call_id=f"call-{next(_counter)}")

        def user(self, text, history=None):
            """Fire pre_llm_call like a new user turn; returns the injected context strings."""
            from hermes_cli.plugins import invoke_hook
            out = invoke_hook("pre_llm_call", session_id=sid, task_id=sid, turn_id=self.turn, user_message=text,
                              conversation_history=history or [], is_first_turn=not history, model="fast",
                              platform="api_server", parent_session_id="", sender_id="")
            return [r for r in out if r]

    return S()


@pytest.fixture
def daemon_factory():
    """Start a real reika-desktopd on a Unix socket in a thread, with fake desktop access."""
    import reika_desktopd as rd
    servers = []

    def make(**kw):
        if SOCKET.exists():
            SOCKET.unlink()
        kw.setdefault("hermes_uid", os.getuid())
        kw.setdefault("suzu_uid", -1)
        kw.setdefault("capture_dir", str(CAPTURES))
        d = rd.Daemon(**kw)
        srv = rd.make_server(d, str(SOCKET))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        return d

    yield make
    for s in servers:
        s.shutdown()
        s.server_close()
    if SOCKET.exists():
        SOCKET.unlink()
