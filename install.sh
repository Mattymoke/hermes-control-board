#!/usr/bin/env bash
# Hermes Control Board installer. Works on any Linux with systemd (Ubuntu, Debian, Arch/CachyOS, Fedora...).
#
#   ./install.sh            check this machine and write the service file (changes nothing else)
#   ./install.sh --enable   also start the board now and at every login (systemctl --user)
#   ./install.sh --remove   stop it and remove the service
#
# The board only listens on 127.0.0.1. From another computer use:  ssh -L 8787:127.0.0.1:8787 you@server
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${BOARD_PORT:-8787}"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
UNIT="$UNIT_DIR/hermes-dashboard.service"

pkg_hint() {   # the install command for this distro
  if command -v pacman >/dev/null; then echo "sudo pacman -S --needed $1"
  elif command -v apt-get >/dev/null; then echo "sudo apt install $2"
  elif command -v dnf >/dev/null; then echo "sudo dnf install $3"
  else echo "install $1 with your package manager"; fi
}

if [ "${1:-}" = "--remove" ]; then
  systemctl --user disable --now hermes-dashboard 2>/dev/null || true
  rm -f "$UNIT"; systemctl --user daemon-reload
  echo "Removed. The board's files in $DIR are untouched."; exit 0
fi

echo "== Checking this machine"
missing=0
PY="$(command -v python3 || true)"
if [ -z "$PY" ]; then echo "  python3: MISSING -> $(pkg_hint python python3 python3)"; missing=1
elif ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 9))'; then echo "  python3: too old (need 3.9+)"; missing=1
else echo "  python3: $("$PY" --version 2>&1)"; fi
HB="${HERMES_BIN:-$(command -v hermes || echo "$HOME/.local/bin/hermes")}"
if [ -x "$HB" ]; then echo "  hermes:  $HB"; else echo "  hermes:  not found (the board still shows data, but its buttons need hermes)"; fi
HH="${BOARD_HERMES_HOME:-$HOME/.hermes}"
if [ -f "$HH/kanban.db" ]; then echo "  data:    $HH"; else echo "  data:    $HH/kanban.db not found (set BOARD_HERMES_HOME if Hermes lives elsewhere)"; fi
if command -v ollama >/dev/null; then echo "  ollama:  $(ollama --version 2>/dev/null | head -1)"; else echo "  ollama:  not installed (Ask local and Local models will show as down)"; fi
if command -v nvidia-smi >/dev/null; then echo "  gpu:     $(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)"; else echo "  gpu:     no NVIDIA GPU found (fine: GPU panels just say so)"; fi
[ $missing = 1 ] && { echo "Fix the missing items above, then run this again."; exit 1; }

echo "== Self-test"
"$PY" "$DIR/build_dashboard.py" --out "$(mktemp --suffix=.html)" >/dev/null && echo "  board builds OK"

echo "== Writing $UNIT"
mkdir -p "$UNIT_DIR"
{
  echo "[Unit]"
  echo "Description=Hermes Control Board (http://127.0.0.1:$PORT)"
  echo "After=network.target"
  echo
  echo "[Service]"
  echo "WorkingDirectory=$DIR"
  [ -n "${BOARD_HERMES_HOME:-}" ] && echo "Environment=BOARD_HERMES_HOME=$BOARD_HERMES_HOME"
  [ -n "${HERMES_BIN:-}" ] && echo "Environment=HERMES_BIN=$HERMES_BIN"
  [ -n "${BOARD_WORK_ROOT:-}" ] && echo "Environment=BOARD_WORK_ROOT=$BOARD_WORK_ROOT"
  [ -n "${BOARD_OLLAMA_URL:-}" ] && echo "Environment=BOARD_OLLAMA_URL=$BOARD_OLLAMA_URL"
  [ -n "${OLLAMA_HOST:-}" ] && echo "Environment=OLLAMA_HOST=$OLLAMA_HOST"
  echo "Environment=PATH=$(dirname "$HB"):/usr/local/bin:/usr/bin:/bin"
  echo "ExecStart=$PY $DIR/build_dashboard.py --serve --host 127.0.0.1 --port $PORT"
  echo "Restart=on-failure"
  echo "RestartSec=5"
  echo
  echo "[Install]"
  echo "WantedBy=default.target"
} > "$UNIT"
systemctl --user daemon-reload

if [ "${1:-}" = "--enable" ]; then
  systemctl --user enable --now hermes-dashboard
  sleep 2
  systemctl --user is-active --quiet hermes-dashboard && echo "== Running: http://127.0.0.1:$PORT/" || { echo "!! did not start: journalctl --user -u hermes-dashboard"; exit 1; }
  if ! loginctl show-user "$USER" -p Linger 2>/dev/null | grep -q yes; then
    echo "Tip (servers): to keep it running when nobody is logged in:  sudo loginctl enable-linger $USER"
  fi
else
  echo "== Ready. Start it now and at every login with:  ./install.sh --enable"
  echo "   Or run it by hand:  $PY $DIR/build_dashboard.py --serve"
fi
