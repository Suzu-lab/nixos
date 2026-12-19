# reika-guard

Reika's safety layer, a Hermes plugin (spec: `docs/companion/SPEC.md`, Phases 3-4). Packaged by
`../default.nix` through `services.hermes-agent.extraPlugins` (linked as
`$HERMES_HOME/plugins/nix-managed-reika-guard`) and enabled by `settings.plugins.enabled`.

| File | What |
|---|---|
| `policy.py` | risk table, outside-content classification, read/write path rules |
| `__init__.py` | the hooks, `screen_capture` and the `browser_*` tools |
| `urls.py` | URL extraction and normalisation (ported from Clawd, MIT) |
| `wrap.py` | `<untrusted_content>` wrapping (ported from Clawd, MIT) |
| `state.py` | per-session taint, seen URLs, summon grant; tainted set persisted |
| `desktopd_client.py` | HTTP over `/run/reika/desktopd.sock` |
| `LICENSE.clawd` | Clawd's MIT licence, verbatim |

## What it does

- **Risk table** (`policy.RISK`): every tool is `low`, `medium` or `high`. Unknown tools and
  untrusted MCP tools are `high` *and* count as outside content. `write_file`/`patch` outside
  Reika's workspace (or with a relative path) are `high`. `desktop_preview`/`drive_preview` are
  `high` and outside content. A test fails if Hermes registers a tool the table doesn't list.
- **Taint**: calling a tool that returns outside content (web, browser, terminal output, files
  outside the read allowlist, screenshots, untrusted MCP, summon context…) taints the session.
  It never wears off. State is keyed on both the session id and the `conversation_id` that a
  delegated subagent shares with its parent. A child turn also inherits its parent session's taint,
  and its model-written task never counts as "Suzu's own message".
  Reads are trusted only from her `memories/`, `skills/` and `SOUL.md`, *not* the workspace,
  because the terminal can download into it. In a tainted session every `medium`/`high` call asks Suzu, with the reason
  "Reika has read outside content during this task".
  Taint survives restarts (`$HERMES_HOME/reika-guard/tainted.json`), a rotated session id after
  compaction (`post_compaction`), and lost state (re-derived from the `<untrusted_content` marker
  in replayed history).
- **Untrusted wrapping**: outside content reaches the model as
  `<untrusted_content source="the <tool> tool">…</untrusted_content>` plus a reminder. Existing
  tags inside the content are stripped first. Hermes runs this hook **fail-open**, so if the
  wrapper ever fails the plugin returns a "withheld" placeholder, never the raw content.
  **Multimodal results** (Hermes' native image envelope `{"_multimodal": true, "content": [...]}`, e.g.
  `vision_analyze` in a `deep` chat) are guarded **in place**: text parts and `text_summary` wrapped, one
  reminder after the image, session tainted, image parts unchanged; the hook returns `None`. The hook may only
  return a string (`tools/calls.py:323-340`), and stringifying the envelope turned the image into ~87k chars of
  base64 that Hermes spilled to a file (2026-12-14). A failure still withholds the whole result.
- **URL egress**: every URL in a tool's arguments must appear verbatim (after normalising scheme
  and host case, the fragment, default port and one trailing slash) in Suzu's messages, an earlier
  tool result, or summon context. Path and query must match. Otherwise Suzu sees the full URL.
  In arguments a URL runs to the next whitespace (Clawd's regex stopped at `)`, which let
  `…/page)?d=secret` pass as the seen `…/page`). An address-keyed argument (`url`, `urls`,
  `target`, …) must match as a whole value, and a bare host there (`evil.example/?d=x`) is
  checked as `https://…`.
- **Approval scope** (Suzu, 2026-12-08, tightened after the review): shell tools, every `high`
  call, tools that spawn work (`delegate_task`, `cronjob_manage`, `kanban_create`, …) and
  URL-egress prompts use a per-call rule key (call id + uuid), so "session"/"always" never cover a
  later call. Only `medium` tools use `reika:<tool>:medium:tainted`, so a "session" answer covers
  that tool at that level for the session. Shell/code is shown whole in the prompt; over 4,000
  characters it's refused. Other arguments show head and tail. Hermes still
  shows [a]lways; it lasts until the next restart at most (managed mode refuses to save it, and
  Nix pins `command_allowlist = []`).
- **Summon context**: `pre_llm_call` takes the context `reika-desktopd` holds (once, ≤ 60 s old)
  and appends a `<context>` block to the user turn. Window title, page, draft and selection all go
  inside `untrusted_content`. Nothing is written to disk: the block is capped well under Hermes'
  10,000-character spill to `hook_outputs/`. Subagent, cron, kanban, a2a and batch turns, and any
  turn with a parent session, never take it. Each take logs the platform; Phase 6 turns that into
  an allowlist and/or has `reika-ctl summon` name the target chat.
- **Summon grant**: if the daemon handed out a grant, one `browser_put_draft` call in that same
  turn passes without a Hermes prompt. The daemon is what enforces tab, field, turn and expiry.
- **Refine write-back** (Phase 6): the summon block then says that her `<result>` goes into the box.
  `post_llm_call` sends the `<result>…</result>` of that turn with the grant, once. That's the
  only path for refine: the refine turn gets no tools (below). Two or more `<result>` blocks → nothing
  is written (Suzu, 2026-12-14: an English draft once came back with an English and a Portuguese
  option); reika-ctl tells Suzu. The `browser_put_draft` tool path stays for other grant actions.
