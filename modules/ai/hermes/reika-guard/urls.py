# URL extraction and normalisation for the egress check.
#
# Ported from clawd-desktop-buddy, src/brain/agent/runner.ts `URL_RE`, `normUrl`, `collectUrls`
# (github:elf178174-maker/clawd-desktop-buddy @ 21248d9b8a8d893d467bf6eeb1ffe24265612e0e).
#
# MIT License — Copyright (c) 2026 Computerbror
# Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
# associated documentation files (the "Software"), to deal in the Software without restriction,
# including without limitation the rights to use, copy, modify, merge, publish, distribute,
# sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions: The above copyright notice and this
# permission notice shall be included in all copies or substantial portions of the Software.
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED.
"""Find every http(s) URL in text or tool arguments and normalise it for whole-URL comparison.

Normalisation (spec Phase 3 "URL egress"): lower-case scheme and host, drop the fragment, drop a
default port, drop one trailing slash. Path and query are kept exactly, so a different path or
query is a different URL. Clawd uses the WHATWG URL parser; this is the urllib equivalent for
the parts that matter here.
"""

from __future__ import annotations

import re
from typing import Any, Iterable
from urllib.parse import urlsplit, urlunsplit

URL_RE = re.compile(r"""https?://[^\s"'<>`)\]}]+""", re.IGNORECASE)
# Egress side: a URL token runs to the next whitespace. Clawd's URL_RE stops at ) ] } ' " < > `,
# so `https://seen.example/page)?d=secret` was checked as the seen prefix while the tool got the
# whole string (Phase 3 security review, finding 1). Only trailing delimiters are trimmed.
TOKEN_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_TRAILING_PUNCT = re.compile(r"[.,;:!?]+$")
_TRAILING_DELIMS = re.compile(r"""[.,;:!?)\]}>'"`]+$""")
# Argument keys whose value is an address: the WHOLE value must be seen, and a bare host
# (`attacker.example/?d=x`, which preview tools accept) counts as https://<value>.
URL_KEYS = frozenset({"url", "urls", "target", "href", "link", "links", "src", "uri", "image_url",
                      "image", "address", "page", "endpoint", "webhook"})
_BARE_HOST = re.compile(
    r"^(?:[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}|\d{1,3}(?:\.\d{1,3}){3}|localhost|\[[0-9a-f:.]+\])"
    r"(:\d+)?([/?#]\S*)?$", re.IGNORECASE)
_DEFAULT_PORTS = {"http": 80, "https": 443}


def norm_url(u: str) -> str:
    s = _TRAILING_PUNCT.sub("", u.strip())
    try:
        parts = urlsplit(s)
        scheme = parts.scheme.lower()
        host = (parts.hostname or "").lower()
        if not scheme or not host:
            return s
        port = parts.port  # raises ValueError on a malformed port
        netloc = host if ":" not in host else f"[{host}]"
        if parts.username is not None or parts.password is not None:
            cred = parts.username or ""
            if parts.password is not None:
                cred += ":" + parts.password
            netloc = f"{cred}@{netloc}"
        if port is not None and port != _DEFAULT_PORTS.get(scheme):
            netloc += f":{port}"
        return urlunsplit((scheme, netloc, parts.path, parts.query, "")).rstrip("/")
    except ValueError:
        return s


def urls_in_text(text: str | None) -> set[str]:
    """Seen side: lenient — both Clawd's form and the whitespace-delimited token."""
    if not text:
        return set()
    found = {norm_url(m) for m in URL_RE.findall(text)}
    found |= {norm_url(_TRAILING_DELIMS.sub("", m)) for m in TOKEN_RE.findall(text)}
    return found


def egress_urls_in_text(text: str) -> set[str]:
    """Egress side: strict — each URL runs to the next whitespace."""
    return {norm_url(_TRAILING_DELIMS.sub("", m)) for m in TOKEN_RE.findall(text)}


def _walk(value: Any, key: str | None = None) -> Iterable[tuple[str | None, str]]:
    if isinstance(value, str):
        yield key, value
    elif isinstance(value, dict):
        for k, v in value.items():
            if isinstance(k, str):
                yield None, k
            yield from _walk(v, k.lower() if isinstance(k, str) else key)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _walk(v, key)


def urls_in_args(args: Any) -> set[str]:
    """Every address in a tool's arguments (nested dicts and lists included), strictly:
    free text yields whitespace-delimited URL tokens; an address-keyed value is taken whole
    (a value with whitespace or junk around the URL never equals a seen URL, so it prompts)."""
    found: set[str] = set()
    for key, s in _walk(args):
        found |= egress_urls_in_text(s)
        if key in URL_KEYS:
            v = s.strip()
            if not v:
                continue
            if "://" in v:
                found.add(norm_url(v) if not any(c.isspace() for c in v) else v)
            elif _BARE_HOST.match(v):
                found.add(norm_url("https://" + v))
    return found


def text_of_content(content: Any) -> str:
    """Flatten an OpenAI-style message content (str or list of parts) to text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out = []
        for part in content:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                out.append(part["text"])
            elif isinstance(part, str):
                out.append(part)
        return "\n".join(out)
    return ""
