"""
plan:
1. read inputs from postgres
2. helper functions
3. regular trades for one client
4. planted anomaly trades
5. simulate one-day + add dirty data
6. save to postgres

generate_trades.py: create ONE trading day of fake trades.

Reads:   config.yaml, raw.prices, raw.clients, sim.client_profiles,
         raw.trades (earlier days, to know what each client currently holds)
Writes:  raw.trades, sim.anomaly_labels

Run:     python -m ingestion.generate_trades --date 2025-01-02
"""

import argparse
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from sqlalchemy import text

from ingestion.db import get_engine, load_config

NY = ZoneInfo("America/New_York")

TRADE_FIELDS = ["client_id", "ticker", "side", "quantity", "price", "fee",
                "executed_at", "anomaly_type"]
RAW_COLUMNS = ["trade_id", "client_id", "ticker", "side", "quantity", "price", "fee",
               "executed_at"]

# ---------------------------------------------------------------------------
# Part 1
# ---------------------------------------------------------------------------
PRICES_SQL = text("""
    SELECT ticker, low::float8 AS low, high::float8 AS high, close::float8 AS close
    FROM raw.prices
    WHERE price_date = :day
""")

CLIENTS_SQL = text("""
    SELECT c.client_id,
           p.trades_per_day::float8   AS trades_per_day,
           p.typical_notional::float8 AS typical_notional,
           p.favorite_tickers
    FROM raw.clients c
    JOIN sim.client_profiles p USING (client_id)
    WHERE c.signup_date <= :day
    ORDER BY c.client_id
""")

HOLDINGS_SQL = text("""
    WITH deduped AS (
        SELECT DISTINCT ON (trade_id)
               client_id, upper(trim(ticker)) AS ticker, side, quantity
        FROM raw.trades
        WHERE (executed_at AT TIME ZONE 'America/New_York')::date < :day
        ORDER BY trade_id, _loaded_at
    )
    SELECT client_id, ticker,
           sum(CASE WHEN side = 'buy' THEN quantity ELSE -quantity END) AS qty
    FROM deduped
    GROUP BY client_id, ticker
    HAVING sum(CASE WHEN side = 'buy' THEN quantity ELSE -quantity END) > 0
""")

def load_day_inputs(day: date):
    """Return (prices, clients, holdings) as they stand at the START of `day`."""
    with get_engine().connect() as conn:
        prices = pd.read_sql(PRICES_SQL, conn, params={"day": day}).set_index("ticker")
        clients = pd.read_sql(CLIENTS_SQL, conn, params={"day": day})
        h = pd.read_sql(HOLDINGS_SQL, conn, params={"day": day})
    holdings = {(row.client_id, row.ticker): int(row.qty) for row in h.itertuples()}
    return prices, clients, holdings

# ---------------------------------------------------------------------------
# Part 2
# ---------------------------------------------------------------------------
def seconds_of(hhmm: str) -> int:
    """'09:30' -> 34200 (seconds after midnight)."""
    hours, minutes = map(int, hhmm.split(":"))
    return hours * 3600 + minutes * 60


def to_timestamp(day: date, seconds) -> datetime:
    """Seconds after midnight, New York time -> timezone-aware datetime."""
    midnight = datetime(day.year, day.month, day.day, tzinfo=NY)
    return midnight + timedelta(seconds=int(seconds))


def make_trade(client_id, ticker, side, quantity, price, day, seconds, fee,
               anomaly_type=None) -> dict:
    """One trade as a dict (one future row of raw.trades)."""
    return {
        "client_id":    client_id,
        "ticker":       ticker,
        "side":         side,
        "quantity":     int(quantity),
        "price":        round(float(price), 4),
        "fee":          fee,
        "executed_at":  to_timestamp(day, seconds),
        "anomaly_type": anomaly_type,
    }