- **Text-only turns** (Suzu, 2026-12-14, Gate 6): in the turn started by a `refine` or `polish`
  summon, every tool call is blocked with "answer from the text" — no approval prompt. On `fast` a
  polish once called `web_extract` and the terminal (3 prompts in two runs). Later turns in that chat
  have their tools back.
- **`screen_capture`**: asks the daemon, which asks Suzu on the desktop (60 s, no answer = no).
  No extra Hermes prompt stacks on top. The dialog defaults to Deny, is rate-limited (30 s, 120 s
  after a deny) and labels the reason as text written by Reika. Returns a PNG path under
  `/run/reika/captures/` (0640, group hermes, pruned on the next daemon request after 10 min). Hidden when the daemon socket is absent.
- **Browser tools** (Phase 4, toolset `reika`, on by default for plugin toolsets, hidden when the
  daemon socket is absent). The daemon serves them through the Zen extension
  (`../../reika-desktopd/README.md`):
  - `browser_get_page` (`low`): title, address and readable text (≤ 24,000 chars) of Suzu's
    **active** Zen tab. No argument can name another tab.
  - `browser_get_draft` (`low`): the text of the focused text field in that tab.
  - `browser_put_draft` (`medium`): replaces that field's text. The handler sends the summon grant
    stored for the session; without one it refuses before calling the daemon. Hermes passes no
    `turn_id` to tool handlers (tools/calls.py:276-283), so it sends the grant's own turn. The
    "same turn" rule is the plugin's (`pre_tool_call`: no prompt only on the grant's turn); the
    daemon checks grant id, single use, expiry, and that the same tab and field are focused now.
    A Hermes "allow" without a live grant writes nothing.
    Every refusal (no grant, or the daemon's) ends with `PUT_REFUSED_HINT`: don't try other tools,
    since `browser_exec` is a separate headless Chromium; give Suzu the text in the chat and tell him
    to summon with refine. Added after Reika reached for `browser_exec` live.
  - Page and draft results are outside content: they taint the session and arrive wrapped.

## Residual risks (not hidden)

- **Same uid.** Hermes' terminal runs as `hermes`, like this plugin. The agent can read the plugin's
  state and call the daemon's Hermes-side endpoints directly. That's why the daemon decides
  everything that matters itself (captures, draft grants). Taint and egress checks bind the
  model's tool calls, not a determined shell command in an untainted session.
- **Bit leaks through choice.** A page can list several URLs and have the model pick one; each is
  then "seen", so the choice leaks a few bits.
- **Search queries** leave through SearXNG to the upstream engines.
- **URLs without a scheme** (`curl evil.example`) aren't extracted. In a tainted session the
  terminal still prompts as a `high` tool; in an untainted one Hermes' own command checks apply.
- **Seen URLs** are re-derived from history after a restart. A URL from a result that compaction
  summarised away costs an extra prompt, never a missing one.
- A `pre_tool_call` failure inside the plugin **blocks** the call. A call with no session or
  conversation id counts as tainted.
- **`approvals.mode: off` or `/yolo`** (e.g. the desktop app's "Approvals: off" toggle) approve
  every reika-guard prompt silently (approval/gate.py:1299). The daemon's own checks still hold.
- **Summon race:** until Phase 6 names the target chat, another chat that starts a turn within
  60 s of a summon can take the context (and the grant; the daemon still checks tab and field).
  The agent's terminal can also call `/context/take` itself (same uid).
- **Reading the active tab needs no prompt.** `browser_get_page` is `low`, so Reika can read the
  Zen tab in front whenever she decides to (Suzu, 2026-12-09: every container readable). The
  daemon rate-limits reads and the badge flashes; sensitive fields are never read.
- **What she reads can leave without a prompt** through these channels (corrected after the
  Phases 3+4 review, I1):
  - a granted `browser_put_draft` into that page (see reika-desktopd README, M2);
  - `web_search` queries (`low`, not URL-checked) going out through SearXNG;
  - `web_extract` of URLs already "seen". Every link on a page read by `browser_get_page` becomes
    seen, so a page can encode bits in which of its links she fetches.

  Everything else that sends data out needs approval in a tainted session.
- **Multimodal tool results** (image parts) are wrapped as JSON text; no such tool is enabled now.

## Verify

```sh
# 1. The suite (pinned Hermes interpreter, real plugin discovery and hook dispatch):
tests/companion/phase3/run.sh -q            # expect: all passed

# 2. After the switch: loaded and enabled in the running service
ls -l /var/lib/hermes/.hermes/plugins/       # nix-managed-reika-guard -> /nix/store/…-reika-guard
hermes plugins list | grep reika-guard       # enabled
journalctl --no-pager -n 200 -u hermes-agent | grep -i reika   # no load errors

# 3. Live behaviour (API, `fast`): ask for a web search and a summary → zero approval prompts.
#    Then, in the same chat, ask her to write a file in her workspace → one prompt naming
#    "outside content".
#    Phase 4: with a page open in Zen, ask "what is this page about?" → browser_get_page, no prompt.

# 4. No standing allowlist after a rebuild
grep -A2 command_allowlist /var/lib/hermes/.hermes/config.yaml   # command_allowlist: []
```
