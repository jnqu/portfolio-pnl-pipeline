"""
generate_clients.py: create the fake clients (run once, before generating trades).

Reads:   config.yaml, raw.prices (which tickers are available)
Writes:  raw.clients          what a real brokerage would store
         sim.client_profiles  hidden behaviour, only the trade generator reads this

Run:     python -m ingestion.generate_clients

WARNING: re-running wipes and recreates ALL clients. Once trades exist,
regenerating clients means regenerating trades too (via backfill).
"""

import re

import numpy as np
import pandas as pd
from faker import Faker
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import ARRAY, TEXT

from ingestion.db import get_engine, load_config

# Canadian provinces, weighted roughly by population so the data looks realistic
PROVINCES = ["ON", "QC", "BC", "AB", "MB", "SK", "NS", "NB", "NL", "PE"]
PROVINCE_WEIGHTS = np.array([38.5, 22.0, 13.8, 12.0, 3.6, 3.0, 2.6, 2.1, 1.3, 0.4])
PROVINCE_WEIGHTS = PROVINCE_WEIGHTS / PROVINCE_WEIGHTS.sum()

def available_tickers() -> list[str]:
    """Tickers that actually have prices in the database (not just the ones in config)."""
    with get_engine().connect() as conn:
        rows = conn.execute(text("SELECT DISTINCT ticker FROM raw.prices ORDER BY ticker")).all()
    return [row[0] for row in rows]

def make_signup_dates(rng, n_total: int, n_initial: int, start: str, end: str) -> list:
    """First n_initial clients join on day one; the rest join gradually, in ID order."""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    total_days = (end - start).days

    # Random day offsets for the late joiners, sorted so C0151 joins before C0152, etc.
    offsets = np.sort(rng.integers(1, total_days + 1, size=n_total - n_initial))

    initial = [start.date()] * n_initial
    later = [(start + pd.Timedelta(days=int(d))).date() for d in offsets]
    return initial + later


def pick_favorites(rng, preferred: list[str], all_tickers: list[str], k: int) -> list[str]:
    """Choose k favourite tickers, taking from the profile's preferred list first."""
    preferred = [t for t in preferred if t in all_tickers]      # drop any that have no prices
    others = [t for t in all_tickers if t not in preferred]
    pool = list(rng.permutation(preferred)) + list(rng.permutation(others))
    return [str(t) for t in pool[:k]]


def make_email(first: str, last: str, rng) -> str:
    """e.g. 'Émilie', "O'Brien" -> 'milie.obrien42@example.com'"""
    clean = lambda s: re.sub(r"[^a-z]", "", s.lower())          # keep only a-z
    return f"{clean(first)}.{clean(last)}{int(rng.integers(1, 100))}@example.com"

def generate_clients() -> tuple[pd.DataFrame, pd.DataFrame]:
    config = load_config()
    sim, cfg, profiles = config["simulation"], config["clients"], config["risk_profiles"]

    # Seeding: same seed -> the exact same 200 clients every run
    rng = np.random.default_rng(sim["seed"])
    Faker.seed(sim["seed"])
    fake = Faker("en_CA")

    tickers = available_tickers()
    n = cfg["n_clients"]

    # Assign each client a risk profile, using the share weights from config
    profile_names = list(profiles)                              # ['conservative', 'balanced', 'aggressive']
    shares = [profiles[p]["share"] for p in profile_names]      # [0.30, 0.50, 0.20]
    risk = rng.choice(profile_names, size=n, p=shares)

    signup_dates = make_signup_dates(rng, n, cfg["n_initial"],
                                     sim["start_date"], sim["backfill_end_date"])

    clients, hidden = [], []
    for i in range(n):
        client_id = f"C{i + 1:04d}"                             # 0 -> C0001, 199 -> C0200
        profile_name = str(risk[i])
        profile = profiles[profile_name]
        first, last = fake.first_name(), fake.last_name()

        clients.append({
            "client_id":    client_id,
            "first_name":   first,
            "last_name":    last,
            "email":        make_email(first, last, rng),
            "province":     str(rng.choice(PROVINCES, p=PROVINCE_WEIGHTS)),
            "account_type": str(rng.choice(cfg["account_types"])),
            "risk_profile": profile_name,
            "signup_date":  signup_dates[i],
        })

        # Hidden behaviour: the profile's average, varied by +/-50% per client
        k = int(rng.integers(cfg["favorite_tickers_min"], cfg["favorite_tickers_max"] + 1))
        hidden.append({
            "client_id":        client_id,
            "trades_per_day":   round(profile["trades_per_day"] * rng.uniform(0.5, 1.5), 4),
            "typical_notional": round(profile["typical_notional"] * rng.uniform(0.5, 1.5), 2),
            "favorite_tickers": pick_favorites(rng, profile["preferred_tickers"], tickers, k),
        })

    return pd.DataFrame(clients), pd.DataFrame(hidden)


