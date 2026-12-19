#!/bin/bash

# Wait for the database container to accept connections, then open a psql shell.
# Kept out of run_all.sh because Windows Terminal (wt.exe) treats ';' as a tab
# separator, so the loop's semicolons would open stray tabs if inlined there.

until docker exec pantrypal-db pg_isready -U pantrypal -d pantrypal >/dev/null 2>&1; do
  echo "waiting for the database to be ready..."
  sleep 1
done

docker exec -it pantrypal-db psql -U pantrypal -d pantrypal
