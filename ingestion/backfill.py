"""
backfill.py: fill in history from start_date to backfill_end_date.

For each trading day, IN ORDER (oldest first):
    1. generate_trades_for_day(day)
    2. generate_custodian_for_day(day)

Run:     python -m ingestion.backfill
         python -m ingestion.backfill --start 2025-03-03 --end 2025-03-31

Note: a custom --start only makes sense if every earlier day already exists,
because each day's holdings depend on all the days before it.
"""

import argparse
import time
from datetime import date

from sqlalchemy import text

from ingestion.db import get_engine, load_config
from ingestion.fetch_prices import main as fetch_prices
from ingestion.generate_custodian import generate_custodian_for_day
from ingestion.generate_trades import generate_trades_for_day

TRADING_DAYS_SQL = text("""
    SELECT DISTINCT price_date
    FROM raw.prices
    WHERE price_date BETWEEN :start AND :end
    ORDER BY price_date
""")


def trading_days(start: date, end: date) -> list[date]:
    """Every date with prices between start and end, oldest first."""
    with get_engine().connect() as conn:
        return [row[0] for row in conn.execute(TRADING_DAYS_SQL, {"start": start, "end": end})]

def backfill(start: date, end: date) -> None:
    days = trading_days(start, end)
    if not days:
        print(f"No trading days between {start} and {end}. Are prices loaded?")
        return

    print(f"Backfilling {len(days)} trading days: {days[0]} -> {days[-1]}\n")
    t0 = time.perf_counter()

    for i, day in enumerate(days, start=1):
        generate_trades_for_day(day)        # 1. trades first...
        generate_custodian_for_day(day)     # 2. ...then the snapshot that depends on them

        # Progress + time remaining, every 20 days and at the very end
        if i % 20 == 0 or i == len(days):
            elapsed = time.perf_counter() - t0
            remaining = elapsed / i * (len(days) - i)
            print(f"\n--- {i}/{len(days)} days ({i / len(days):.0%}) | "
                  f"{elapsed:.0f}s elapsed, ~{remaining:.0f}s left ---\n")

SUMMARY_SQL = text("""
    SELECT
        (SELECT count(*)                 FROM raw.trades)              AS trade_rows,
        (SELECT count(DISTINCT trade_id) FROM raw.trades)              AS unique_trades,
        (SELECT count(*)                 FROM sim.anomaly_labels)      AS anomalous_trades,
        (SELECT count(*)                 FROM raw.custodian_positions) AS custodian_rows,
        (SELECT count(*)                 FROM sim.injected_breaks)     AS breaks
""")

def print_summary() -> None:
    with get_engine().connect() as conn:
        s = conn.execute(SUMMARY_SQL).one()
    print("Database totals:")
    print(f"  raw.trades               {s.trade_rows:>9,} rows "
          f"({s.unique_trades:,} unique, {s.trade_rows - s.unique_trades:,} duplicates)")
    print(f"  sim.anomaly_labels       {s.anomalous_trades:>9,} "
          f"({s.anomalous_trades / s.unique_trades:.1%} of trades)")
    print(f"  raw.custodian_positions  {s.custodian_rows:>9,} rows")
    print(f"  sim.injected_breaks      {s.breaks:>9,}")

def main() -> None:
    sim = load_config()["simulation"]
    parser = argparse.ArgumentParser(description="Backfill trades and custodian snapshots")
    parser.add_argument("--start", type=date.fromisoformat,
                        default=date.fromisoformat(sim["start_date"]))
    parser.add_argument("--end", type=date.fromisoformat,
                        default=date.fromisoformat(sim["backfill_end_date"]))
    args = parser.parse_args()

    fetch_prices()                      # make sure prices exist (uses the cache, so it's quick)
    backfill(args.start, args.end)
    print_summary()


if __name__ == "__main__":
    main()