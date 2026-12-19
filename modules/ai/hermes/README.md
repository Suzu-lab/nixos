# Reika on Hermes — the agent service

Reika's brain: [Hermes Agent](https://github.com/NousResearch/hermes-agent), run as a native NixOS
service through the upstream module. Build spec: `docs/companion/SPEC.md` (Phase 2). Source claims
are checked in `docs/companion/VERIFIED.md` against the pinned revision, not the website.

| Piece | Where |
|---|---|
| Flake input | `flake.nix` → `hermes-agent`, pinned to a full revision, no `nixpkgs.follows` |
| Module | `default.nix` (this folder), option `suzu.ai.hermes.enable`, set in `hosts/yosai/configuration.nix` |
| Persona | `SOUL.md` (this folder) → installed as `$HERMES_HOME/SOUL.md` on every activation |
| Secret | sops key `hermes_env` → template `/run/secrets/rendered/hermes.env` (adds a trailing newline) → appended to `$HERMES_HOME/.env` at activation |
| State | `/var/lib/hermes` (owner `hermes:hermes`, mode 2770); `HERMES_HOME = /var/lib/hermes/.hermes` |
| Models | the companion's llama-swap at `http://127.0.0.1:8080/v1` (`modules/ai/companion/`) |
| API | `127.0.0.1:8642`, bearer `API_SERVER_KEY` |

## How it fits together

- `systemd.services.hermes-agent` runs `hermes gateway` as the `hermes` system user, sandboxed with
  `ProtectSystem=strict`; it can write only `/var/lib/hermes` (its workspace is
  `/var/lib/hermes/workspace`). Terminal commands Reika runs happen as `hermes`, inside that sandbox.
- `settings` in `default.nix` is **deep-merged** into `config.yaml` on each activation. Keys set in
  Nix win; keys written at runtime (`hermes config set`, the desktop settings pane) survive.
  **Gotcha:** the merge never deletes. Removing a key from `default.nix` leaves it in `config.yaml`;
  set it to a neutral value, or remove it from the file by hand (as root) after the switch.
- Models come from a named provider, `providers.llama-swap`, pinned to `[fast, deep]` with
  `discover_models: false`. That is what limits the desktop picker to those two; `provider: custom`
  would list every model llama-swap serves. `platforms.api_server.model_routes` gives API clients
  the same two aliases.
- `HERMES_HOME` itself is `2750`, not upstream's `2770`. Both upstream's activation script and its tmpfiles
  rule set `2770`, so `default.nix` overrides both: an activation snippet (for switches) and its own tmpfiles
  line placed first (for boots; tmpfiles ignores later duplicate lines for a path). The gateway's control socket refuses a home that another user can write through its group,
  and Suzu is in `hermes`. Without this, the desktop backend can't reach the gateway
  (`unsafe_control_permissions`). Subdirectories stay `2770`. Suzu can read the top level but not create files in it.
- Hermes is in managed mode (`HERMES_MANAGED` in the unit, `.managed` marker for shells), so the
  CLI refuses to edit Nix-owned config and names the rebuild command instead.
- `addToSystemPackages` puts `hermes` on PATH and exports `HERMES_HOME` system-wide, and Suzu is in
  the `hermes` group, so the host CLI reads the **service's** state. There is no second `~/.hermes`.
  The group and `HERMES_HOME` reach your shells only after the **systemd user manager** restarts.
  Niri and every terminal it opens descend from `user@1000.service`, which survives a logout while
  any other session (a tty, a lingering one) is open, so in practice: **reboot** after the first
  switch. Symptom otherwise: `PermissionError … /var/lib/hermes/.hermes/.container-mode` (EACCES on
  the 2770 directory, not on that file).
- Tool Search is pinned on: MCP/plugin tools and cold built-ins sit behind `tool_search` and load
  on demand, which keeps the prompt small for `fast`. Both models get the same full toolset.
  Tradeoff: switching **model** inside a chat keeps the toolset; switching **profile** changes it.
- Switching model inside a chat goes through the session lock (`POST /api/sessions/{id}/model`);
  a per-request `model` is ignored once the session has one.
- Approvals are `manual`: Hermes' default (`smart`) lets an auxiliary LLM approve flagged commands.

## Memory

Hermes' built-in memory: `memories/USER.md` (facts about Suzu) and `memories/MEMORY.md` (Reika's own
notes: environment, conventions, tool quirks) under `$HERMES_HOME`. Each file is created on its first
write, so a missing `MEMORY.md` just means she hasn't noted anything about her own setup yet. Both stay
on Hermes' defaults (decided 2026-12-07):

- **Silent writes** (`memory.write_approval: false`). Reika saves during a chat, and a background review
  forks after every 10 user turns. That review runs on the chat's model to reuse the warm cache. A reply
  inside the review window cancels it, so it never delays you. When idle it finishes in about 2 min on `fast`.
