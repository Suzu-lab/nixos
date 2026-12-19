# reika-desktopd

The only component that touches Suzu's desktop session (spec §3, Phases 3-4). Python stdlib, a
systemd **user** unit running as Suzu, HTTP on the Unix socket `/run/reika/desktopd.sock`, plus
the link to the Zen extension on `/run/reika/extension.sock`.

| File | What |
|---|---|
| `reika_desktopd.py` | the daemon, incl. `ExtensionBridge` (Phase 4) |
| `native_host.py` | native-messaging host Zen starts for the extension (Phase 4) |
| `zen-extension/` | "Reika for Zen", a Firefox WebExtension (MV2), ported from Clawd (MIT) |
| `zen-extension/vendor/` | Mozilla Readability + its Apache-2.0 licence, from Clawd's copy |
| `reika_ctl.py` | `reika-ctl`: summon, quick actions (Phase 6), gaming mode |
| `system-controls.sh` | `reika-ctl`: the system-wide knob commands (volume, mic gain, brightness, displays) |
| `default.nix` | user unit, `reika-ctl`, the `.xpi` and the native-host package |

## Who may call what

The role comes from the kernel (`SO_PEERCRED`), not from a token:

| Caller uid | Endpoints |
|---|---|
| Suzu (the daemon's own uid) | `POST /summon {action?}`, `/screen/user_capture {region?}`, `/status` |
| `hermes` | `POST /context/take {turn_id}`, `/screen/capture {reason}`, `/browser/get_page`, `/browser/get_draft`, `/browser/put_draft {grant_id, turn_id, text}` |
| anyone else | 403 |

`/run/reika` is `0750 suzu:hermes` and the socket is `0660`, so other users can't even reach it.
There's no token because the agent's terminal runs as `hermes` and could read one.
For the same reason, the daemon makes every sensitive decision itself:

- **`/screen/capture`** (the agent asks): a zenity yes/no on Suzu's desktop with Reika's reason,
  labelled as text she wrote. Deny is the default button. Deny, close, or no answer in 60 s means no.
  One request at a time, at most one per 30 s, and none for 120 s after a deny.
- **`/screen/user_capture`** (Suzu pressed the key): no dialog; the key press is consent. The PNG
  is held with the summon context and named in the chat turn by reika-guard. Esc in the region picker
  returns `409 {"cancelled": true}` and reika-ctl stops quietly.
- **`/browser/put_draft`** needs the live summon grant: right grant id, same turn as the
  `/context/take` that handed it out, unused, under 300 s old, and the extension must report the
  tab and field focused **now** are the ones captured at summon. Tab and field ids the caller
  sends are ignored. One attempt per grant.
- **Write-back focus rule** (Phase 6, Suzu 2026-12-09): Zen does **not** have to be focused at put
  time, since the Hermes composer usually is. At summon the daemon records the niri id of the focused Zen
  window and every Zen window's `focus_timestamp`. The write is refused if any **other** Zen window
  (private ones included; niri sees them, the extension doesn't) has been focused since, if a new
  Zen window was opened and focused, or if the summoned window is gone. If the window list can't
  be read at summon, no grant is given.
- **Summon context** is held in memory and handed out once: 60 s for a quick action, 180 s for a
  plain summon (Mod+G, Suzu types first). Nothing goes to disk. `/summon/cancel` drops it and its
  grant; reika-ctl calls it when an action fails before the chat starts.
- **Selection** (Suzu, 2026-12-14): with Zen focused and the extension seeing the tab, only the
  tab's own selection counts (none highlighted = no selection; Wayland's primary selection is the
  last highlight in any app and may be hours old). Outside Zen: the primary selection, and the
  reply's `selection_excerpt` goes into the chat title so a stale one shows. `refine` never gets a
  selection.
- **Replaced grants:** a new summon replaces the grant. If the earlier turn's write-back then
  arrives, it is refused and Suzu gets a notification (the last 8 ids are remembered).
  Captures go to `/run/reika/captures/` (tmpfs, 0640 group hermes); files older than 10 min are
  deleted on the next request of any kind.
- Requests: body ≤ 256 KiB (negative lengths refused), 10 s socket timeout, ≤ 16 connections,
  unit `MemoryMax=128M`, `TasksMax=64`.

There's no endpoint that clicks, types, submits or injects input.

The browser endpoints answer 503 while the Zen extension isn't connected, and 409 when it refuses
(no web page active, field gone, not a text field). `get_page`/`get_draft` read the **active tab**
of the last focused Zen window only; tab ids from the caller are ignored.

- **Read limits:** one read at a time, at least 3 s apart (`READ_MIN_GAP`), so a hermes-uid loop
  can't turn them into a live feed (Security review H1/L1). Excess calls get 429. Each read flashes
  👁 on the toolbar button.
- **Reads don't need Zen focused** (Suzu, 2026-12-09), so "what's this page?" works from the Hermes app.
- **Summon** captures page and draft only while Zen (`app_id` `zen-beta`/`zen`) is the focused
  window, and only if the extension's tab is in a focused Zen window. A private window is
  invisible to the extension, and its "last focused" falls back to the newest normal window
  (review M3).

## Zen extension (Phase 4)

Suzu chose native messaging over the spec's 127.0.0.1 WebSocket and pairing code (2026-12-09):

```
Zen ── Reika for Zen ──stdio──► reika_desktopd host (Nix, runs as Suzu) ──► /run/reika/extension.sock
                                                                               0600 suzu, SO_PEERCRED
```

- Nothing listens on the network, and the unit keeps `RestrictAddressFamilies=AF_UNIX`.
- `hermes` can't open `extension.sock` (0600, and the uid is checked again at accept).
- "Pairing" means two things: the host manifest's `allowed_extensions` (only
  `reika-desktopd@yosai.local` may start the host) and the uid check. The newest connection wins,
  so a Zen restart replaces the old link and fails its pending requests.
