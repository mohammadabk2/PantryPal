-- Runs once, when the database volume is first created (docker compose up on a new or wiped volume).
-- Creates the separate database used by the backend API tests; the tests empty its tables.
-- For an existing volume, create it by hand: docker exec pantrypal-db createdb -U pantrypal pantrypal_test
CREATE DATABASE pantrypal_test;