- A frozen snapshot of memory enters the system prompt at the start of each chat. Writes during a chat
  show up from the next chat on and never invalidate the prefix cache.
- **Never seed memory through `hermesHomeFiles`.** Those files are re-installed on every activation and
  would overwrite what she learned. Rebuilds don't touch `memories/` otherwise.
- **Modes:** Hermes rewrites a memory file through a 0600 temp file, so after her next write it is
  `hermes`-only. Activation runs `chmod g+rw` on `memories/*` again, so the files are group-readable
  only between a rebuild and her next write. To read them anytime, use `sudo cat` or ask her in a chat.

## Desktop app

Hermes Desktop (Electron) is how Suzu chats with Reika. It's installed system-wide as `hermes-desktop`
with a launcher entry. Upstream ships a desktop option only in its Home Manager module, and that
wrapper assumes `HERMES_HOME` belongs to the user. So `default.nix` builds its own wrapper.

- The app doesn't run Hermes itself. It connects to **`hermes-backend.service`** (`hermes serve`,
  `127.0.0.1:9119`), which runs as `hermes` in the same sandbox and `HERMES_HOME` as the gateway.
- At every launch the wrapper writes `~/.config/Hermes/connection.json` (0600): a saved **remote**
  connection holding the backend URL and the token from `/run/secrets/hermes_desktop_token`. It also
  deletes the desktop's connection registry, so the app rebuilds it from that file with the remote
  entry as primary.
  **Gotcha:** don't hand over the backend with `HERMES_DESKTOP_REMOTE_URL`/`_TOKEN` (upstream's way).
  The app still makes "This device" its primary connection, routes the window there, and starts a
  local gateway as Suzu. That fails with `unsafe_control_path … owned by uid 990, expected uid 1000`.
- The desktop keeps its **own** `HERMES_HOME`, `~/.local/state/hermes-desktop`, for its registry, UI
  prefs and logs, so it never writes Suzu-owned files into `/var/lib/hermes`. Don't pick "This device"
  in the app's connection menu: it would start a separate, empty Hermes as Suzu.
- **The app can't run Hermes locally.** `HERMES_DESKTOP_HERMES` points at a stub that always fails.
  Even with the remote primary, a startup task otherwise ran `hermes gateway run` as Suzu ~7 s after
  boot ("This device" in the agent list). The app trusts that variable without probing it, so this
  closes every local path at once. "This device" shows as unreachable. That's intended.
- **Identity card** (display name, color, portrait) lives on the service side as `profile.yaml` and
  `assets/avatar.png` in `HERMES_HOME`. Both are pinned through `hermesHomeFiles` (`profile.yaml` in
  this folder, portrait at `assets/companion/avatar.png`) and re-installed on every activation, like
  `SOUL.md`. Edit them here, not in the app: an in-app edit lasts only until the next rebuild.
  To take an in-app change over: `cp /var/lib/hermes/.hermes/{profile.yaml,assets/avatar.png}` into the repo.
- Secret: sops key `hermes_desktop_token` holds the raw token (`openssl rand -hex 32`, no `KEY=`).
  It's installed `hermes:hermes 0440`: the backend reads it as `hermes`, the launcher as Suzu via the group.
- Super+G still opens the old companion prompt. It moves to Hermes in Phase 6 (summon).

## Web search

`web_search` goes only to the companion stack's SearXNG (`SEARXNG_URL=http://127.0.0.1:8888`, set through the
module's `environment`, so it lands in `.env`). `web.search_backend: searxng`.

- **Gotcha:** with no backend configured, Hermes falls back to a keyless tier of public cloud endpoints (Exa,
  Parallel, Keenable, Firecrawl), on by default. `web.keyless_fallback` and `web.keyless_rescue` are off here.
- **`web_extract` is local** (Phase 6, 2026-12-10): our own plugin `reika-extract/` registers the backend
  `reika-local` (`web.extract_backend`). It fetches the page and returns readable text: no JavaScript, no cloud,
  **no Firecrawl or Docker stack** (Hermes lets a plugin register an extract provider; VERIFIED.md "Phase 6").
  Pages that need JavaScript return an error pointing to `browser_exec`. reika-guard's exact-URL rule applies:
  URLs from search results read without a prompt. Details and verify steps: `reika-extract/README.md`.
- Which engines answer from this box, and why Google/DuckDuckGo/Startpage don't, is documented in
  `modules/ai/companion/searxng-settings.yml`.

## Skills and vision (Phase 6)

- `skills/`: Reika's five quick-action skills, adapted from Clawd's (`clawd-desktop-buddy@21248d9b`, MIT;
  see `docs/companion/CREDITS.md`): `comment-refine`, `writing-polish`, `web-research`, `build-triage`,
  `file-organizer`. They're loaded read-only from the store via `skills.external_dirs`, and each one is
  also a `/skill-name` command. `reika-ctl` dispatches them for the quick actions
  (`../reika-desktopd/README.md`).
