# Reika on Hermes — the agent itself, as a native NixOS service.
#
# Upstream module: inputs.hermes-agent.nixosModules.default (nix/nixosModules.nix at the pinned rev).
# It creates the `hermes` system user, keeps state in /var/lib/hermes (HERMES_HOME =
# /var/lib/hermes/.hermes), deep-merges `settings` into config.yaml on every activation, and
# appends `environmentFiles` to $HERMES_HOME/.env (0640 hermes:hermes) at activation.
#
# Spec: docs/companion/SPEC.md, Phase 2. Built in three separately activated steps:
#   (a) service up, minimal config
#   (b) model routes + toolsets
#   (c) memory (built-in, Hermes defaults — no settings here)
# then the desktop app + its backend (not in the spec's list; needed for Gate 2).
# See README.md in this folder for what each piece does and how to verify it.
{
  config,
  lib,
  pkgs,
  inputs,
  username,
  ...
}:
let
  cfg = config.suzu.ai.hermes;
  inherit (config.services.hermes-agent) backend;
  inherit (lib) mkEnableOption mkIf;
  # Phase 5: the pet atlas baked in Nix from assets/companion/pet/reika-kitsune (see pet.nix).
  reikaPet = pkgs.callPackage ./pet.nix { };
in
{
  imports = [ inputs.hermes-agent.nixosModules.default ];

  options.suzu.ai.hermes.enable = mkEnableOption "Reika as a native Hermes Agent service";

  config = mkIf cfg.enable {
    # hermesHomeFiles writes any value that is neither a path nor a whole store path as literal text
    # (upstream moduleCommon.nix mkDocumentTree), so a pet file given as "${drv}/file" would install
    # the path string instead of the image. Fail the build instead.
    assertions = [
      {
        assertion = lib.all (n: lib.isStorePath config.services.hermes-agent.hermesHomeFiles.${n}) [
          "pets/reika-kitsune/pet.json"
          "pets/reika-kitsune/spritesheet.webp"
        ];
        message = "hermesHomeFiles: the pet files must be whole store paths, or they install as text (see pet.nix installFiles).";
      }
    ];

    # One env file holding `API_SERVER_KEY=<64 hex chars>`. Root-owned is enough: only the
    # activation script reads it, and it copies the contents into $HERMES_HOME/.env.
    # Hermes refuses to start the API server without a key of >= 16 non-placeholder chars,
    # even on loopback (gateway/platforms/api_server.py `_api_key_passes_startup_guard`).
    sops.secrets.hermes_env = { };

    # Rendered with a guaranteed trailing newline. Without one, Hermes' startup
    # `sanitize_env_file()` (hermes_cli/config.py:2338) rewrites .env to add it, through a mkstemp
    # temp file (0600) with preserve_mode=False — so .env ends up 0600 hermes:hermes and the host
    # CLI dies with PermissionError at import. A trailing blank line is preserved verbatim, so an
    # extra newline here is harmless if the sops value already ends in one.
    sops.templates."hermes.env".content = "${config.sops.placeholder.hermes_env}\n";

    # Session token shared by the desktop backend (reads it as `hermes`) and the desktop app's
    # launcher (reads it as Suzu, via the `hermes` group). Raw token on one line, nothing else.
    sops.secrets.hermes_desktop_token = {
      owner = config.services.hermes-agent.user;
      group = config.services.hermes-agent.group;
      mode = "0440";
    };

    # Hermes Desktop (Electron). The NixOS module ships no desktop option, so the wrapper is built
    # here. It differs from upstream's Home Manager wrapper on purpose, because there HERMES_HOME
    # belongs to the user and here it belongs to the `hermes` service user:
    # - The backend is handed over as a saved REMOTE connection (Electron userData connection.json,
    #   `mode: remote`), not via HERMES_DESKTOP_REMOTE_URL/_TOKEN. With the env pair the app's
    #   connection registry still makes "This device" primary, routes the window there and spawns a
    #   forced-local gateway as Suzu, which dies on the service-owned HERMES_HOME
    #   ("unsafe_control_path ... owned by uid 990, expected uid 1000"). connection.json is migrated
    #   into a registry whose primary is the remote entry (apps/desktop/electron/connection-registry.ts:1594).
    # - The desktop keeps its OWN HERMES_HOME (~/.local/state/hermes-desktop) for its registry, UI
    #   prefs and logs. Pointed at the service's, it wrote suzu-owned files into /var/lib/hermes.
    # - Rewritten at every launch from the sops token, and the registry dropped so it is re-derived:
    #   the file is the only source, so a rotated token or a stray connection never sticks.
    #   connection.json is 0600 in Suzu's home and holds a token he can already read.
    # Never --set the token: makeWrapper writes --set values into the world-readable store.
    environment.systemPackages = [
      (config.services.hermes-agent.package.hermesDesktop.override {
        # Every local Hermes action of the app (`gateway ensure` for "This device", the
        # default-plugins pass, update checks) runs HERMES_DESKTOP_HERMES, which the app trusts
        # without a probe (apps/desktop/electron/main.ts shouldTrustHermesOverride). Even with the
        # remote primary, a startup task spawned `hermes gateway run` as Suzu ~7 s after boot. A stub
        # that always fails makes that impossible by construction; the remote connection never
        # uses it. Side effect: "This device" shows as unreachable in the app. That's intended.
        extraEnv.HERMES_DESKTOP_HERMES = "${pkgs.writeShellScript "hermes-desktop-no-local" ''
          echo "hermes-desktop: local Hermes is disabled on this machine; the app uses hermes-backend.service as the hermes user" >&2
          exit 1
        ''}";
        extraRun = [
          ''
            export HERMES_HOME="''${XDG_STATE_HOME:-$HOME/.local/state}/hermes-desktop"
            _userdata="''${XDG_CONFIG_HOME:-$HOME/.config}/Hermes"
            mkdir -p -m 700 "$HERMES_HOME" "$_userdata"
            if [ -r ${backend.sessionTokenFile} ]; then
              _token="$(tr -d '\r\n' < ${backend.sessionTokenFile})"
              ( umask 077
                printf '{"mode":"remote","remote":{"url":"%s","token":{"encoding":"plain","value":"%s"}},"profiles":{}}\n' \
                  ${lib.escapeShellArg "http://${backend.host}:${toString backend.port}"} "$_token" \
                  > "$_userdata/connection.json" )
              unset _token
              rm -f "$HERMES_HOME/gateway-connections.json"
            else
              echo "hermes-desktop: cannot read ${backend.sessionTokenFile} (are you in the hermes group?)" >&2
            fi
          ''
        ];
      })
    ];

    services.hermes-agent = {
      enable = true;

      environmentFiles = [ config.sops.templates."hermes.env".path ];

      # Not secret; written into $HERMES_HOME/.env by activation. SearXNG from the companion compose
      # stack, published on host loopback only (modules/ai/companion/docker-compose.yml).
      environment.SEARXNG_URL = "http://127.0.0.1:8888";

      # `hermes serve` as its own unit (hermes-backend.service): same user, sandbox and HERMES_HOME as
      # the gateway, and the /api/ws + /api/pty sockets Hermes Desktop talks to. `serve`, not
      # `dashboard`: no browser admin panel. Loopback only; the token pins the session so the app
      # and the backend agree across restarts (without it the backend mints a new one each start).
      backend = {
        mode = "serve";
        host = "127.0.0.1";
        port = 9119;
        sessionTokenFile = config.sops.secrets.hermes_desktop_token.path;
      };

      # Puts `hermes` on PATH and exports HERMES_HOME system-wide, so `hermes doctor` /
      # `hermes pets` run by Suzu read the service's state instead of making a second ~/.hermes.
      # It also makes config.yaml group-writable (0660).
      addToSystemPackages = true;

      # reika-guard (Phase 3): risk table, taint, untrusted wrapping, URL egress, summon context,
      # screen_capture. Linked as plugins/nix-managed-reika-guard; user plugins are opt-in, so it is
      # also listed in settings.plugins.enabled below. See reika-guard/README.md.
      extraPlugins = [
        (pkgs.runCommand "reika-guard" { } ''
          mkdir -p $out
          cp ${./reika-guard}/*.py ${./reika-guard}/plugin.yaml ${./reika-guard}/LICENSE.clawd \
             ${./reika-guard}/README.md $out/
        '')
        # reika-extract (Phase 6): local web_extract backend (fetch + readable text, no JavaScript,
        # no cloud). Selected below with web.extract_backend. See reika-extract/README.md.
        (pkgs.runCommand "reika-extract" { } ''
          mkdir -p $out
          cp ${./reika-extract}/*.py ${./reika-extract}/plugin.yaml ${./reika-extract}/README.md $out/
        '')
      ];

      # Persona. Hermes reads SOUL.md from HERMES_HOME, not from the working directory.
      hermesHomeFiles = {
        "SOUL.md" = ./SOUL.md;
        # Desktop identity card: display name "Reika", pink, and her portrait. Set once in the
        # desktop app (it saves profile.yaml + assets/avatar.png on the service side), then copied
        # here. Re-installed on every activation like SOUL.md, so the repo is the source of truth:
        # an edit made in the app lasts until the next rebuild. Change it here instead.
        "profile.yaml" = ./profile.yaml;
        "assets/avatar.png" = ../../../assets/companion/avatar.png;
        # Reika's pet: the Nix-built atlas (pet.nix; validated by checks.x86_64-linux.reika-pet).
        # The gateway reads pets/<slug>/ from the SERVICE's HERMES_HOME and sends the sheet to the app
        # (tui_gateway/server.py _pet_sprite_payload). Only this folder is installed; pets/ itself
        # stays writable for pets/.thumbs/ (see hermes-home-mode below).
        # Each value must be a whole store path, or it is installed as text (see pet.nix installFiles).
        "pets/reika-kitsune/pet.json" = reikaPet.installFiles."pet.json";
        "pets/reika-kitsune/spritesheet.webp" = reikaPet.installFiles."spritesheet.webp";
      };

      settings = {
        # llama-swap from the companion compose stack, published on host loopback only, as a NAMED
        # provider so the model picker offers exactly fast and deep. With `provider: custom` the
        # picker lists every model llama-swap serves (chat, fast-agents, fast-bolt too), and picking
        # `chat` would load a second GPU model next to deep. `discover_models: false` pins the row
        # to the declared ids and skips the live probe (hermes_cli/model_switch_providers.py:993).
        # `models` is a MAPPING so each model carries its own context window: `model.context_length`
        # below covers only the default model, and a chat switched to `deep` otherwise fell back to
        # 256,000 tokens ("Could not detect context length for model 'deep'"), i.e. no compression
        # until ~217k while llama-server stops at 65,536. Read by
        # hermes_cli/config_providers.py:554 get_custom_provider_context_length.
        # No key: a keyless loopback endpoint gets a `no-key-required` placeholder.
        providers.llama-swap = {
          name = "llama-swap";
          base_url = "http://127.0.0.1:8080/v1";
          # Every llama-swap model runs `-c 65536 --parallel 1` (modules/ai/companion/llama-swap.yaml).
          # supports_vision: native image input per chat model (agent/image_routing.py:141-173).
          # `fast` has an mmproj only as a safety net for composer pastes (llama-swap.yaml), so false.
          models = {
            fast = {
              context_length = 65536;
              supports_vision = false;
            };
            deep = {
              context_length = 65536;
              supports_vision = true;
            };
            # The same deep process with thinking off (llama-swap.yaml `setParamsByID`; Suzu,
            # 2026-12-14): reika-ctl's polish when deep is warm. Also in the app's model picker.
            deep-quick = {
              context_length = 65536;
              supports_vision = false;
            };
          };
          discover_models = false;
        };

        model = {
          provider = "llama-swap";
          # Same URL as the provider entry. Kept rather than deleted: the module's config merge
          # never removes keys from config.yaml, so dropping it here would leave it on disk anyway.
          base_url = "http://127.0.0.1:8080/v1";
          default = "fast";
          # Every llama-swap model runs `-c 65536 --parallel 1`. Pinned rather than probed,
          # because llama-swap sits between Hermes and llama-server. Hermes' floor is 64,000.
          context_length = 65536;
        };

        # Tool Search: MCP/plugin tools and cold built-ins hide behind tool_search/tool_describe/
        # tool_call and load on demand (tools/deferral.py). Already the default at this pin
        # ("auto", an alias of "on"); pinned so an upstream default change cannot switch it off.
        # Live before pinning: tier 1, 15 core tools eager, 6 deferred (~5.2k tokens), listing
        # within the 5%-of-context budget. `fast` keeps the full toolset (Gate 1: 9/10).
        tools.tool_search.enabled = "on";

        # Phase 6: Reika's quick-action skills (ported from Clawd, MIT), read-only from the store.
        # Each is also a /skill-name command; reika-ctl dispatches them for the quick actions.
        skills.external_dirs = [ "${./skills}" ];

        # Side tasks pinned to `fast`. Their default (`provider: auto`) inherits the session's main
        # model, so in a `deep` chat compression and titles would run on the slow heavy reasoner.
        # `fast` clears the 64k floor the compression model needs on its own (-c 65536).
        # background_review is left on its default (main model, warm cache) until step (c): it is
        # what writes built-in memory.
        auxiliary = {
          compression = {
            provider = "llama-swap";
            model = "fast";
          };
          title_generation = {
            provider = "llama-swap";
            model = "fast";
          };
          # Image ROUTE (Suzu, 2026-12-12): a `deep` chat sees images natively; a `fast` chat gets them
          # described by `deep` (this block). Three settings together, verified in docs/companion/LOG.md:
          # - this explicit aux backend keeps `vision_analyze` in every chat: Hermes decides whether the
          #   tool exists at chat creation, from the DEFAULT model (`fast`), before the chat's model is
          #   bound (tools/vision_tools.py:953-959, agent/turn_context.py:616);
          # - `agent.image_input_mode = "native"` (below) overrides the rule that an explicit aux backend
          #   forces the text detour for every chat (agent/image_routing.py:413-417);
          # - `supports_vision` per model (providers.llama-swap.models): at call time the chat is bound,
          #   so `deep` gets the image inside the tool result, `fast` falls back to this aux call.
          # timeout: `deep` loads on demand onto the GPU; the 30 s default can expire mid-load.
          vision = {
            provider = "llama-swap";
            model = "deep";
            timeout = 180;
          };
        };

        # Images attach natively whatever the aux setting (see auxiliary.vision above). Also applies to
        # images pasted into the composer: in a `fast` chat they go to fast's mmproj safety net.
        agent.image_input_mode = "native";

        # deep's chat template takes reasoning_effort low | high | xhigh only; Hermes' default is
        # "medium", so every deep turn opened with a 400 and Hermes' "Reasoning-effort recovery:
        # dropping reasoning config" retry (~4 s). `high` = what the retry ended up running (Suzu,
        # 2026-12-14). Per-model, spelling-tolerant match (hermes_constants.py:1321-1382); fast keeps
        # the global default.
        agent.reasoning_overrides.deep = "high";

        # No unprompted outbound traffic, and nothing installed outside Nix.
        # - allow_lazy_installs: off stops the startup "default plugins" pass (fetches the online
        #   plugin catalog and installs/enables plugins into HERMES_HOME) and runtime PyPI installs of
        #   backend packages (hermes_cli/default_plugins.py:292). Extras go through the module's
        #   extraDependencyGroups / extraPlugins instead.
        # - updates.check: passive version banner checks (Nix owns updates; `hermes update --check`
        #   still works on demand).
        # - plugins.auto_update_check_hours = 0: the gateway's daily plugin update check.
        # - model_catalog: curated cloud-model lists from Nous' docs site, refreshed every 20 min;
        #   irrelevant to a llama-swap-only setup (hermes_cli/model_catalog.py).
        # Accepted, no off switch at this pin (Suzu, 2026-12-07): models.dev/api.json and
        # openrouter.ai/api/v1/models metadata GETs — public, unauthenticated, no chat content.
        # Tool egress (web_extract, browser) is Phase 3's URL-egress work.
        security.allow_lazy_installs = false;
        updates.check = false;
        plugins.auto_update_check_hours = 0;
        plugins.enabled = [
          "reika-guard"
          "reika-extract"
        ];
        model_catalog.enabled = false;

        # Hermes' default is "smart": an auxiliary LLM decides whether a flagged command is
        # safe. With a 4B model as the auxiliary, that is not a call it should make.
        approvals.mode = "manual";
        # No standing "always allow" (spec Phase 3 "Commands"). Hermes offers [a]lways on every
        # prompt and a plugin cannot hide it; in managed mode the answer is kept in memory only
        # (save_config refuses), and this list REPLACES whatever is on disk at each activation
        # (the module's merge is deep on dicts only), so nothing permanent survives a rebuild.
        command_allowlist = [ ];

        # Web search through our own SearXNG only. Without a configured backend, web_search/web_extract
        # fall back to a keyless tier of PUBLIC cloud endpoints (mcp.exa.ai, search.parallel.ai,
        # api.keenable.ai, Firecrawl — plugins/web/keyless_mcp.py), on by default, so queries would
        # leave the machine. keyless_rescue (retry a failed call through that tier) goes too.
        # SearXNG is search-only. web_extract goes to our own local backend (reika-extract, Phase 6,
        # Suzu 2026-12-10): no Firecrawl stack needed. Hermes' SSRF gate and website policy run first;
        # reika-guard's exact-URL egress rule and outside-content wrapping apply as for any web tool.
        # Replaces the spec's `searxng_mcp`: same instance, native backend, no MCP server process.
        web = {
          search_backend = "searxng";
          extract_backend = "reika-local";
          keyless_fallback = false;
          keyless_rescue = false;
        };

        # browser_exec (Hermes' own browser automation) drives a Chromium over CDP; Zen can't be used.
        # Suzu, 2026-12-09: give Reika her own, from nixpkgs (pinned by the flake), instead of letting
        # Hermes download one (`hermes pm install chromium`; lazy installs are off anyway).
        # - cloud_provider = "local": a definitive answer, so Hermes never auto-detects a cloud browser
        #   (Browser Use / Nous gateway) and pages never go through a third party.
        # - use_real_profile = false: never snapshot a logged-in Chromium profile. Spelled out so the
        #   desktop app's Settings → Browser can't turn it on (managed keys win). It couldn't work
        #   anyway: the service runs as `hermes`, and /home/suzu is 0700.
        # - user_data_dir = "": a fresh throwaway profile per session (under /var/lib/hermes).
        # - headed = false: headless, nothing appears on Suzu's desktop.
        # Chromium's own sandbox runs: the unit allows user namespaces (RestrictNamespaces=no) and
        # JIT (MemoryDenyWriteExecute=no), so no --no-sandbox. It runs as `hermes` like the terminal,
        # so it reaches the same networks the terminal already can (LAN, localhost services).
        # reika-guard rates browser_exec `high` + outside content, and checks URLs in its script.
        browser = {
          executable_path = "${pkgs.ungoogled-chromium}/bin/chromium";
          cloud_provider = "local";
          cdp_url = "";
          use_real_profile = false;
          user_data_dir = "";
          headed = false;
        };

        # The desktop pet. The app draws one 192x208 cell into a canvas of
        # round(192 x scale) x devicePixelRatio pixels WITH smoothing on (pet-sprite.tsx), so the
        # pixel art is exact only when scale x devicePixelRatio = 1. DP-1 runs at output scale 1
        # (Suzu, 2026-12-09; at 1.25 no scale was exact), so scale = 1.0. Keep the pet's own zoom
        # gesture at 1. Roam is an app-side toggle (localStorage), not config.
        display.pet = {
          enabled = true;
          slug = "reika-kitsune";
          scale = 1.0;
        };

        # API_SERVER_KEY in .env would switch this on by itself; `enabled` is explicit so a missing
        # or weak key logs "Refusing to start" instead of the API server silently not existing.
        # Host and port are the source defaults, spelled out so the bind is visible here.
        platforms.api_server = {
          enabled = true;
          host = "127.0.0.1";
          port = 8642;
          # Per-request model aliases for API clients (listed by /v1/models). The default stays
          # `fast` from model.default; a request or a chat picks `deep` explicitly.
          model_routes = {
            fast = {
              model = "fast";
              provider = "llama-swap";
            };
            deep = {
              model = "deep";
              provider = "llama-swap";
            };
          };
        };
      };
    };

    # HERMES_HOME itself must not be group-writable. The upstream activation script sets it 2770, but
    # the gateway control socket refuses any home that another user can write through its group
    # (hermes_cli/gateway_runtime_discovery.py `home_mode_unsafe`, re-checked per connection in
    # gateway/control_socket.py `_posix_peer_subject`), and Suzu is in `hermes`. The backend then
    # can't reach the gateway: "session relay: refused … no running gateway (unsafe_control_permissions)",
    # and the desktop app fails with "connection closed before protocol readiness".
    # Only the top-level directory is checked; subdirectories stay 2770 for the host CLI.
    # pets/ is not in upstream's state subdirs. `install -D` (hermesHomeFiles) creates it root-owned,
    # but Hermes writes thumbnails to pets/.thumbs/, and with HERMES_HOME at 2750 Suzu's CLI can't
    # create it either ("hermes pets doctor": PermissionError on pets/). Own them as the service.
    system.activationScripts.hermes-home-mode = lib.stringAfter [ "hermes-agent-setup" ] (
      let
        home = "${config.services.hermes-agent.stateDir}/.hermes";
        inherit (config.services.hermes-agent) user group;
      in
      ''
        chmod 2750 ${home}
        install -d -o ${user} -g ${group} -m 2770 ${home}/pets ${home}/pets/.thumbs
        install -d -o ${user} -g ${group} -m 2750 ${home}/pets/reika-kitsune
      ''
    );

    # The same modes at BOOT. Upstream also ships a tmpfiles rule `d …/.hermes 2770`, and
    # systemd-tmpfiles-setup runs after the boot-time activation, so after a reboot HERMES_HOME was
    # 2770 again and the desktop app failed exactly as above. tmpfiles keeps the FIRST line for a path
    # and ignores later duplicates ("Duplicate line for path … ignoring"), so these go in front.
    systemd.tmpfiles.rules =
      let
        home = "${config.services.hermes-agent.stateDir}/.hermes";
        inherit (config.services.hermes-agent) user group;
      in
      lib.mkBefore [
        "d ${home} 2750 ${user} ${group} - -"
        "d ${home}/pets 2770 ${user} ${group} - -"
        "d ${home}/pets/.thumbs 2770 ${user} ${group} - -"
        "d ${home}/pets/reika-kitsune 2750 ${user} ${group} - -"
      ];

    # The upstream module adds host users to the `hermes` group only in container mode. In native
    # mode Suzu needs it to read config.yaml/.env and the state DBs from the host CLI.
    users.users.${username}.extraGroups = [ config.services.hermes-agent.group ];

    # Restart both Hermes processes when a plugin changes. Plugins (reika-guard, reika-extract) are
    # linked into HERMES_HOME by activation (upstream nix/moduleCommon.nix:919) and imported once per
    # process; neither upstream unit carries a trigger for them, so a switch swapped the files while the
    # running gateway and backend kept the old code (docs/companion/LOG.md 2026-12-14: a fixed
    # reika-guard stayed unloaded until a manual restart). The store paths change exactly when a
    # plugin's content does. Restarting hermes-backend drops the desktop app's socket briefly.
    systemd.services.hermes-agent.restartTriggers = config.services.hermes-agent.extraPlugins;
    systemd.services.hermes-backend.restartTriggers = config.services.hermes-agent.extraPlugins;
  };
}
