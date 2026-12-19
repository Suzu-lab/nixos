"""Fetch a URL and reduce its HTML to readable text, stdlib + httpx only."""
from __future__ import annotations

import html
import logging
import re
from html.parser import HTMLParser
from typing import Any, Optional
from urllib.parse import urljoin

from agent.web_search_provider import WebSearchProvider

logger = logging.getLogger(__name__)

MAX_BYTES = 3 * 1024 * 1024
MAX_REDIRECTS = 5
TIMEOUT = 15.0
# A common browser string: some sites refuse unknown clients. Nothing about the user in it.
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"
HTML_TYPES = ("text/html", "application/xhtml+xml")
TEXT_TYPES = ("text/plain", "text/markdown")

SKIP = {"script", "style", "noscript", "template", "svg", "canvas", "iframe", "nav", "header", "footer",
        "aside", "form", "button", "select", "option", "dialog"}
BLOCK = {"p", "div", "section", "article", "main", "li", "ul", "ol", "br", "tr", "table", "blockquote", "pre",
         "h1", "h2", "h3", "h4", "h5", "h6", "dt", "dd", "figcaption", "hr"}
VOID = {"br", "hr", "img", "input", "meta", "link", "area", "base", "col", "embed", "source", "track", "wbr"}


class _Reader(HTMLParser):
    """Collects text outside SKIP elements, plus the text of <article>/<main> separately."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.stack: list[tuple[str, bool, bool]] = []  # (tag, raised skip_depth, raised main_depth)
        self.title = ""
        self.og_title = ""
        self._in_title = False
        self.all: list[str] = []
        self.main: list[str] = []
        self.main_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        a = dict(attrs)
        if tag == "meta" and (a.get("property") == "og:title") and a.get("content"):
            self.og_title = a["content"] or ""
        if tag in VOID:
            if tag in BLOCK:
                self._emit("\n")
            return
        if tag == "title":
            self._in_title = True
        skip = tag in SKIP or "hidden" in a or a.get("aria-hidden") == "true"
        main = tag in ("article", "main") or a.get("role") == "main"
        self.stack.append((tag, skip, main))
        self.skip_depth += skip
        self.main_depth += main
        if tag in BLOCK:
            self._emit("\n")
        if tag in ("h1", "h2", "h3"):
            self._emit("## " if tag != "h1" else "# ")

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID or all(t != tag for t, _, _ in self.stack):
            return
        while self.stack:  # tolerate unclosed children
            t, skip, main = self.stack.pop()
            if t == "title":
                self._in_title = False
            self.skip_depth -= skip
            self.main_depth -= main
            if t in BLOCK:
                self._emit("\n")
            if t == tag:
                break

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
            return
        if self.skip_depth:
            return
        self._emit(data)

    def _emit(self, s: str) -> None:
        self.all.append(s)
        if self.main_depth:
            self.main.append(s)


def _tidy(parts: list[str]) -> str:
    text = "".join(parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    lines = [ln.strip() for ln in text.split("\n")]
    out: list[str] = []
    for ln in lines:
        if ln or (out and out[-1]):
            out.append(ln)
    return "\n".join(out).strip()


def html_to_text(raw: str) -> tuple[str, str]:
    """(title, text). Prefers <article>/<main> when it holds most of the readable text."""
    r = _Reader()
    r.feed(raw)
    r.close()
    full, main = _tidy(r.all), _tidy(r.main)
    text = main if len(main) >= 400 or (main and len(main) >= 0.3 * len(full)) else full
    title = html.unescape((r.og_title or r.title).strip())
    return " ".join(title.split()), text


def _entry(url: str, title: str = "", content: str = "", error: Optional[str] = None, final: str = "") -> dict:
    e: dict[str, Any] = {"url": url, "title": title, "content": content, "error": error}
    if final and final != url:
        e["final_url"] = final
    return e


def fetch(url: str, client: Any, is_safe: Any) -> dict:
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        if not is_safe(current):
            return _entry(url, error="Blocked: redirect targets a private or internal network address")
        with client.stream("GET", current, headers={"User-Agent": USER_AGENT,
                                                    "Accept": "text/html,application/xhtml+xml,text/plain;q=0.8"},
                           follow_redirects=False, timeout=TIMEOUT) as resp:
            if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
                current = urljoin(current, resp.headers["location"])
                continue
            if resp.status_code >= 400:
                return _entry(url, error=f"HTTP {resp.status_code}")
            ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
            if ctype and ctype not in HTML_TYPES + TEXT_TYPES:
                return _entry(url, error=f"not a web page ({ctype}); use browser_exec for other content")
            body = bytearray()
            for chunk in resp.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    return _entry(url, error="page larger than 3 MB")
            raw = body.decode(resp.encoding or "utf-8", errors="replace")
        if ctype in TEXT_TYPES:
            return _entry(url, content=raw.strip(), final=current)
        title, text = html_to_text(raw)
        if len(text) < 200:
            return _entry(url, title=title, content=text, final=current,
                          error="almost no text without JavaScript; try browser_exec for this page")
        return _entry(url, title=title, content=text, final=current)
    return _entry(url, error="too many redirects")


class LocalExtractProvider(WebSearchProvider):
    name = "reika-local"
    display_name = "Local extract (reika-extract)"

    def is_available(self) -> bool:
        return True

    def supports_search(self) -> bool:
        return False

    def supports_extract(self) -> bool:
        return True

    def extract(self, urls: list[str], **_: Any) -> list[dict]:
        import httpx
        from utils.url_safety import is_safe_url

        out = []
        with httpx.Client(http2=False, verify=True) as client:
            for url in urls:
                try:
                    out.append(fetch(url, client, is_safe_url))
                except httpx.HTTPError as err:
                    out.append(_entry(url, error=f"fetch failed: {type(err).__name__}: {err}"[:300]))
                except Exception as err:  # one bad page never breaks the others
                    logger.exception("reika-extract: %s", url)
                    out.append(_entry(url, error=f"extract failed: {type(err).__name__}"))
        logger.info("reika-extract: %d URL(s), %d ok", len(urls), sum(1 for e in out if not e["error"]))
        return out

    def get_setup_schema(self) -> dict[str, Any]:
        return {"name": self.display_name, "badge": "local", "tag": "no JavaScript", "env_vars": []}
