# Scraping Bot

This bot is designed to fetch and process price data from various supermarket chains. It downloads XML files containing price information, cleans the data by removing unwanted elements, and filters out non-food items. The processed data is then merged into a single JSON file for easy access and analysis.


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
