#!/bin/bash

# This script is used to run all the necessary commands to start the development environment for the project.

# start the docker containers for the database
wt.exe -w 0 new-tab -d . wsl.exe -e bash -lc "docker compose up"

# start the uvicorn server for the FastAPI application
wt.exe -w 0 new-tab -d . wsl.exe -e bash -lc 'cd backend && source .venv/bin/activate && uvicorn app.main:app --reload'

# start the npm development server for the frontend application
wt.exe -w 0 new-tab -d . wsl.exe -e bash -lc 'source ~/.nvm/nvm.sh && cd client && npm run dev'

# start the psql command line interface for the database
wt.exe -w 0 new-tab -d . wsl.exe -e bash -lc "docker exec -it pantrypal-db psql -U pantrypal -d pantrypal" 