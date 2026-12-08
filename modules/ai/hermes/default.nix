# Reika on Hermes — the agent itself, as a native NixOS service.
#
# Upstream module: inputs.hermes-agent.nixosModules.default (nix/nixosModules.nix at the pinned rev).
# It creates the `hermes` system user, keeps state in /var/lib/hermes (HERMES_HOME =
# /var/lib/hermes/.hermes), deep-merges `settings` into config.yaml on every activation, and
# appends `environmentFiles` to $HERMES_HOME/.env (0640 hermes:hermes) at activation.
#
# Spec: docs/companion/SPEC.md, Phase 2. Built in three separately activated steps:
#   (a) service up, minimal config   ← this file, today
#   (b) model routes + toolsets
#   (c) memory
# See README.md in this folder for what each piece does and how to verify it.
{
  config,
  lib,
  inputs,
  username,
  ...
}:
let
  cfg = config.suzu.ai.hermes;
  inherit (lib) mkEnableOption mkIf;
in
{
  imports = [ inputs.hermes-agent.nixosModules.default ];

  options.suzu.ai.hermes.enable = mkEnableOption "Reika as a native Hermes Agent service";

  config = mkIf cfg.enable {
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

    services.hermes-agent = {
      enable = true;

      environmentFiles = [ config.sops.templates."hermes.env".path ];

      # Puts `hermes` on PATH and exports HERMES_HOME system-wide, so `hermes doctor` /
      # `hermes pets` run by Suzu read the service's state instead of making a second ~/.hermes.
      # It also makes config.yaml group-writable (0660).
      addToSystemPackages = true;

      # Persona. Hermes reads SOUL.md from HERMES_HOME, not from the working directory.
      hermesHomeFiles."SOUL.md" = ./SOUL.md;

      settings = {
        model = {
          provider = "custom";
          # llama-swap from the companion compose stack, published on host loopback only.
          # No key: Hermes sends a `no-key-required` placeholder to a keyless loopback endpoint.
          base_url = "http://127.0.0.1:8080/v1";
          default = "fast";
          # Every llama-swap model runs `-c 65536 --parallel 1`. Pinned rather than probed,
          # because llama-swap sits between Hermes and llama-server. Hermes' floor is 64,000.
          context_length = 65536;
        };

        # Hermes' default is "smart": an auxiliary LLM decides whether a flagged command is
        # safe. With a 4B model as the auxiliary, that is not a call it should make.
        approvals.mode = "manual";

        # API_SERVER_KEY in .env would switch this on by itself; `enabled` is explicit so a missing
        # or weak key logs "Refusing to start" instead of the API server silently not existing.
        # Host and port are the source defaults, spelled out so the bind is visible here.
        platforms.api_server = {
          enabled = true;
          host = "127.0.0.1";
          port = 8642;
        };
      };
    };

    # The upstream module adds host users to the `hermes` group only in container mode. In native
    # mode Suzu needs it to read config.yaml/.env and the state DBs from the host CLI.
    users.users.${username}.extraGroups = [ config.services.hermes-agent.group ];
  };
}
