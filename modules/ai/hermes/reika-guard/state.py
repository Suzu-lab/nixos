"""Per-session guard state: taint, seen URLs, the summon grant.

Keyed by Hermes session id. The gateway serves many sessions in one process, so nothing here is
global per process. Taint never expires within a session (spec), so the set of tainted session
ids is also written to disk: a service restart (every rebuild) must not untaint a live session.
Seen URLs are not persisted; they are re-derived from the replayed history in pre_llm_call.
A lost URL only costs an extra approval prompt, never a missing one.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class Grant:
    """Summon grant as the plugin sees it. reika-desktopd enforces it; this only decides
    whether the plugin itself asks for approval before passing the call through."""
    grant_id: str
    turn_id: str
    expires_at: float  # monotonic
    used: bool = False

    def live(self, turn_id: str) -> bool:
        return not self.used and turn_id == self.turn_id and time.monotonic() < self.expires_at


@dataclass
class Session:
    tainted: bool = False
    taint_reason: str = ""
    seen: set[str] = field(default_factory=set)
    grant: Optional[Grant] = None
    history_seeded: bool = False
    # Turn started by a text-only quick action (refine, polish): every tool call in it is blocked.
    no_tools_turn: Optional[str] = None


def _state_dir() -> str:
    home = os.environ.get("HERMES_HOME", "/var/lib/hermes/.hermes")
    return os.environ.get("REIKA_GUARD_STATE_DIR", os.path.join(home, "reika-guard"))


class Store:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._sessions: dict[str, Session] = {}
        self._persisted: set[str] | None = None

    # -- persistence of the tainted set ---------------------------------------------------------
    def _path(self) -> str:
        return os.path.join(_state_dir(), "tainted.json")

    def _load(self) -> set[str]:
        if self._persisted is None:
            try:
                with open(self._path(), encoding="utf-8") as f:
                    data = json.load(f)
                self._persisted = {s for s in data if isinstance(s, str)} if isinstance(data, list) else set()
            except FileNotFoundError:
                self._persisted = set()
            except (OSError, ValueError) as err:
                logger.warning("reika-guard: cannot read %s (%s); starting with no persisted taint", self._path(), err)
                self._persisted = set()
        return self._persisted

    def _save(self) -> None:
        d = _state_dir()
        try:
            os.makedirs(d, mode=0o700, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=d, prefix=".tainted.")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(sorted(self._load()), f)
            os.replace(tmp, self._path())
        except OSError as err:
            # Taint still holds in memory for this process; only a restart would lose it.
            logger.error("reika-guard: cannot persist taint to %s: %s", d, err)

    # -- sessions -------------------------------------------------------------------------------
    def get(self, session_id: str) -> Session:
        key = session_id or "_no_session"
        with self._lock:
            s = self._sessions.get(key)
            if s is None:
                s = Session()
                if key in self._load():
                    s.tainted, s.taint_reason = True, "persisted"
                self._sessions[key] = s
            return s

    def taint(self, session_id: str, reason: str) -> None:
        key = session_id or "_no_session"
        with self._lock:
            s = self.get(key)
            if not s.tainted:
                s.tainted, s.taint_reason = True, reason
                logger.info("reika-guard: session %s tainted (%s)", key, reason)
            if key not in self._load():
                self._load().add(key)
                self._save()

    def carry(self, old_id: str, new_id: str) -> None:
        """Compaction rotated the session id: the new id inherits taint, seen URLs and grant."""
        if not old_id or not new_id or old_id == new_id:
            return
        with self._lock:
            old = self.get(old_id)
            new = self.get(new_id)
            new.seen |= old.seen
            new.grant = new.grant or old.grant
            new.history_seeded = new.history_seeded or old.history_seeded
            if old.tainted:
                self.taint(new_id, f"carried from {old_id}")


STORE = Store()
