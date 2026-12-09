"""Risk table and outside-content classification — the one place these decisions live.

Every tool the agent can reach has a risk level. A name missing from RISK is `high`
(tests/companion/phase3/test_risk_table.py asserts every tool registered at the pinned
Hermes revision is listed). Inventory source: VERIFIED.md "Phase 3", registry enumeration.

Levels (spec Phase 3 "Risk table"):
  low    — reads, search, display-only UI
  medium — writes inside Reika's own workspace, browser_put_draft, persistent self-changes
  high   — shell/code, anything that sends data out or acts outside the box, unknown tools

In a tainted session every medium-or-high call needs Suzu's approval.
"""

from __future__ import annotations

import os
from typing import Any

LOW, MEDIUM, HIGH = "low", "medium", "high"
_ORDER = {LOW: 0, MEDIUM: 1, HIGH: 2}

RISK: dict[str, str] = {
    # search / read
    "web_search": LOW,
    "web_extract": LOW,
    "read_file": LOW,
    "search_files": LOW,
    "session_search": LOW,
    "skill_view": LOW,
    "skills_list": LOW,
    "todo_list": LOW,
    "clarify": LOW,
    "vision_analyze": LOW,
    "video_analyze": LOW,
    "kanban_list": LOW,
    "kanban_show": LOW,
    "kanban_attachments": LOW,
    "a2a_list": LOW,
    "a2a_history": LOW,
    "read_terminal": LOW,
    "read_window_below": LOW,
    # display-only desktop UI
    "show_tip": LOW,
    "set_theme": LOW,
    "focus_pane": LOW,
    "gui_tour": LOW,
    "annotate_preview": LOW,
    "react_to_message": LOW,
    "setup_beat": LOW,
    # Tool Search bridge: catalog lookups (their results skip transform_tool_result, and the
    # bridged call itself runs the hooks under its real name — tools/calls.py:384-407).
    "tool_search": LOW,
    "tool_describe": LOW,
    # Reika's browser tools (Phase 4 registers them)
    "browser_get_page": LOW,
    "browser_get_draft": LOW,
    "browser_put_draft": MEDIUM,
    # writes and persistent self-changes
    "write_file": MEDIUM,  # raised to HIGH outside the workspace, see risk_of()
    "patch": MEDIUM,  # same
    "memory": MEDIUM,  # survives the session: an injected "fact" would persist
    "skill_manage": MEDIUM,  # same, as instructions
    "close_terminal": MEDIUM,
    "desktop_project": MEDIUM,
    "delegate_task": MEDIUM,  # the subagent's own tool calls still pass through these hooks
    "kanban_create": MEDIUM,
    "kanban_comment": MEDIUM,
    "kanban_attach": MEDIUM,
    "kanban_block": MEDIUM,
    "kanban_unblock": MEDIUM,
    "kanban_complete": MEDIUM,
    "kanban_heartbeat": MEDIUM,
    "kanban_link": MEDIUM,
    "kanban_request_changes": MEDIUM,
    "kanban_request_review": MEDIUM,
    "kanban_schedule": MEDIUM,
    "a2a_discover": MEDIUM,
    # shell / code
    "terminal": HIGH,
    "process_manage": HIGH,
    "execute_code": HIGH,
    # acts on the desktop or another browser
    "screen_capture": HIGH,  # agent-requested; reika-desktopd also asks Suzu itself
    "computer_use": HIGH,
    "browser_cdp": HIGH,
    "browser_dialog": HIGH,
    "browser_exec": HIGH,
    "browser_vault": HIGH,
    # Desktop preview pane: opens any address (bare domains too) and reads page text;
    # drive_preview types, clicks and submits forms in it (review finding 2).
    "desktop_preview": HIGH,
    "drive_preview": HIGH,
    # sends data out / installs / schedules
    "kanban_attach_url": HIGH,
    "a2a_call": HIGH,
    "a2a_orchestrate": HIGH,
    "discord": HIGH,
    "discord_admin": HIGH,
    "x_search": HIGH,
    "image_generate": HIGH,
    "video_generate": HIGH,
    "xai_video_edit": HIGH,
    "xai_video_extend": HIGH,
    "text_to_speech": HIGH,
    "manage_connections": HIGH,
    "manage_catalog": HIGH,
    "cronjob_manage": HIGH,
}

# Shell-like tools: approvals are one-shot (Suzu, 2026-12-08) — never a session/always grant.
SHELL_TOOLS = frozenset({"terminal", "process_manage", "execute_code"})
# Also one-shot: tools that start work running outside this session's taint (a subagent, a
# scheduled job, a kanban task) — review finding 4. Every `high` call is one-shot as well
# (see one_shot()); a "session" answer can only ever cover a `medium` tool.
SPAWNING_TOOLS = frozenset({"delegate_task", "cronjob_manage", "kanban_create", "kanban_schedule",
                            "a2a_call", "a2a_orchestrate"})