# ---------------------------------------------------------------------------
# Part 3
# ---------------------------------------------------------------------------
def client_trades(client, day, prices, holdings, cfg, rng) -> list[dict]:
    """A normal day of trading for one client. Updates `holdings` as it goes."""
    sim, tcfg = cfg["simulation"], cfg["trades"]

    n = rng.poisson(client.trades_per_day) # how many trades today (usually 0)
    if n == 0:
        return []

    # Pick all the times first and sort them, so trades happen in order
    open_s, close_s = seconds_of(sim["market_open"]), seconds_of(sim["market_close"])
    times = np.sort(rng.integers(open_s, close_s, size=n))

    all_tickers = list(prices.index)
    favorites = [t for t in client.favorite_tickers if t in prices.index]

    trades = []
    for seconds in times:
        # Which stock?
        if favorites and rng.random() < cfg["clients"]["favorite_prob"]:
            ticker = str(rng.choice(favorites))
        else:
            ticker = str(rng.choice(all_tickers))

        day_prices = prices.loc[ticker]
        price = rng.uniform(day_prices["low"], day_prices["high"])

        key = (client.client_id, ticker)
        held = holdings.get(key, 0)

        # Buy or sell? Can only sell what you hold.
        if held > 0 and rng.random() >= tcfg["buy_prob_when_holding"]:
            side = "sell"
            fraction = rng.choice(tcfg["sell_fractions"])
            quantity = max(1, int(held * fraction))      # never more than `held`
        else:
            side = "buy"
            notional = rng.lognormal(np.log(client.typical_notional), tcfg["notional_sigma"])
            quantity = max(1, int(round(notional / price)))

        # Update holdings so this client's NEXT trade today sees it
        holdings[key] = held + (quantity if side == "buy" else -quantity)
        trades.append(make_trade(client.client_id, ticker, side, quantity, price,
                                 day, seconds, tcfg["fee"]))
    return trades

# ---------------------------------------------------------------------------
# Part 4
# ---------------------------------------------------------------------------
def anomaly_trades(kind, client, day, prices, cfg, rng) -> list[dict]:
    sim, acfg, fee = cfg["simulation"], cfg["anomalies"], cfg["trades"]["fee"]
    open_s, close_s = seconds_of(sim["market_open"]), seconds_of(sim["market_close"])

    favorites = [t for t in client.favorite_tickers if t in prices.index] or list(prices.index)
    ticker = str(rng.choice(favorites))
    p = prices.loc[ticker]
    normal_qty = max(1, int(round(client.typical_notional / p["close"])))

    if kind == "size_spike":
        # 20-50x the client's normal size, otherwise an ordinary-looking trade
        qty = normal_qty * rng.integers(*acfg["size_spike_multiplier"], endpoint=True)
        return [make_trade(client.client_id, ticker, "buy", qty,
                           rng.uniform(p["low"], p["high"]), day,
                           rng.integers(open_s, close_s), fee, kind)]

    if kind == "off_hours":
        # Normal size and price, but stamped between midnight-5am or 8pm-midnight
        if rng.random() < 0.5:
            seconds = rng.integers(0, 5 * 3600)
        else:
            seconds = rng.integers(20 * 3600, 24 * 3600)
        return [make_trade(client.client_id, ticker, "buy", normal_qty,
                           rng.uniform(p["low"], p["high"]), day, seconds, fee, kind)]

    if kind == "price_deviation":
        # Price 10-25% above or below the day's close
        deviation = rng.uniform(*acfg["price_deviation_pct"]) * rng.choice([-1, 1])
        return [make_trade(client.client_id, ticker, "buy", normal_qty,
                           p["close"] * (1 + deviation), day,
                           rng.integers(open_s, close_s), fee, kind)]

    if kind == "rapid_fire":
        # 8-15 small buys squeezed into a 10-minute window
        k = rng.integers(*acfg["rapid_fire_count"], endpoint=True)
        window = acfg["rapid_fire_window_minutes"] * 60
        start = rng.integers(open_s, close_s - window)
        trades = []
        for seconds in np.sort(rng.integers(start, start + window, size=k)):
            t = str(rng.choice(favorites))
            q = prices.loc[t]
            qty = max(1, int(round(client.typical_notional * rng.uniform(0.1, 0.3) / q["close"])))
            trades.append(make_trade(client.client_id, t, "buy", qty,
                                     rng.uniform(q["low"], q["high"]), day, seconds, fee, kind))
        return trades

    raise ValueError(f"Unknown anomaly type: {kind}")

