"""Load the recipe and ingredient seed files into the database.

Run from backend/ (with the database migrated):  python -m app.seed

Safe to run again: rows are matched by slug and updated. Recipes and ingredients
removed from the files are left in the database (users may have rated them).
"""
