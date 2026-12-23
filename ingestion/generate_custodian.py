"""
plan:
1. work out the positions from the trades
2. copy the trades
3. corrupt about 2% on purpose to test for reconciliation
4. log every corruption in sim.injected_breaks

generate_custodian.py: create the custodian's snapshot for ONE day.

Run AFTER generate_trades for the same day (it needs that day's trades).

Reads:   raw.trades (every trade up to and including the day), raw.prices
Writes:  raw.custodian_positions, sim.injected_breaks

Run:     python -m ingestion.generate_custodian --date 2025-01-02
"""

import argparse
from datetime import date

import numpy as np
import pandas as pd
from sqlalchemy import text

from ingestion.db import get_engine, load_config

BREAK_COLUMNS = ["as_of_date", "client_id", "ticker", "break_type", "true_qty", "custodian_qty"]

# ---------------------------------------------------------------------------
# Part 1
# ---------------------------------------------------------------------------
TRUE_POSITIONS_SQL = text("""
    WITH deduped AS (
        SELECT DISTINCT ON (trade_id)
               client_id, upper(trim(ticker)) AS ticker, side, quantity
        FROM raw.trades
        WHERE (executed_at AT TIME ZONE 'America/New_York')::date <= :day
        ORDER BY trade_id, _loaded_at
    )
    SELECT client_id, ticker,
           sum(CASE WHEN side = 'buy' THEN quantity ELSE -quantity END)::int AS quantity
    FROM deduped
    GROUP BY client_id, ticker
    HAVING sum(CASE WHEN side = 'buy' THEN quantity ELSE -quantity END) > 0
    ORDER BY client_id, ticker
""")

TICKERS_SQL = text("SELECT ticker FROM raw.prices WHERE price_date = :day ORDER BY ticker")


def load_true_positions(day: date):
    """Return (true positions at end of `day`, tickers that traded that day)."""
    with get_engine().connect() as conn:
        positions = pd.read_sql(TRUE_POSITIONS_SQL, conn, params={"day": day})
        tickers = [row[0] for row in conn.execute(TICKERS_SQL, {"day": day})]
    return positions, tickers

# ---------------------------------------------------------------------------
# Part 2
# ---------------------------------------------------------------------------
def corrupt(positions: pd.DataFrame, tickers: list[str], day: date, cfg, rng):
    """Return (custodian snapshot, log of every break we planted)."""
    ccfg = cfg["custodian"]
    kinds = list(ccfg["break_type_weights"])
    weights = list(ccfg["break_type_weights"].values())

    snapshot = positions.copy()
    snapshot.insert(0, "as_of_date", day)

    # Which tickers each client holds, e.g. {"C0003": {"TSLA", "NVDA"}}
    held = positions.groupby("client_id")["ticker"].apply(set).to_dict()

    breaks, rows_to_drop, extra_rows = [], [], []

    # Pick ~break_rate of the rows to corrupt
    for i in np.flatnonzero(rng.random(len(snapshot)) < ccfg["break_rate"]):
        client_id, ticker = snapshot.at[i, "client_id"], snapshot.at[i, "ticker"]
        true_qty = int(snapshot.at[i, "quantity"])
        kind = str(rng.choice(kinds, p=weights))

        if kind == "quantity_mismatch":
            # Change the quantity by 1 up to half of it, up or down, never to 0 or below
            delta = int(rng.integers(1, max(1, true_qty // 2) + 1))
            if rng.random() < 0.5 and true_qty - delta >= 1:
                wrong_qty = true_qty - delta
            else:
                wrong_qty = true_qty + delta
            snapshot.at[i, "quantity"] = wrong_qty
            breaks.append([day, client_id, ticker, kind, true_qty, wrong_qty])

        elif kind == "missing_at_custodian":
            # The custodian simply doesn't have this position
            rows_to_drop.append(i)
            breaks.append([day, client_id, ticker, kind, true_qty, 0])

        else:  # missing_internally
            # The custodian has a position in a stock this client doesn't own
            not_held = [t for t in tickers if t not in held[client_id]]
            if not not_held:
                continue
            fake_ticker = str(rng.choice(not_held))
            fake_qty = int(rng.integers(1, 21))
            held[client_id].add(fake_ticker)            # don't pick the same one twice
            extra_rows.append({"as_of_date": day, "client_id": client_id,
                               "ticker": fake_ticker, "quantity": fake_qty})
            breaks.append([day, client_id, fake_ticker, kind, 0, fake_qty])

    snapshot = snapshot.drop(index=rows_to_drop)
    if extra_rows:
        snapshot = pd.concat([snapshot, pd.DataFrame(extra_rows)], ignore_index=True)

    return snapshot, pd.DataFrame(breaks, columns=BREAK_COLUMNS)

# ---------------------------------------------------------------------------
# Part 3
# ---------------------------------------------------------------------------

def save_day(day: date, snapshot: pd.DataFrame, breaks: pd.DataFrame) -> None:
    """Replace this day's snapshot and break log, in one transaction."""
    with get_engine().begin() as conn:
        conn.execute(text("DELETE FROM raw.custodian_positions WHERE as_of_date = :day"), {"day": day})
        conn.execute(text("DELETE FROM sim.injected_breaks WHERE as_of_date = :day"), {"day": day})
        snapshot.to_sql("custodian_positions", conn, schema="raw", if_exists="append", index=False)
        breaks.to_sql("injected_breaks", conn, schema="sim", if_exists="append", index=False)


def generate_custodian_for_day(day: date) -> int:
    cfg = load_config()
    positions, tickers = load_true_positions(day)
    if not tickers:
        print(f"{day}: no prices (not a trading day), skipping")
        return 0

    # Different stream from generate_trades (the extra 1), still reproducible per day
    rng = np.random.default_rng([cfg["simulation"]["seed"], day.toordinal(), 1])

    snapshot, breaks = corrupt(positions, tickers, day, cfg, rng)
    save_day(day, snapshot, breaks)

    print(f"{day}: custodian snapshot {len(snapshot)} rows "
          f"({len(positions)} true positions, {len(breaks)} breaks planted)")
    return len(snapshot)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate one day of custodian positions")
    parser.add_argument("--date", required=True, type=date.fromisoformat, help="YYYY-MM-DD")
    args = parser.parse_args()
    generate_custodian_for_day(args.date)

