"""
fetch_prices.py: download daily prices with yfinance and load raw.prices.

Reads:   config.yaml (tickers, start_date)
Writes:  data/prices.csv (cache) and raw.prices

Run:     python -m ingestion.fetch_prices            (uses the cache if it exists)
         python -m ingestion.fetch_prices --refresh  (forces a fresh download)
"""

import argparse
import time
from datetime import date, timedelta

import pandas as pd
import yfinance as yf
from sqlalchemy import text

from ingestion.db import PROJECT_ROOT, get_engine, load_config

CACHE_PATH = PROJECT_ROOT / "data" / "prices.csv"

def download_prices(tickers: list[str], start: str) -> pd.DataFrame:
    """Download daily prices for each ticker. Skips tickers with stock splits."""
    end = date.today() + timedelta(days=1)   # yfinance's `end` is EXCLUSIVE, so +1 day includes today
    frames = []                              # one small DataFrame per ticker, combined at the end

    for ticker in tickers:
        hist = yf.Ticker(ticker).history(start=start, end=end.isoformat(), auto_adjust=False)

        if hist.empty:
            print(f"  WARNING: no data returned for {ticker}, skipping")
            continue

        # Any non-zero value in "Stock Splits" means the stock split that day
        split_days = hist.index[hist["Stock Splits"] > 0]
        if len(split_days) > 0:
            print(f"  WARNING: {ticker} split on {[d.date() for d in split_days]}, skipping")
            continue

        hist = hist.reset_index()            # move the date out of the index into a normal "Date" column
        frames.append(pd.DataFrame({
            "ticker":     ticker,
            "price_date": hist["Date"].dt.date,   # timestamp -> plain date
            "open":       hist["Open"],
            "high":       hist["High"],
            "low":        hist["Low"],
            "close":      hist["Close"],
            "volume":     hist["Volume"],
        }))
        print(f"  {ticker}: {len(hist)} days")
        time.sleep(1)                        # be polite to Yahoo: 1 second between tickers

    return pd.concat(frames, ignore_index=True)

def get_prices(tickers: list[str], start: str, refresh: bool = False) -> pd.DataFrame:
    """Return prices from the local CSV if it exists, otherwise download and save them."""
    if CACHE_PATH.exists() and not refresh:
        print(f"Using cached prices from {CACHE_PATH.name}")
        return pd.read_csv(CACHE_PATH)

    print("Downloading prices from Yahoo Finance...")
    df = download_prices(tickers, start)
    CACHE_PATH.parent.mkdir(exist_ok=True)   # make sure data/ exists
    df.to_csv(CACHE_PATH, index=False)
    print(f"Saved {len(df)} rows to {CACHE_PATH.name}")
    return df

UPSERT_SQL = text("""
    INSERT INTO raw.prices (ticker, price_date, open, high, low, close, volume)
    SELECT ticker, price_date::date, open, high, low, close, volume::bigint
    FROM raw._prices_staging
    ON CONFLICT (ticker, price_date) DO UPDATE SET
        open       = EXCLUDED.open,
        high       = EXCLUDED.high,
        low        = EXCLUDED.low,
        close      = EXCLUDED.close,
        volume     = EXCLUDED.volume,
        _loaded_at = now()
""")

def upsert_prices(df: pd.DataFrame) -> None:
    """Load prices into raw.prices. Safe to run any number of times."""
    engine = get_engine()
    with engine.begin() as conn:
        # 1. Dump the DataFrame into a temporary staging table
        df.to_sql("_prices_staging", conn, schema="raw", if_exists="replace", index=False)
        # 2. Move rows from staging into the real table, updating any that already exist
        conn.execute(UPSERT_SQL)
        # 3. Clean up
        conn.execute(text("DROP TABLE raw._prices_staging"))

def main(refresh: bool = False) -> None:
    config = load_config()
    df = get_prices(config["tickers"], config["simulation"]["start_date"], refresh)
    upsert_prices(df)

    # Quick summary straight from the database, to confirm what actually landed
    with get_engine().connect() as conn:
        summary = conn.execute(text("""
            SELECT count(DISTINCT ticker), count(*), min(price_date), max(price_date)
            FROM raw.prices
        """)).one()
    print(f"raw.prices now has {summary[0]} tickers, {summary[1]} rows, "
          f"from {summary[2]} to {summary[3]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch daily prices into raw.prices")
    parser.add_argument("--refresh", action="store_true", help="ignore the cache and re-download")
    args = parser.parse_args()
    main(refresh=args.refresh)