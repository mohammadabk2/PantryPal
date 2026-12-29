#!/bin/bash

# Windows (WSL): opens a Windows Terminal tab for each part. Usually run through scripts/start.sh.

cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1  # the repo root, where each tab starts

# Windows Terminal treats ';' as a tab separator, so these commands can't contain one.
new_tab() {
  wt.exe -w 0 new-tab -d . wsl.exe -e bash -lc "$1"
}

# database
new_tab 'docker compose up'

# backend
new_tab 'cd backend && source .venv/bin/activate && uvicorn app.main:app --reload'

# frontend
new_tab 'source ~/.nvm/nvm.sh && cd client && npm run dev'

# database shell (waits until the database is ready)
new_tab 'bash scripts/db/shell.sh'
