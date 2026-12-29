#!/bin/bash

# Wait until the database container accepts connections. Used by the other scripts.

until docker exec pantrypal-db pg_isready -U pantrypal -d pantrypal >/dev/null 2>&1; do
  echo "waiting for the database to be ready..."
  sleep 1
done
