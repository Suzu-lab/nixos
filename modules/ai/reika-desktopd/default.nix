# reika-desktopd — the only component that touches Suzu's desktop session (docs/companion/SPEC.md §3,
# Phase 3). A systemd USER unit running as Suzu, serving HTTP on a Unix socket under /run/reika/.
# The caller's role comes from the kernel (SO_PEERCRED): Suzu's uid → summon side, the `hermes`
# uid → Hermes side, anyone else → 403. No shared token (Suzu, 2026-12-08), because the agent's
# terminal runs as `hermes` too and could read any token the plugin can.
# See README.md in this folder.
{
  config,
  lib,
  pkgs,
  username,
  ...
}:
let
  cfg = config.suzu.ai.reika-desktopd;
  hermesUser = config.services.hermes-agent.user;
  hermesGroup = config.services.hermes-agent.group;
  python = pkgs.python3;
  daemon = pkgs.writeScript "reika-desktopd" ''
    #!${python.interpreter}
    ${builtins.readFile ./reika_desktopd.py}
  '';

  # Suzu's client for the summon side. Phase 6 binds it to keys and OpenDeck.
  reika-ctl = pkgs.writeShellApplication {
    name = "reika-ctl";
    runtimeInputs = [ pkgs.curl ];
    text = ''
      sock=''${REIKA_DESKTOPD_SOCKET:-${cfg.socket}}
      post() { curl --silent --show-error --fail-with-body --max-time 90 --unix-socket "$sock" \
                 -H 'Content-Type: application/json' -d "$2" "http://reika$1"; echo; }
      case "''${1:-}" in
        summon)  if [ "''${2:-}" = "--action" ] && [ -n "''${3:-}" ]; then
                   case "$3" in *[!a-z0-9-]*) echo "reika-ctl: action must be [a-z0-9-]" >&2; exit 2 ;; esac
                   post /summon "{\"action\": \"$3\"}"
                 else post /summon '{}'; fi ;;
        capture) if [ "''${2:-}" = "--region" ]; then post /screen/user_capture '{"region": true}'
                 else post /screen/user_capture '{}'; fi ;;
        status)  post /status '{}' ;;
        *) echo "usage: reika-ctl summon [--action <skill>] | capture [--region] | status" >&2; exit 2 ;;
      esac
    '';
  };
in
{
  options.suzu.ai.reika-desktopd = {
    enable = lib.mkEnableOption "reika-desktopd, Reika's desktop-session daemon";
    socket = lib.mkOption {
      type = lib.types.str;
      default = "/run/reika/desktopd.sock";
      readOnly = true;
      description = "Unix socket of the daemon. The reika-guard plugin uses the same default.";
    };
  };

  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = config.services.hermes-agent.enable;
        message = "reika-desktopd serves the Hermes side; enable suzu.ai.hermes first.";
      }
    ];

    # Suzu owns the directory (the daemon creates its socket and captures/ here); the hermes group
    # may traverse it to connect. Nobody else can even see the socket name.
    systemd.tmpfiles.rules = [ "d /run/reika 0750 ${username} ${hermesGroup} - -" ];

    environment.systemPackages = [ reika-ctl ];

    systemd.user.services.reika-desktopd = {
      description = "Reika desktop daemon (summon context, captures, browser bridge)";
      partOf = [ "graphical-session.target" ];
      after = [ "graphical-session.target" ];
      wantedBy = [ "graphical-session.target" ];
      # The hermes service user has a lingering user manager too; this is Suzu's alone.
      unitConfig.ConditionUser = username;
      path = [
        config.programs.niri.package
        pkgs.wl-clipboard
        pkgs.grim
        pkgs.slurp
        pkgs.zenity
      ];
      environment = {
        REIKA_DESKTOPD_SOCKET = cfg.socket;
        REIKA_CAPTURE_DIR = "/run/reika/captures";
        REIKA_HERMES_USER = hermesUser;
        REIKA_HERMES_GROUP = hermesGroup;
        # Summon actions that end in a draft replacement get a one-call grant (spec "Summon grant").
        # Phase 6 names the real skills.
        REIKA_GRANT_ACTIONS = "refine,rewrite";
      };
      serviceConfig = {
        ExecStart = daemon;
        Restart = "on-failure";
        RestartSec = 2;
        # Only options that need no user namespace. In a user unit, PrivateNetwork/ProtectSystem/
        # ProtectHome make systemd add one (PrivateUsers), and inside it the hermes uid seen through
        # SO_PEERCRED becomes `nobody` (role check fails) and chgrp to hermes fails. AF_UNIX only:
        # no TCP/UDP socket can be opened at all (seccomp).
        NoNewPrivileges = true;
        RestrictAddressFamilies = [ "AF_UNIX" ];
        LockPersonality = true;
        # Bounded even if something floods it (review finding 12).
        MemoryMax = "128M";
        TasksMax = 64;
        SystemCallArchitectures = "native";
      };
    };
  };
}
