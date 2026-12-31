#!/bin/bash

# Open a psql shell in the database, once it's ready.
#   bash scripts/db/shell.sh

bash "$(dirname "${BASH_SOURCE[0]}")/wait.sh"
docker exec -it pantrypal-db psql -U pantrypal -d pantrypal