- Protocol: one JSON object per line. Daemon → `{id, method, params}`, where the method is
  `snapshot`, `getPage`, `getDraft` or `putDraft`. Extension → `{id, result|error}`, plus
  `{type: "hello"}` once. Lines over 2 MiB drop the link. Timeouts: snapshot 1.5 s, page 15 s,
  draft 3 s, put 5 s.
- The extension only answers requests. It never clicks, presses keys or submits.
  - `putDraft` refuses unless the active tab and the focused field are the ones named. The daemon
    checked this against the grant; the extension checks again just before writing.
  - It refuses if the element isn't an editable text field (`textarea`, text-like `input`, but
    never `password`; or contenteditable, including inside open shadow roots).
  - **Sensitive inputs never count as text fields**, for reading or writing: `autocomplete` `cc-*`,
    `one-time-code`, `current-password`/`new-password`, `username`, `webauthn`, and
    `inputmode=numeric` (review H1).
  - Focus is re-checked inside the same injected call that writes (review L2).
  - Field ids are random tokens kept in the extension's content-script sandbox. The page can't
    read or forge them, and a reload invalidates them.
  - Writing uses the native value setter + `input` (no synthetic `change`, which pages often turn
    into a submit; review L3), or `execCommand('insertText')` for rich editors. That fires trusted
    `beforeinput`/`input`, never key or click events.
- **Restore**: after a write the toolbar badge shows ↺. The popup shows the previous draft with a
  "Restore previous draft" button (one level, same tab and field, as long as that field still exists).
- Page text: Clawd's Reddit extractor (post + comments), then Mozilla Readability, then visible
  text. Capped at 24,000 chars. Unlike Clawd, it never scrolls the page.
- Private windows: extensions don't run there (Firefox default; the policy doesn't change it).

## Install

- `../../programs/zen.nix` (only when this module is enabled):
  - `policies.ExtensionSettings` force-installs `file://<store>/reika-zen-extension-<v>.xpi`.
  - `Preferences."xpinstall.signatures.required" = false`, locked (Suzu, 2026-12-09: unsigned).
  - `nativeMessagingHosts = [ zenExtension.nativeHost ]`.
  - `ExtensionSettings."*".install_sources = [ "https://addons.mozilla.org/*" ]`: hand installs
    only from AMO. With signature checks off, this stops an unsigned file install from taking
    Reika's id (review L4). Policy installs, Firefox Sync and existing add-ons are unaffected.
    Declaring every add-on in zen.nix and turning off add-on sync is a possible later task.
- Policies may set the pref only because Zen is built with `MOZ_REQUIRE_SIGNING=false`. If a Zen
  update flips that, the pref is ignored and the extension stops installing.
- **Versioning (review M1):** Zen re-tries the `file://` install on every start, but installs it
  only when its version is **newer** than the installed one.
  - `zen-extension.lock.json` maps each released version to the hash of `zen-extension/`.
  - The build fails if the sources changed under an existing version. To fix it, bump `version` in
    `manifest.json`, rebuild, add the hash from the error message, then **restart Zen**.
  - Never edit a recorded entry once that version has been switched to. The build also fails if
    the manifest version isn't the highest one in the lock (Zen refuses downgrades).
