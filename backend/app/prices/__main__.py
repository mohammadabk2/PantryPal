"""Load the scraping bot's prices: python -m app.prices ../dumps/merged_items.json"""

import argparse
import json
import sys
from pathlib import Path

from app.database import SessionLocal
from app.models import Chain
from app.prices.loader import load_prices


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.prices", description="Load supermarket prices.")
    parser.add_argument("file", type=Path, help="the merged_items.json the scraping bot wrote")
    path = parser.parse_args().file

    try:
        raw_items = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"Can't read {path}: {e}")
    if not isinstance(raw_items, list) or not all(isinstance(i, dict) for i in raw_items):
        sys.exit(f"{path} isn't a list of items.")

    with SessionLocal() as db:
        result = load_prices(db, raw_items)
        db.commit()

    for chain in Chain:
        print(f"{chain.value}: {result.loaded[chain]} prices")
    print(f"Skipped {result.skipped} items without a usable code, name, price or chain.")
    missing = [chain.value for chain in Chain if not result.loaded[chain]]
    if missing:  # the bot skips a chain whose download failed
        sys.exit(f"No prices for {', '.join(missing)}; its old prices were kept. Did the download fail?")


if __name__ == "__main__":
    main()
