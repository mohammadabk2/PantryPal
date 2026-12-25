#!/bin/bash

#? to be tested by Raneen

# macOS version of run_all.sh. Opens a Terminal.app window per dev process
# (Docker, backend, frontend, psql), the same set the Windows script opens as tabs.
#
# Run it from anywhere:
#   bash scripts/run_all_mac.sh
#
# It finds the repo root itself, so each window starts in the right place.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"

# Open a new Terminal window running a shell command. Paths are single-quoted,
# so the AppleScript string (double-quoted) never sees an inner double quote.
run_in_terminal() {
  osascript -e "tell application \"Terminal\" to do script \"$1\"" >/dev/null
}

# start the docker containers for the database
run_in_terminal "cd '$REPO_ROOT' && docker compose up"

# start the uvicorn server for the FastAPI application
run_in_terminal "cd '$REPO_ROOT/backend' && source .venv/bin/activate && uvicorn app.main:app --reload"

# start the npm development server for the frontend application
# Terminal opens a login shell, so nvm from your shell profile is already loaded;
# source it explicitly too, in case it isn't.
run_in_terminal "cd '$REPO_ROOT/client' && { [ -s ~/.nvm/nvm.sh ] && . ~/.nvm/nvm.sh; }; npm run dev"

# start the psql command line interface for the database
# db_shell.sh waits until the database is ready first, so this doesn't fail on a cold start.
run_in_terminal "cd '$REPO_ROOT' && bash scripts/db_shell.sh"

# bring Terminal to the front
osascript -e 'tell application "Terminal" to activate' >/dev/null