- On Zen, nixpkgs' `wrapFirefox` links the host manifest into `~/.mozilla/native-messaging-hosts/`
  at each launch. Zen has no `MOZ_SYSTEM_DIR` patch.
- **Leaving Home Manager:** the host is a plain package (`zenExtension.nativeHost`, the manifest
  under `lib/mozilla/native-messaging-hosts/`). Without HM:
  - wrap Zen yourself (`wrapFirefox zen-unwrapped { nativeMessagingHosts = [ … ]; }`; the Zen
    flake documents this override), or place the manifest as
    `~/.mozilla/native-messaging-hosts/reika_desktopd.json` with hjem, nix-maid or stow;
  - policies go to the unwrapped Zen's `policies` override, as the HM module does today.

## Client: `reika-ctl` (Phase 6)

```sh
reika-ctl summon                    # Mod+G: capture context, focus the Hermes app; your next message gets it
reika-ctl summon --action <id>      # quick action: capture, start a new chat, show it in the app
reika-ctl capture [--region]        # key-press capture only
reika-ctl status
reika-ctl gpu-free | gpu-back       # gaming mode: park `deep`, free the GPU / bring it back
reika-ctl volume|mic-gain|brightness <ticks>   # system-wide, for the knobs (below)
reika-ctl displays-toggle           # all monitors off/on
```

A quick action runs, as Suzu:
1. `POST /summon {action}` (and `/screen/user_capture` for the looks);
2. a new chat on the desktop backend's `/api/ws` (`session.create`), the action's skill expanded by
   `command.dispatch`, then `prompt.submit`;
3. `hermes-desktop hermes://open/<id>` (the running app's single-instance relaunch) and
   `niri msg action focus-window` on app_id `hermes`;
4. it stays connected until the turn ends (max 10 min), so the chat never has zero clients
   while the app attaches.

- The backend token comes from the app's own `~/.config/Hermes/connection.json` (written by its
  launcher from sops `hermes_desktop_token`). It's never printed, and it's sent only to a loopback URL.
- The client never sends `client.capabilities`, so approvals and other server→client requests go
  to the app, never to it.
- Every failure ends in a desktop notification titled "Reika", in plain words; details go to
  stderr. Nothing a key starts fails silently.
- One run per action at a time (`$XDG_RUNTIME_DIR/reika-ctl-<action>.lock`); a second press says
  "already running".
- **Refine needs the text box:** no grant at summon (caret not in a Zen box) → stop before any chat,
  notification "click into your draft and press again".
- **Polish** copies the text inside the last `<result>` to the clipboard (`wl-copy`) and says so.
  It still never writes into an app.
- Cold `deep` → notification "loading the deep model, about 30 seconds". A turn over 20 s that ends
  while Hermes is not focused → "answer is ready". An error status or a 10 min timeout is notified.
- The Hermes window: 10 s wait, 30 s when the key started the app; if it never appears, reika-ctl
  says so and stays attached until the turn ends.
- Timings in reika-ctl's JSON count from process start (the key press): `submitted_s`,
  `first_token_s` (thinking included), `first_text_s` (first answer text), `total_s`, `status`.
  `--reasoning <effort>` sets a per-chat reasoning effort (Gate 6 A/B).
- **Model and effort for writing** (Suzu, 2026-12-14): `refine` and `polish` run at **low** reasoning
  (A/B on polish: low read best, ~11 s on fast, same as high; none ~4 s). When llama-swap's
  `/running` lists `deep` as ready, refine uses `deep` (low) and polish uses `deep-quick` (the same
  deep process with thinking off, `setParamsByID` in `../companion/llama-swap.yaml`; deep at low
  thought 700–1,500 tokens per polish, 44–110 s). Else both use `fast`; they never load `deep`.
  Deep's writing is much better (grammar and phrasing, not only spelling: Suzu). A per-chat effort
  beats Hermes' `reasoning_overrides.deep = high` (pinned `tui_gateway/agent_factory.py:694`).
  `runs.jsonl` records the model of each run.

