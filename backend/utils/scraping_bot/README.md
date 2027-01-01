# Scraping Bot

This bot is designed to fetch and process price data from various supermarket chains. It downloads XML files containing price information, cleans the data by removing unwanted elements, and filters out non-food items. The processed data is then merged into a single JSON file for easy access and analysis.

### Package size

Each item in the JSON file also says how much one package holds, when that is known:

```json
{"ItemName": "שוופס סודה לימון 4*1.5 ל", "PackageSize": "6000", "PackageUnit": "ml", ...}
```

`PackageUnit` is always `g`, `ml` or `pcs`: kilograms are converted to grams and liters to milliliters, so sizes can be compared. The size comes from the chain's own fields (`Quantity` with `UnitQty` or `UnitOfMeasure`). If they don't give one, it is read from the product's name or description, in Hebrew or English. The name also comes first when the chain lists a package as 1 piece: "נקניקיות 500ג" is 500 g, but "כוס 500 מ"ל" stays 1 piece, because that is what the cup can hold. If the size isn't clear anywhere, both fields are left out. The chain's original fields are always kept. The rules are in `package_size.py`.

## Installation

To install this project, you will need to have Python 3 installed. You can then install the required dependencies by running the following command:

```bash
pip install -r requirements.txt
```

## Usage

Run the bot from the repo root (it writes `dumps/merged_items.json` there):

```bash
python3 -m backend.utils.scraping_bot.getPriceData
```

Then load the prices into the database, from `backend/` with its virtual environment active:

```bash
python -m app.prices ../dumps/merged_items.json
```

Or do both in one step, with the bot's requirements installed in the backend's virtual environment:

```bash
python -m app.prices --download
```