# Tools whose result is outside content: calling one taints the session, and its result is
# wrapped in <untrusted_content>. read_file/search_files only when the path is outside the
# read allowlist (see is_outside()).
OUTSIDE_TOOLS = frozenset({
    "web_search", "web_extract", "x_search",
    "browser_get_page", "browser_get_draft", "browser_cdp", "browser_dialog", "browser_exec",
    "desktop_preview", "drive_preview",
    "terminal", "process_manage", "execute_code", "read_terminal", "read_window_below",
    "screen_capture", "computer_use", "vision_analyze", "video_analyze",
    "session_search", "delegate_task",
    "kanban_list", "kanban_show", "kanban_attachments",
    "a2a_call", "a2a_orchestrate", "a2a_history", "a2a_discover",
    "discord", "discord_admin",
})
PATH_READ_TOOLS = frozenset({"read_file", "search_files"})
PATH_WRITE_TOOLS = frozenset({"write_file", "patch"})


def _env_paths(name: str, default: str) -> tuple[str, ...]:
    raw = os.environ.get(name, default)
    return tuple(os.path.realpath(p) for p in raw.split(":") if p)


def _hermes_home() -> str:
    return os.environ.get("HERMES_HOME", "/var/lib/hermes/.hermes")


def workspace_dirs() -> tuple[str, ...]:
    """Reika's own folders (Phase 0: her workspace only; Suzu adds more per folder)."""
    return _env_paths("REIKA_GUARD_WORKSPACE", "/var/lib/hermes/workspace")


def read_allowlist() -> tuple[str, ...]:
    """Files read from here are not outside content: her memory, her skills, her persona.
    NOT her workspace: the terminal can download into it (curl -o, git clone), so a file there
    could carry an injection into a later, untainted session (review finding 8)."""
    home = _hermes_home()
    default = ":".join([f"{home}/memories", f"{home}/skills", f"{home}/SOUL.md"])
    return _env_paths("REIKA_GUARD_READ_ALLOW", default)


def trusted_mcp_servers() -> frozenset[str]:
    return frozenset(s for s in os.environ.get("REIKA_GUARD_TRUSTED_MCP", "").split(",") if s)


def _under(path: str, roots: tuple[str, ...]) -> bool:
    real = os.path.realpath(path)
    return any(real == r or real.startswith(r.rstrip("/") + "/") for r in roots)


def _path_arg(args: Any) -> str | None:
    if not isinstance(args, dict):
        return None
    for key in ("path", "file_path", "directory", "dir"):
        v = args.get(key)
        if isinstance(v, str) and v:
            return v
    return None


def _resolve(path: str) -> str | None:
    # A relative path resolves against the session's cwd, which the terminal can change
    # (`cd /tmp`), so the plugin cannot know where it points: None = treat as unknown.
    path = os.path.expanduser(path) if path.startswith("~") else path
    return path if os.path.isabs(path) else None


def _mcp_server(tool: str) -> str | None:
    # mcp__<server>__<tool>
    if not tool.startswith("mcp__"):
        return None
    rest = tool[len("mcp__"):]
    return rest.split("__", 1)[0] if "__" in rest else rest


def risk_of(tool: str, args: Any = None) -> str:
    server = _mcp_server(tool)
    if server is not None:
        return LOW if server in trusted_mcp_servers() else HIGH
    level = RISK.get(tool, HIGH)
    if tool in PATH_WRITE_TOOLS:
        p = _path_arg(args)
        r = _resolve(p) if p is not None else None
        if r is None or not _under(r, workspace_dirs()):
            return HIGH
    return level


def at_least(level: str, floor: str) -> bool:
    return _ORDER[level] >= _ORDER[floor]


def is_outside(tool: str, args: Any = None) -> bool:
    server = _mcp_server(tool)
    if server is not None:
        return server not in trusted_mcp_servers()
    if tool in OUTSIDE_TOOLS:
        return True
    if tool in PATH_READ_TOOLS:
        p = _path_arg(args)
        r = _resolve(p) if p is not None else None
        return r is None or not _under(r, read_allowlist())
    # A tool nobody classified is treated like an untrusted source as well as `high`.
    return tool not in RISK


def is_shell(tool: str) -> bool:
    return tool in SHELL_TOOLS


def one_shot(tool: str, level: str) -> bool:
    """True when an approval must cover this single call only."""
    return tool in SHELL_TOOLS or tool in SPAWNING_TOOLS or level == HIGH