# ---------------------------------------------------------------------------
# Part 5
# ---------------------------------------------------------------------------
def simulate_day(day, prices, clients, holdings, cfg, rng) -> pd.DataFrame:
    """Normal trades for every client, then anomalies, sorted by time, with IDs."""
    trades = []
    for client in clients.itertuples():
        trades += client_trades(client, day, prices, holdings, cfg, rng)

    acfg = cfg["anomalies"]
    kinds = list(acfg["type_weights"])
    weights = list(acfg["type_weights"].values())
    n_events = rng.poisson(acfg["rate"] * len(trades))
    for _ in range(n_events):
        kind = str(rng.choice(kinds, p=weights))
        client = clients.iloc[rng.integers(len(clients))]
        trades += anomaly_trades(kind, client, day, prices, cfg, rng)

    df = pd.DataFrame(trades, columns=TRADE_FIELDS)
    df = df.sort_values("executed_at", ignore_index=True)
    df.insert(0, "trade_id", [f"T{day:%Y%m%d}-{i + 1:04d}" for i in range(len(df))])
    return df


def add_dirty_data(df: pd.DataFrame, cfg, rng) -> pd.DataFrame:
    """Mess the data up on purpose: messy tickers + duplicated rows."""
    dcfg = cfg["dirty_data"]
    df = df.copy()

    messy = rng.random(len(df)) < dcfg["messy_ticker_rate"]
    df.loc[messy, "ticker"] = [f" {t.lower()} " for t in df.loc[messy, "ticker"]]

    dupes = df[rng.random(len(df)) < dcfg["duplicate_rate"]]
    return pd.concat([df, dupes], ignore_index=True)

# ---------------------------------------------------------------------------
# Part 6
# ---------------------------------------------------------------------------
def save_day(day: date, trades: pd.DataFrame, labels: pd.DataFrame) -> None:
    """Delete this day's trades and labels, then insert the new ones, in one transaction."""
    prefix = f"T{day:%Y%m%d}-%" # e.g. 'T20250102-%' matches that day's IDs
    with get_engine().begin() as conn:
        conn.execute(text("DELETE FROM sim.anomaly_labels WHERE trade_id LIKE :p"), {"p": prefix})
        conn.execute(text("DELETE FROM raw.trades WHERE trade_id LIKE :p"), {"p": prefix})
        trades[RAW_COLUMNS].to_sql("trades", conn, schema="raw", if_exists="append", index=False)
        labels.to_sql("anomaly_labels", conn, schema="sim", if_exists="append", index=False)

def generate_trades_for_day(day: date) -> int:
    cfg = load_config()
    prices, clients, holdings = load_day_inputs(day)
    if prices.empty:
        print(f"{day}: no prices (not a trading day), skipping")
        return 0

    # Seed from (seed, day) -> the same day always gets the same trades
    rng = np.random.default_rng([cfg["simulation"]["seed"], day.toordinal()])

    trades = simulate_day(day, prices, clients, holdings, cfg, rng)
    labels = trades.loc[trades["anomaly_type"].notna(), ["trade_id", "anomaly_type"]]
    trades = add_dirty_data(trades, cfg, rng)
    save_day(day, trades, labels)

    print(f"{day}: {len(trades)} trades ({len(labels)} anomalous) "
          f"for {len(clients)} active clients")
    return len(trades)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate one day of trades")
    parser.add_argument("--date", required=True, type=date.fromisoformat, help="YYYY-MM-DD")
    args = parser.parse_args()
    generate_trades_for_day(args.date)