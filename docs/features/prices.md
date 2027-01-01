# Supermarket prices

Recipe costs use real shelf prices from Rami Levy and Shufersal, which the chains publish every
day. There are no made-up prices: when one can't be found, the app says N/A.

## Loading them

From `backend/`, with the virtual environment active:

```bash
pip install -r utils/scraping_bot/requirements.txt   # once
python -m app.prices --download
```

Run it again whenever you want newer prices. It isn't scheduled. The steps:

1. **Download:** the scraping bot gets one store's full price file from each chain and drops non-food.
2. **Load:** products, their package sizes and their prices go into `products` and `prices`
   (`loader.py`). The bot works out the size; if it can't, `quantity` and `unit` stay NULL.
3. **Link:** each product is matched to an ingredient by its Hebrew name, with the rules in
   `ingredient_rules.json` (`linker.py`).
4. **Price:** each ingredient gets one price (`ingredient_prices.py`).

## Package size

A price only means something with the size of the package, so the scraping bot works out how much each
one holds (`package_size.py`). It looks, in this order, at:

1. the chain's own size fields,
2. the product's name,
3. its description.

| In the file | Saved as |
|---|---|
| 1.5 liters | 1500 `ml` |
| `6*330 מ"ל` (a multipack) | 1980 `ml` |
| listed as 1 piece, but named `נקניקיות 500ג` | 500 `g` |
| listed as 1 piece and named `כוס 500 מ"ל` | 1 `pcs`: it's what the cup can hold |
| no size, 0, a negative number, or unclear | NULL |

`quantity` and `unit` are always both set or both NULL. A product without a size is still saved with its
price, but isn't used to price ingredients. The linker then adjusts linked products sold by the piece
(see [database.md](../database.md#design-choices)).

## An ingredient's price

The price for 1 kg, 1 l or 1 piece is the **median** over all its linked products in both chains. The
median is used because some products are always unusual: organic, tiny packs, or a wrong size in
the chain's file. It's a typical price, not the cheapest one.

- Pieces and spoons use the ingredient's weights: onions at 6 ILS per kg are 0.90 for a 150 g onion.
- Stock is sold as powder, so its price is for the stock it makes: 1 g makes 50 ml (`ml_per_gram`).

## When there is no price

An ingredient has no price if no product matches it, or if no matching product has a size we can use.
`python -m app.prices` lists these ingredients.

A recipe's cost covers what the user's pantry is missing. If any required ingredient in it has no price, the
cost is N/A, because a total without it would look too low. The ranking uses a guess
instead (see [scoring.md](scoring.md#cost)). Optional ingredients and staples don't count.

If an ingredient is sold but shows no price, add or fix its rule in `ingredient_rules.json` and run
`python -m app.prices`. No new download is needed.

## Limits

- Prices come from one store per chain. Other branches may differ.
- Promotions aren't included.
- A product missing from a newer file keeps its last price.
- Only the amount used is counted, not the whole package.
- A wrong size in a chain's file is saved as it is. The median keeps it from skewing an ingredient's price.
- A size that is already saved isn't replaced by a later load, so that corrections by hand are kept.
