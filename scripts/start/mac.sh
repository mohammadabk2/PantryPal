#!/bin/bash

#? to be tested by Raneen

# macOS: opens a Terminal window for each part. Usually run through scripts/start.sh.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

# Open a new Terminal window running a shell command. Paths are single-quoted,
# so the AppleScript string (double-quoted) never sees an inner double quote.
new_window() {
  osascript -e "tell application \"Terminal\" to do script \"$1\"" >/dev/null
}

# database
new_window "cd '$REPO_ROOT' && docker compose up"

# backend
new_window "cd '$REPO_ROOT/backend' && source .venv/bin/activate && uvicorn app.main:app --reload"

# frontend
# Terminal opens a login shell, so nvm from your shell profile is already loaded;
# source it explicitly too, in case it isn't.
new_window "cd '$REPO_ROOT/client' && { [ -s ~/.nvm/nvm.sh ] && . ~/.nvm/nvm.sh; }; npm run dev"

# database shell (waits until the database is ready)
new_window "cd '$REPO_ROOT' && bash scripts/db/shell.sh"

# bring Terminal to the front
osascript -e 'tell application "Terminal" to activate' >/dev/null
