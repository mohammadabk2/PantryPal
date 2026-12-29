#!/bin/bash

# Ubuntu: opens a GNOME Terminal tab for each part. Usually run through scripts/start.sh.

cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1  # the repo root, where each tab starts

# VS Code's snap sets these, and they crash gnome-terminal
unset GTK_PATH GTK_EXE_PREFIX GTK_IM_MODULE_FILE GIO_MODULE_DIR LD_LIBRARY_PATH

# "exec bash" keeps the tab open so errors stay readable
new_tab() {
  gnome-terminal --tab -- bash -lc "$1; exec bash"
}

# database
new_tab 'docker compose up'

# backend
new_tab 'cd backend && source .venv/bin/activate && uvicorn app.main:app --reload'

# frontend
new_tab '[ -s ~/.nvm/nvm.sh ] && . ~/.nvm/nvm.sh; cd client && npm run dev'

# database shell (waits until the database is ready)
new_tab 'bash scripts/db/shell.sh'
