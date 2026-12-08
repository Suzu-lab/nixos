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
- Hermes is in managed mode (`HERMES_MANAGED` in the unit, `.managed` marker for shells), so the
  CLI refuses to edit Nix-owned config and names the rebuild command instead.
- `addToSystemPackages` puts `hermes` on PATH and exports `HERMES_HOME` system-wide, and Suzu is in
  the `hermes` group, so the host CLI reads the **service's** state. There is no second `~/.hermes`.
  A new login session is needed before `HERMES_HOME` shows up in your shell.
- Approvals are `manual`: Hermes' default (`smart`) lets an auxiliary LLM approve flagged commands.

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

Model endpoint reachable from the service:

    curl -s http://127.0.0.1:8080/v1/models | head -c 200   # llama-swap lists fast / deep