- Writing skills return the finished text inside `<result></result>`, with at most one short note after it,
  and answer in the draft's language (pt-BR or English).
- `build-triage` and `file-organizer` run as the `hermes` user, so they only work in her granted folders.
  Today that's only `/var/lib/hermes/workspace`. Each skill says so and stops outside them. Granting a folder means
  updating `REIKA_GUARD_WORKSPACE` *and* these two skills' "Folders" line.
- **Vision (Suzu, 2026-12-12): a `deep` chat sees images natively; a `fast` chat gets them described by `deep`.**
  Three settings, all needed (VERIFIED.md Phase 6):
  - `auxiliary.vision` → llama-swap/`deep` (timeout 180 s, `deep` loads on demand). Hermes decides at chat
    creation, from the *default* model (`fast`), whether `vision_analyze` exists (`tools/vision_tools.py:953-959`;
    the chat's model is bound later, `agent/turn_context.py:616`). Without an aux backend `deep` chats lost the tool
    and Reika answered without seeing (2026-12-12 test).
  - `agent.image_input_mode = "native"`: in `auto`, an explicit aux backend forces the text detour for every chat
    (`agent/image_routing.py:413-417`).
  - `providers.llama-swap.models.<m>.supports_vision`: `deep` true, `fast` false. At call time the chat is bound, so
    `deep` gets the image inside the tool result (llama-server accepts that: 18 s, tested) and `fast` falls back to
    the aux description.
  - Composer pastes go natively to the chat model. `fast` therefore loads an mmproj (`llama-swap.yaml`, CPU only) as
    a safety net: without it llama-server's 500 "image input is not supported" is not in Hermes' strip-and-retry
    list and the image would wedge the chat. A 4K paste costs `fast` ~28 s to encode.
  `reika-ctl` starts `look`/`look-region` (like `research`) on `deep`. A Mod+A capture reaches Reika as a path under
  `/run/reika/captures/` in the summon block; she opens it with `vision_analyze`.

## Pet

Reika's pet is baked in Nix from the art package by `pet.nix`: the package's own `rig/bake.py` writes
`spritesheet.png`, `spritesheet.webp` and `pet.json` (`atlas`). `pet.json` and `spritesheet.webp` go through
`hermesHomeFiles` into `$HERMES_HOME/pets/reika-kitsune/`. The gateway reads them from the **service's** home
and sends the sheet to the desktop app (`tui_gateway/server.py` `_pet_sprite_payload`).

- **Each installed file is its own store path** (`pet.nix` `installFiles`). `hermesHomeFiles` copies a value
  only if it is a path or a whole store path (upstream `nix/moduleCommon.nix:755`). A file inside a store path
  (`"${atlas}/pet.json"`) gets written as its own text: a 79-byte "spritesheet.webp". An assertion in
  `default.nix` fails the build if that comes back.
- **Validator:** `checks.x86_64-linux.reika-pet` runs the package's `tests/test_atlas.py` unchanged, twice. The
  first run checks the Nix atlas (`REIKA_ATLAS_DIR`). The second does a sandbox bake, which is the only mode
  that checks reproducibility and `dist/`. A pixel comparison of the Nix atlas against `dist/spritesheet.png`
  follows. `reference/` (16 MB VRM) is kept out of the store with a fileset.
- **Contact sheets:** `nix build .#reika-pet-contact` gives one PNG per state (light/dark checker + a
  change strip, last→first included), the GIFs, `all.png` and `all.gif`.
- **Crispness:** the app draws one cell into a canvas of `round(192 × scale) × devicePixelRatio` pixels with
  smoothing **on** (`apps/desktop/src/components/pet/pet-sprite.tsx:191-194`, `:374`). The picture is exact
  only when `scale × devicePixelRatio = 1`. DP-1 runs at output scale 1 (Suzu, 2026-12-09). At 1.25 no
  setting was exact (153.6 px would be needed), so `display.pet.scale = 1.0`. Keep the pet's pinch/zoom at 1.
- **Roam** (strolling inside the Hermes window when idle) is an app toggle in localStorage
  (`hermes.desktop.pet-roam.v1`, off by default), not config. Suzu turns it on in the app. It only works
  with the pet inside the window, so the pet stays in-window rather than popped out.
- The activation snippet creates `pets/` and `pets/.thumbs/` as `hermes` (upstream doesn't). Without that,
  `hermes pets doctor` fails with `PermissionError` on `pets/`.
- Don't run `hermes pets …` with `sudo`: sudo drops `HERMES_HOME`, so it reads `/root/.hermes` instead.

## The secret

One sops key, `hermes_env`, holding a single env line:

    API_SERVER_KEY=<output of: openssl rand -hex 32>

Add it with `sops secrets/secrets.yaml`. The module renders it through a sops template that adds a
trailing newline: without one, Hermes' startup `.env` sanitizer rewrites the file via a 0600 temp file,
which leaves `.env` unreadable to the `hermes` group and crashes the host CLI. Hermes refuses to start the API server with a missing,
placeholder or under-16-character key, on loopback too. Clients of the API (curl, the desktop
app, later `reika-guard`'s peers) send it as `Authorization: Bearer <key>`.

## Verify

Service up and sandboxed:

    systemctl status hermes-agent --no-pager
    journalctl -u hermes-agent --no-pager -n 50          # no "Refusing to start", no context-length ValueError
    systemctl show hermes-agent -p User -p ProtectSystem -p ReadWritePaths

API bound to loopback only, and authenticated:

    ss -ltnp | grep 8642                                 # 127.0.0.1:8642, nothing on 0.0.0.0 / [::]
    curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8642/v1/models    # 401 without a key

Config and secret landed with the right owner and mode (never `cat` .env):

    ls -l /var/lib/hermes/.hermes/{config.yaml,.env,SOUL.md,.managed}
    # config.yaml 0660 root:hermes (the merge script runs as root), .env 0640 hermes:hermes,
    # SOUL.md 0640 hermes:hermes. A 0600 .env means Hermes rewrote it — see "The secret".
    ls -l /run/secrets/rendered/hermes.env               # root, 0400

The host CLI shares the service's state (in a fresh login shell):

    echo $HERMES_HOME                                    # /var/lib/hermes/.hermes
    hermes doctor
    test ! -e ~/.hermes && echo "no second HERMES_HOME"

Phase 6 skills and vision (after the switch):

    hermes skills list | grep -E 'comment-refine|writing-polish|web-research|build-triage|file-organizer'
    grep -A4 '  vision:' /var/lib/hermes/.hermes/config.yaml        # provider llama-swap, model deep
    grep -A1 '^agent:' /var/lib/hermes/.hermes/config.yaml          # image_input_mode: native
    grep -B1 -A1 supports_vision /var/lib/hermes/.hermes/config.yaml  # deep true, fast false
    curl -s http://127.0.0.1:8080/upstream/fast/props | grep -o '"vision":[a-z]*'   # true (mmproj safety net)
    # Mod+A: a new chat opens ON deep; agent.log: every `API call #n: model=deep`, no
    # `check_vision_requirements returned False`, `vision_analyze: native fast path`, and NO
    # `Processing image with vision model` (that would be the aux text detour).

Model endpoint reachable from the service:

    curl -s http://127.0.0.1:8080/v1/models | head -c 200   # llama-swap lists fast / deep

Desktop backend and app:

    systemctl status hermes-backend --no-pager           # active, User=hermes
    ss -ltnp | grep 9119                                 # 127.0.0.1:9119 only
    ls -l /run/secrets/hermes_desktop_token              # hermes hermes 0440
    hermes-desktop                                       # opens; no "cannot read" line on stderr
    grep -E 'remote|forced-local|unsafe' ~/.local/state/hermes-desktop/logs/desktop.log | tail
                                                         # "Remote Hermes backend is ready", no forced-local
    pgrep -u "$USER" -af 'hermes_cli.main'               # nothing: no Hermes process as Suzu, even minutes later
    grep -c 'local Hermes is disabled' ~/.local/state/hermes-desktop/logs/desktop.log   # >0 is fine: the stub refused
    find /var/lib/hermes -user "$USER"                   # nothing: the app wrote no files as Suzu
    stat -c %a /var/lib/hermes/.hermes                   # 2750 (2770 → "unsafe_control_permissions")
    sudo systemd-tmpfiles --create && stat -c %a /var/lib/hermes/.hermes   # still 2750: survives a boot

Web search through SearXNG only:

    grep SEARXNG_URL /var/lib/hermes/.hermes/.env        # http://127.0.0.1:8888
    grep "Web search via" /var/lib/hermes/.hermes/logs/agent.log | tail -1    # "via searxng", never exa/parallel

Pet:

    hermes pets doctor                                   # as yourself: "✓ ready", active reika-kitsune
    stat -c '%a %U' /var/lib/hermes/.hermes/pets         # 2770 hermes
    nix build .#checks.x86_64-linux.reika-pet -L         # 16 passed twice + "Nix atlas == dist/spritesheet.png"
    stat -c '%s' /var/lib/hermes/.hermes/pets/reika-kitsune/spritesheet.webp   # 12148, not ~79 (path text)
    grep -A3 'pet:' /var/lib/hermes/.hermes/config.yaml  # enabled: true, scale: 1.0, slug: reika-kitsune

