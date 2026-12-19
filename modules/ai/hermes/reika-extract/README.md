# reika-extract

A local backend for Hermes' `web_extract` (Phase 6, Suzu 2026-12-10). Hermes ships no local
extract backend, and `web_extract` used to fail, so Reika fell back to `browser_exec` or `curl`
through `terminal`, which cost one approval per page. Hermes lets a plugin register an extract
provider (`ctx.register_web_search_provider`), selected here with
`web.extract_backend: reika-local`. No Firecrawl, no Docker.

| File | What |
|---|---|
| `provider.py` | fetch (httpx) + readable text (stdlib `html.parser`) |
| `__init__.py` | registers the provider |

What it does with a URL:
- **GET** with a common browser User-Agent, 15 s timeout, at most 3 MB.
- **Redirects:** followed by hand, at most 5. **Each hop** goes through Hermes' `is_safe_url`
  again, so a public page can't redirect into the LAN or loopback.
- **Content type:** HTML is reduced to text; plain text is returned as is; anything else (PDF,
  images) is refused with a pointer to `browser_exec`.
- **Text:** scripts, styles, nav, header, footer, aside, forms and hidden elements are dropped.
  `<article>`/`<main>` is preferred when it holds most of the text. `h1`–`h3` become `#`/`##`.
- **JavaScript-only pages** (under 200 chars of text) return what little there is plus an error
  telling her to use `browser_exec`.

Before the provider is called, Hermes runs its own checks: secret-in-URL refusal, SSRF gate,
website policy and cache (`tools/web_tools.py:425-441`, `tools/web_tools_extract.py:274-310`).
reika-guard then treats `web_extract` like any web tool:
- **Exact-URL egress:** a URL she saw (search results, Suzu's message, a page she read) passes
  silently; a new or modified URL asks Suzu.
- **Outside content:** the result is wrapped in `<untrusted_content>` and taints the session.

## Verify

```sh
tests/companion/phase3/run.sh -q tests/companion/phase3/test_phase6_extract.py   # local HTTP server fixtures
grep -A3 '^web:' /var/lib/hermes/.hermes/config.yaml            # extract_backend: reika-local
ls /var/lib/hermes/.hermes/plugins/                              # nix-managed-reika-extract
# In a new chat: "read https://en.wikipedia.org/wiki/Red_fox and give me three facts"
grep 'reika-extract' /var/lib/hermes/.hermes/logs/agent.log | tail -3   # "1 URL(s), 1 ok"
```
