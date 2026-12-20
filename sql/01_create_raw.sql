-- ============================================================
-- 01_create_raw.sql
-- Creates the schemas and tables the Python scripts load into.
-- Run with:  psql -U postgres -d pnl -f sql/01_create_raw.sql
--
-- Rules for raw tables:
--   * NO primary keys or constraints: raw = "what arrived", mess included.
--   * Every raw table gets:  _loaded_at timestamptz default now()
--   * Use IF NOT EXISTS so the script can be re-run safely.
-- ============================================================



-- ---------- Schemas ----------
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS sim;
CREATE SCHEMA IF NOT EXISTS ml;

-- ---------- raw.clients: one row per client ----------
CREATE TABLE IF NOT EXISTS raw.clients (
    client_id     text,                       -- e.g. C0001
    first_name    text,
    last_name     text,
    email         text,
    province      text,
    account_type  text,                       -- TFSA / RRSP / Non-registered
    risk_profile  text,                       -- conservative / balanced / aggressive
    signup_date   date,
    _loaded_at    timestamptz DEFAULT now()   -- filled in automatically on insert
);

-- ---------- raw.trades: one row per trade ----------
CREATE TABLE IF NOT EXISTS raw.trades (
    trade_id      text,                       -- e.g. T20250102-0001
    client_id     text,
    ticker        text,                       -- sometimes messy, e.g. ' aapl '
    side          text,                       -- buy / sell
    quantity      integer,                    -- always positive; side gives direction
    price         numeric(12,4),              -- up to 12 digits, 4 after the decimal
    fee           numeric(8,2),
    executed_at   timestamptz,                -- timestamp WITH timezone
    _loaded_at    timestamptz DEFAULT now()
);

-- ---------- raw.prices: one row per ticker per trading day ----------
CREATE TABLE IF NOT EXISTS raw.prices (
    ticker        text,
    price_date    date,
    open          numeric(12,4),
    high          numeric(12,4),
    low           numeric(12,4),
    close         numeric(12,4),
    volume        bigint,                     -- bigint: volumes can exceed 2 billion
    _loaded_at    timestamptz DEFAULT now(),
    -- The one exception to "no constraints in raw": this lets the loader
    -- use INSERT ... ON CONFLICT to update instead of duplicating.
    UNIQUE (ticker, price_date)
);

-- ---------- raw.custodian_positions: the custodian's daily snapshot ----------
CREATE TABLE IF NOT EXISTS raw.custodian_positions (
    as_of_date    date,
    client_id     text,
    ticker        text,
    quantity      integer,
    _loaded_at    timestamptz DEFAULT now()
);

-- ============================================================
-- sim schema: ONLY the generator writes here, ONLY evaluation reads it.
-- dbt models and the ML model must never touch these tables.
-- ============================================================
-- Hidden behaviour per client, reused on every generator run

CREATE TABLE IF NOT EXISTS sim.client_profiles (
    client_id         text,
    trades_per_day    numeric,                -- Poisson rate
    typical_notional  numeric,                -- typical $ size of a buy
    favorite_tickers  text[]                  -- a list of text, e.g. {AAPL,KO,SPY}
);

-- Answer key for anomaly detection
CREATE TABLE IF NOT EXISTS sim.anomaly_labels (
    trade_id      text,
    anomaly_type  text                        -- size_spike / off_hours / price_deviation / rapid_fire
);

-- Answer key for reconciliation
CREATE TABLE IF NOT EXISTS sim.injected_breaks (
    as_of_date     date,
    client_id      text,
    ticker         text,
    break_type     text,                      -- quantity_mismatch / missing_at_custodian / missing_internally
    true_qty       integer,                   -- what the client really holds
    custodian_qty  integer                    -- what the corrupted snapshot says
);
