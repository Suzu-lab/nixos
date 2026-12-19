# reika-desktopd — the only component that touches Suzu's desktop session (docs/companion/SPEC.md §3,
# Phases 3-4). A systemd USER unit running as Suzu, serving HTTP on a Unix socket under /run/reika/.
# Phase 4 adds the Zen extension ("Reika for Zen", built here as an unsigned .xpi) and its
# native-messaging host, which Zen starts as Suzu and which connects to /run/reika/extension.sock.
# modules/programs/zen.nix installs both when this module is enabled.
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

  extensionId = "reika-desktopd@yosai.local";
  hostName = "reika_desktopd";

  # Unsigned .xpi (Suzu, 2026-12-09); Zen 1.25.1b is built with MOZ_REQUIRE_SIGNING=false.
  # Deterministic: store timestamps, sorted entries, no extra attributes.
  #
  # Zen cancels a policy reinstall whose version is not newer than the installed one (review M1),
  # so changed code with an unchanged version would never reach Suzu's profile. zen-extension.lock.json
  # maps each released version to the hash of its sources; the build fails if the sources no
  # longer match the hash recorded for manifest.json's version. Recorded entries never change.
  extVersion = (builtins.fromJSON (builtins.readFile ./zen-extension/manifest.json)).version;
  extLock = builtins.fromJSON (builtins.readFile ./zen-extension.lock.json);
  listFiles =
    dir: prefix:
    lib.concatLists (
      lib.mapAttrsToList (
        n: t:
        if t == "directory" then
          listFiles (dir + "/${n}") "${prefix}${n}/"
        else
          [
            {
              rel = "${prefix}${n}";
              path = dir + "/${n}";
            }
          ]
      ) (builtins.readDir dir)
    );
  extHash = builtins.hashString "sha256" (
    lib.concatMapStrings (f: "${f.rel} ${builtins.hashFile "sha256" f.path}\n") (
      lib.sort (a: b: a.rel < b.rel) (listFiles ./zen-extension "")
    )
  );
  extNewest = lib.all (v: builtins.compareVersions extVersion v >= 0) (builtins.attrNames extLock);
  extChecked =
    if !extNewest then
      throw "reika-desktopd: zen-extension version ${extVersion} is not the highest in zen-extension.lock.json; Zen would refuse the downgrade."
    else if (extLock.${extVersion} or null) == extHash then
      true
    else
      throw (
        "reika-desktopd: zen-extension sources changed but manifest.json still says ${extVersion}"
        + " (recorded: ${extLock.${extVersion} or "none"}). Zen would keep the old build. Bump"
        + " \"version\" in zen-extension/manifest.json, rebuild, and add the new version with the hash"
        + " this message then shows to zen-extension.lock.json. Current hash: ${extHash}"
      );
  zenExtension =
    assert extChecked;
    pkgs.runCommand "reika-zen-extension-${extVersion}.xpi" { nativeBuildInputs = [ pkgs.zip ]; } ''
      cd ${./zen-extension}
      find . -type f | LC_ALL=C sort | zip -X -D -q "$out" -@
    '';

  # Native-messaging host: a Nix-built script plus its Firefox manifest under
  # lib/mozilla/native-messaging-hosts/, the layout wrapFirefox' `nativeMessagingHosts` expects.
  # Standalone (no Home Manager): without HM it can go into a wrapFirefox override or be placed
  # as ~/.mozilla/native-messaging-hosts/${hostName}.json by any dotfile tool.
  hostScript = pkgs.writeScript "reika-native-host" ''
    #!${python.interpreter}
    ${builtins.readFile ./native_host.py}
  '';
  nativeHost = pkgs.writeTextDir "lib/mozilla/native-messaging-hosts/${hostName}.json" (
    builtins.toJSON {
      name = hostName;
      description = "reika-desktopd bridge for the Reika for Zen extension";
      path = "${hostScript}";
      type = "stdio";
      allowed_extensions = [ extensionId ];
    }
  );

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
    extensionSocket = lib.mkOption {
      type = lib.types.str;
      default = "/run/reika/extension.sock";
      readOnly = true;
      description = "Suzu-only socket for the Zen extension's native host (the host's default too).";
    };
    zenExtension = lib.mkOption {
      type = lib.types.attrs;
      readOnly = true;
      default = {
        id = extensionId;
        xpi = zenExtension;
        inherit nativeHost;
      };
      description = "The Reika for Zen extension (.xpi), its id and its native-messaging host package.";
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
        REIKA_EXTENSION_SOCKET = cfg.extensionSocket;
        # Page and draft are captured at summon only while Zen is the focused window (niri app_id).
        REIKA_BROWSER_APP_IDS = "zen-beta,zen";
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
