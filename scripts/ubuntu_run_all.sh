#!/bin/bash
# Ubuntu version of run_all.sh: one terminal tab per dev process.
# Run from the repo root: bash scripts/run_all_ubuntu.sh

# VS Code's snap sets these, and they crash gnome-terminal
unset GTK_PATH GTK_EXE_PREFIX GTK_IM_MODULE_FILE GIO_MODULE_DIR LD_LIBRARY_PATH

# "exec bash" keeps the tab open so errors stay readable
gnome-terminal --tab -- bash -lc 'docker compose up; exec bash'
gnome-terminal --tab -- bash -lc 'cd backend && source .venv/bin/activate && uvicorn app.main:app --reload; exec bash'
gnome-terminal --tab -- bash -lc '[ -s ~/.nvm/nvm.sh ] && . ~/.nvm/nvm.sh; cd client && npm run dev; exec bash'
gnome-terminal --tab -- bash -lc 'bash scripts/db_shell.sh; exec bash'