| Action id | Skill | What it asks | Write-back |
|---|---|---|---|
| `refine` | comment-refine | refine the draft in the focused Zen text box, in the page's context | yes: `<result>` → box, by reika-guard |
| `polish` | writing-polish | polish the selected text | no; `<result>` → clipboard (wl-copy) |
| `research` | web-research | research the selection, or the page's topic; chat runs on **`deep`** | no |
| `look` | — | capture the **focused output** only (`grim -o`, name from `niri msg focused-output`; refuses if niri names none — never all monitors), scaled to ≤ 1568 px long edge (`grim -s`; Hermes' native-image cap, which it otherwise reaches by halving 3840 → 960); "what am I looking at" (vision on `deep`) | no |
| `look-region` | — | capture a dragged region (slurp); same question | no |

The prompts are adapted from Clawd's quick actions (`src/shared/quick-actions.ts`).

- **Looks carry no text** (Suzu, 2026-12-14): for `look` and `look-region` the summon context has
  no selection and no draft, only the focused window (niri `app_id` + title) and, in Zen, the page
  title and address. The window is the focused one at summon, not read from the image.
- **Gaming mode** (Suzu, 2026-12-14): every action first reads llama-swap's model list
  (`127.0.0.1:8080/v1/models`) for its model (`fast`, or `deep` for `look`, `look-region`,
  `research`). If `deep` is missing (the CPU config from `reika-ctl gpu-free`), the action stops
  before any capture and notifies: run `reika-ctl gpu-back`. A listed model that is not loaded
  yet passes; llama-swap loads it.

  `gpu-free` points llama-swap's `active.yaml` symlink at `../companion/llama-swap-cpu.yaml` and
  restarts only that container; `gpu-back` reverses it. Both wait for the model list and check that
  `deep` is gone or back before saying so; if the restart fails, the symlink is put back. The cockpit
  and `rp-off` call them too. A NixOS activation also resets the symlink to the GPU config.

**System-wide controls** are not about Reika. They are in `reika-ctl` so there is one CLI, and because
an OpenDeck knob sends one command with a signed tick count (`%d`; + is clockwise). The wrapper sends
them to `system-controls.sh` before Python starts (~77 ms per call, too slow for a knob). Steps per
tick: volume 3 %, mic gain 3 %, brightness 5 %. Anything but an integer is a usage error (exit 2).

**Refine write-back** (Suzu, 2026-12-09): Reika doesn't call `browser_put_draft` herself. Hermes defers
every plugin tool behind Tool Search, and in live runs she kept reaching for `browser_exec` instead.
reika-guard's `post_llm_call` hook takes the text inside her final `<result></result>` and sends it
with the grant, once. The daemon's checks still apply. No `<result>`, nothing is written. The
summon note tells her this and not to use browser tools. Grant lifetime is 300 s. Each write-back
outcome shows up as a desktop notification from the daemon ("put her version in the box" / "NOT put in the box
(reason)"), because the chat shows `<result>` either way. A refusal is only notified for the real grant id.

### Keys

| Key | Command |
|---|---|
| `Mod+G` | `reika-ctl summon` |
| `Mod+A` | `reika-ctl summon --action look` |
| `Mod+Shift+A` | `reika-ctl summon --action look-region` |

(`modules/desktop/niri/keybinds.nix`.)

### OpenDeck (Ajazz AKP03E)

OpenDeck's key layout lives in its GUI (`~/.config/opendeck/`), not in Nix. Map each LCD key to a
**command** action:

| LCD | Label | Command |
|---|---|---|
| 1 | Summon | `reika-ctl summon` |
| 2 | Refine my draft | `reika-ctl summon --action refine` |
| 3 | Polish selection | `reika-ctl summon --action polish` |
| 4 | Look at screen | `reika-ctl summon --action look` |
| 5 | Look at region | `reika-ctl summon --action look-region` |
| 6 | Research | `reika-ctl summon --action research` |

| Knob | Gesture | Command |
|---|---|---|
| 1 | rotate | `reika-ctl mic-gain %d` |
| 2 | rotate | `reika-ctl volume %d` |
| 3 | rotate | `reika-ctl brightness %d` |
| 3 | down | `reika-ctl displays-toggle` |

Gaming mode has no key: run it in a terminal or from the cockpit.

## Sandbox

Only `NoNewPrivileges`, `RestrictAddressFamilies=AF_UNIX`, `LockPersonality` and
`SystemCallArchitectures`. In a user unit, `PrivateNetwork`/`ProtectSystem`/`ProtectHome` make
systemd add a user namespace. Inside it, the hermes uid from `SO_PEERCRED` reads as `nobody` and
`chgrp hermes` fails.

## Verify

```sh
tests/companion/phase3/run.sh -q                   # daemon, bridge and plugin (fakes for desktop + Zen)
tests/companion/phase4/run.sh                      # Gate 4 e2e: headless Zen, real extension + host, 21 checks

# after the switch (and a re-login or `systemctl --user start reika-desktopd`)
systemctl --user status reika-desktopd --no-pager
stat -c '%a %U:%G %n' /run/reika /run/reika/desktopd.sock   # 750 suzu:hermes, 660 suzu:hermes
reika-ctl status                                    # {"ok": true, "extension": false}
reika-ctl summon                                    # {"held": true, ...} and the Hermes window gets focus
sudo -u hermes curl -s --unix-socket /run/reika/desktopd.sock -d '{}' http://x/context/take   # context once
sudo -u hermes curl -s --unix-socket /run/reika/desktopd.sock -d '{}' http://x/context/take   # {}
sudo -u nobody curl -s --unix-socket /run/reika/desktopd.sock -d '{}' http://x/status         # permission denied

# Phase 4, after the switch + restarting the user unit + restarting Zen
stat -c '%a %U %n' /run/reika/extension.sock        # 600 suzu
readlink ~/.mozilla/native-messaging-hosts/reika_desktopd.json   # /nix/store/…-reika_desktopd.json/…
reika-ctl status                                    # {"ok": true, "extension": true}
# Zen: about:addons lists "Reika for Zen" (cannot be removed); the toolbar button has no "!" badge.
sudo -u hermes curl -s --unix-socket /run/reika/extension.sock http://x/   # permission denied
# With a web page in front: hermes side reads it
sudo -u hermes curl -s --unix-socket /run/reika/desktopd.sock -d '{}' http://x/browser/get_page | head -c 300

# Phase 6
reika-ctl summon --action nope                      # usage error, exit 2
reika-ctl summon --action polish                    # select some text first; a new chat opens in the app
                                                    # and prints {"session": ..., "first_token_s": ..., "end": "message.complete"}
# Write-back: in Zen, type in a text box, press OpenDeck "Refine my draft" (or the command above).
# The chat opens in Hermes, Reika's version replaces the draft (badge ↺; popup → Restore).
# Look without text: select some text, press Mod+A; the chat's context names the window, no selection.
# Gaming mode: reika-ctl gpu-free, then Mod+A → notification "the GPU is freed … gpu-back",
# no screenshot taken; reika-ctl gpu-back, then Mod+A works again.
# Knobs: each should move by one step and back; the PATH client is the new one
reika-ctl volume 1; reika-ctl volume -1; reika-ctl brightness -1; reika-ctl brightness 1
reika-ctl volume x                                  # error, exit 2
# Refusal check: same, but focus ANOTHER Zen window before Reika answers → journalctl --user -u reika-desktopd
#   shows "put_draft refused: another Zen window was focused after the summon".
reika-ctl capture && file /run/reika/captures/$(ls -t /run/reika/captures | head -1)
                                                    # PNG = the FOCUSED output scaled to <= 1568 px long edge
                                                    # (DP-1 4K -> 1568 x 882), never the bounding box of every monitor
tests/companion/phase6/probe_autosubmit.py          # protocol probe (Hermes env python), see its docstring
```

The e2e test (`tests/companion/phase4/`) builds a test Zen (`zen-under-test.nix`): the same unwrapped
Zen, wrapper and evaluated policies, with only this extension in `ExtensionSettings`, so it runs
offline. It drives Zen over WebDriver BiDi (geckodriver refuses non-Firefox binaries) and sets
`MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1` so it can open the popup page and click Restore. Headless Zen
hides its first tab from the tabs API, so the test opens a new one. Check 7 restarts on the same
profile with a `version + ".1"` build (`bumped = true`) and expects the new version's hello.

## Residual risks (Phase 4)

- **A grant is a no-prompt write into the page** (review M2; Suzu, 2026-12-09: accepted, as the
  spec does). A thread can tell Reika to slip something into the rewrite, e.g. a fact from her
  memory, which sits in her prompt. Page scripts (autosave, analytics) see the box's `input`
  events and can read the text before Suzu reviews it. Only URLs in the text are egress-checked.
- **Unprompted reads.** Anything running as `hermes` can read the front tab and the focused
  (non-sensitive) field, rate-limited and badge-flashed, even while Suzu is in another app.
- **The "same turn" part of a grant is plugin-only** (review L5). The daemon receives the turn id
  that was stored with the grant. A hermes process that ran `/context/take` itself (the terminal
  can) passes it. What the daemon enforces: single use, 300 s, same tab and field focused.
- **Extension id** `reika-desktopd@yosai.local` isn't claimed on AMO. Someone could publish a
  signed add-on with that id there, and the AMO-only rule would allow it, but only if Suzu clicks
  install. about:debugging "Load Temporary Add-on" isn't gated either, but that also needs Suzu's
  hands.
- **Newest connection wins** on `extension.sock`. A second Zen instance or profile running as Suzu
  takes the link (logged as a warning).

