"""reika-extract — a local backend for Hermes' web_extract (Phase 6, Suzu 2026-12-10).

Hermes ships no local extract backend; a plugin may register one (agent/web_search_provider.py:64-100,
hermes_cli/plugins_registrars.py:51), selected with `web.extract_backend: reika-local`.
Hermes runs its SSRF gate, website policy and cache before calling us; reika-guard judges the URL
(exact-URL egress) and wraps the result as outside content. See README.md.
"""
from __future__ import annotations

from .provider import LocalExtractProvider


def register(ctx) -> None:
    ctx.register_web_search_provider(LocalExtractProvider())
