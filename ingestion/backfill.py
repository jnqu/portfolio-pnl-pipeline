"""
backfill.py: fill in history from start_date to backfill_end_date.

Steps:
    1. Make sure prices are loaded (fetch_prices)
    2. Get the list of trading days = distinct price_date in raw.prices
       between start_date and backfill_end_date
    3. For each day, IN ORDER:
         generate_trades_for_day(day)
         generate_custodian_for_day(day)
       Order matters: each day's holdings depend on all earlier days.
    4. Print progress every ~20 days

Run with:  python -m ingestion.backfill
(-m runs it as a module, so `from ingestion.db import ...` works)

Later, Airflow replaces this loop by calling the same two functions,
one day per run.
"""