def generate_clients() -> tuple[pd.DataFrame, pd.DataFrame]:
    config = load_config()
    sim, cfg, profiles = config["simulation"], config["clients"], config["risk_profiles"]

    # Seeding: same seed -> the exact same 200 clients every run
    rng = np.random.default_rng(sim["seed"])
    Faker.seed(sim["seed"])
    fake = Faker("en_CA")

    tickers = available_tickers()
    n = cfg["n_clients"]

    profile_names = list(profiles)                              # ['conservative', 'balanced', 'aggressive']
    shares = [profiles[p]["share"] for p in profile_names]      # [0.30, 0.50, 0.20]
    risk = rng.choice(profile_names, size=n, p=shares)

    signup_dates = make_signup_dates(rng, n, cfg["n_initial"],
                                     sim["start_date"], sim["backfill_end_date"])

    clients, hidden = [], []
    for i in range(n):
        client_id = f"C{i + 1:04d}"                             # 0 -> C0001, 199 -> C0200
        profile_name = str(risk[i])
        profile = profiles[profile_name]
        first, last = fake.first_name(), fake.last_name()

        clients.append({
            "client_id":    client_id,
            "first_name":   first,
            "last_name":    last,
            "email":        make_email(first, last, rng),
            "province":     str(rng.choice(PROVINCES, p=PROVINCE_WEIGHTS)),
            "account_type": str(rng.choice(cfg["account_types"])),
            "risk_profile": profile_name,
            "signup_date":  signup_dates[i],
        })

        # Hidden behaviour: the profile's average, varied by +/-50% per client
        k = int(rng.integers(cfg["favorite_tickers_min"], cfg["favorite_tickers_max"] + 1))
        hidden.append({
            "client_id":        client_id,
            "trades_per_day":   round(profile["trades_per_day"] * rng.uniform(0.5, 1.5), 4),
            "typical_notional": round(profile["typical_notional"] * rng.uniform(0.5, 1.5), 2),
            "favorite_tickers": pick_favorites(rng, profile["preferred_tickers"], tickers, k),
        })

    return pd.DataFrame(clients), pd.DataFrame(hidden)

def load_clients(clients: pd.DataFrame, hidden: pd.DataFrame) -> None:
    """Wipe and reload both tables in one transaction."""
    with get_engine().begin() as conn:
        conn.execute(text("TRUNCATE raw.clients, sim.client_profiles"))
        clients.to_sql("clients", conn, schema="raw", if_exists="append", index=False)
        hidden.to_sql("client_profiles", conn, schema="sim", if_exists="append", index=False,
                      dtype={"favorite_tickers": ARRAY(TEXT)})

def main() -> None:
    clients, hidden = generate_clients()
    load_clients(clients, hidden)

    with get_engine().connect() as conn:
        rows = conn.execute(text("""
            SELECT risk_profile, count(*), min(signup_date), max(signup_date)
            FROM raw.clients
            GROUP BY risk_profile
            ORDER BY risk_profile
        """)).all()

    print(f"Loaded {len(clients)} clients:")
    for profile, count, first_signup, last_signup in rows:
        print(f"  {profile:<13} {count:>3} clients   signups {first_signup} -> {last_signup}")


if __name__ == "__main__":
    main()