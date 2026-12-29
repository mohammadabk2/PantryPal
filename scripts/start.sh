#!/bin/bash

# Start everything for development, each in its own terminal: the database, the backend, the
# frontend and a database shell. Picks the right script in start/ for this computer.
#   bash scripts/start.sh

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ "$(uname -s)" = "Darwin" ]; then
  exec bash "$here/start/mac.sh"
elif grep -qi microsoft /proc/version 2>/dev/null && command -v wt.exe >/dev/null; then
  exec bash "$here/start/wsl.sh"
elif command -v gnome-terminal >/dev/null; then
  exec bash "$here/start/ubuntu.sh"
fi

echo "No supported terminal found (macOS Terminal, Windows Terminal or GNOME Terminal)." >&2
echo "Start each part by hand instead: see backend/README.md." >&2
exit 1
