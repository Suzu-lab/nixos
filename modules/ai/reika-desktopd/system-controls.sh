# System-wide controls behind `reika-ctl`: nothing here is about Reika. They live in this CLI only
# because an OpenDeck knob sends ONE command with a signed tick count (%d), not separate left/right
# commands. default.nix dispatches to this script before Python starts: a knob fires once per tick,
# and Python's start-up (~77 ms vs ~2 ms) would make it lag.
#
#   reika-ctl volume %d         output volume, 3 % per tick (noctalia)
#   reika-ctl mic-gain %d       default mic input gain, 3 % per tick (wpctl)
#   reika-ctl brightness %d     monitor brightness, 5 % per tick (noctalia/ddcutil; needs hardware.i2c)
#   reika-ctl displays-toggle   power all monitors off/on (DPMS)
#
# %d: + is clockwise/up, - is counterclockwise/down, 0 does nothing. `noctalia` comes from the inherited PATH
# (Home Manager profile), so the client always matches the running shell. Packaged by writeShellApplication
# (shebang, strict mode, shellcheck).

ticks() { # $1 = the knob's %d → sets $n (absolute ticks) and $dir (up|down); exits on 0
  if [[ ! "${1:-}" =~ ^-?[0-9]+$ ]]; then
    echo "reika-ctl: expected a signed tick count, got '${1:-}'" >&2
    exit 2
  fi
  n="${1#-}"
  if [ "$n" -eq 0 ]; then exit 0; fi
  if [[ "$1" == -* ]]; then dir=down; else dir=up; fi
}

case "${1:-}" in
  volume)
    ticks "${2:-}"
    noctalia msg "volume-$dir" "$((n * 3))" ;;
  mic-gain)
    ticks "${2:-}"
    if [ "$dir" = up ]; then sign=+; else sign=-; fi
    wpctl set-volume @DEFAULT_AUDIO_SOURCE@ "$((n * 3))%$sign" ;;
  brightness)
    ticks "${2:-}"
    noctalia msg "brightness-$dir" "$((n * 5))" ;;
  displays-toggle)
    # The flag file is the state; the cockpit's displays readout (modules/nixos/cockpit/cockpit.py)
    # reads the same path.
    flag="${XDG_RUNTIME_DIR:-/tmp}/reika-ctl-displays-off"
    if [ -e "$flag" ]; then
      niri msg action power-on-monitors
      rm -f "$flag"
    else
      niri msg action power-off-monitors
      : > "$flag"
    fi ;;
  *)
    echo "usage: reika-ctl volume <ticks> | mic-gain <ticks> | brightness <ticks> | displays-toggle" >&2
    exit 2 ;;
esac
