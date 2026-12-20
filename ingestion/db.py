"""
db.py: shared helpers that every other script imports.

    get_engine()  -> SQLAlchemy Engine connected to the `pnl` database
    load_config() -> config.yaml as a Python dict

Test it with:  python -m ingestion.db
"""

import os
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine

# Project root = the folder ABOVE this file's folder (ingestion/ -> project root).
# Building paths from here means scripts work no matter which folder you run them from.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Read .env and put its values into environment variables (PGHOST, PGUSER, ...)
load_dotenv(PROJECT_ROOT / ".env")


def load_config() -> dict:
    """Read config.yaml into a dict, e.g. load_config()["tickers"]."""
    with open(PROJECT_ROOT / "config.yaml") as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """
    Create the database engine once and reuse it.

    @lru_cache remembers the result: the first call builds the engine,
    every later call returns that same engine instead of making a new one.
    """
    url = URL.create(
        drivername="postgresql+psycopg2",          # Postgres, via the psycopg2 driver
        username=os.getenv("PGUSER"),
        password=os.getenv("PGPASSWORD") or None,   # empty string -> no password
        host=os.getenv("PGHOST", "localhost"),      # second value = default if missing
        port=int(os.getenv("PGPORT", "5432")),
        database=os.getenv("PGDATABASE"),
    )
    return create_engine(url)


# This block only runs when you execute the file directly (python -m ingestion.db),
# not when another script imports it. Handy as a quick self-test.
if __name__ == "__main__":
    with get_engine().connect() as conn:
        db, user = conn.execute(text("SELECT current_database(), current_user")).one()
        print(f"Connected to database '{db}' as '{user}'")

    config = load_config()
    print(f"Config loaded: {len(config['tickers'])} tickers, "
          f"{config['clients']['n_clients']} clients")