"""
fetch_prices.py: download REAL daily prices with yfinance and load raw.prices.

Reads:   config.yaml (tickers, start_date)
Writes:  data/prices.csv (cache)  and  raw.prices

Steps:
    1. If data/prices.csv exists, read it. Otherwise download from yfinance
       for all tickers from start_date to today, then save the CSV.
         - use auto_adjust=False (we want the real price traded that day)
    2. Reshape to one row per (ticker, price_date) with columns:
         ticker, price_date, open, high, low, close, volume
       (yfinance returns a wide multi-level-column table; look up
        DataFrame.stack() or download one ticker at a time)
    3. Check yf.Ticker(t).splits for splits inside the date range.
       Drop any ticker that split, and print a warning.
    4. Load into raw.prices with an UPSERT:
         INSERT ... ON CONFLICT (ticker, price_date) DO UPDATE ...
       so running the script twice never creates duplicates.

Concepts to learn: idempotent loads, upserts, long vs wide data.

Check yourself:
    SELECT ticker, count(*), min(price_date), max(price_date)
    FROM raw.prices GROUP BY ticker;
"""
