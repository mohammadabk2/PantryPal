"""Load the scraping bot's prices and link the products to ingredients:

    python -m app.prices ../dumps/merged_items.json
    python -m app.prices                              # only link again, after changing the rules
"""

import argparse
import json
import sys
from pathlib import Path

from app.database import SessionLocal
from app.models import Chain
from app.prices.linker import link_products
from app.prices.loader import LoadResult, load_prices


def read_items(path: Path) -> list[dict[str, str]]:
    try:
        raw_items = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"Can't read {path}: {e}")
    if not isinstance(raw_items, list) or not all(isinstance(i, dict) for i in raw_items):
        sys.exit(f"{path} isn't a list of items.")
    return raw_items


def report(result: LoadResult) -> None:
    for chain in Chain:
        print(f"{chain.value}: {result.loaded[chain]} prices")
    print(f"Skipped {result.skipped} items without a usable code, name, price or chain.")
    missing = [chain.value for chain in Chain if not result.loaded[chain]]
    if missing:  # the bot skips a chain whose download failed
        sys.exit(f"No prices for {', '.join(missing)}; its old prices were kept. Did the download fail?")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.prices", description="Load supermarket prices.")
    parser.add_argument(
        "file", type=Path, nargs="?", help="the bot's merged_items.json; without it, only link products to ingredients"
    )
    path = parser.parse_args().file
    raw_items = read_items(path) if path else None

    with SessionLocal() as db:
        loaded = load_prices(db, raw_items) if raw_items is not None else None
        links = link_products(db)
        db.commit()

    print(f"Linked {links.linked} of {links.total} products to an ingredient.")
    if links.unknown:
        print(f"Not in the database: {', '.join(links.unknown)}. Run python -m app.seed, then this again.")
    if loaded is not None:
        report(loaded)


if __name__ == "__main__":
    main()
