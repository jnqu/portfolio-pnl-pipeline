-- ============================================================
-- 01_create_raw.sql
-- Creates the schemas and tables the Python scripts load into.
-- Run with:  psql -d pnl -f sql/01_create_raw.sql
--
-- Rules for raw tables:
--   * NO primary keys or constraints: raw = "what arrived", mess included.
--   * Every raw table gets:  _loaded_at timestamptz default now()
--   * Use IF NOT EXISTS so the script can be re-run safely.
-- ============================================================


-- TODO 1: create three schemas: raw, sim, ml
--   (dbt creates staging / intermediate / marts itself in Phase 2)


-- TODO 2: raw.clients
--   client_id     text        e.g. C0001
--   first_name    text
--   last_name     text
--   email         text
--   province      text
--   account_type  text        TFSA / RRSP / Non-registered
--   risk_profile  text        conservative / balanced / aggressive
--   signup_date   date
--   _loaded_at    timestamptz default now()


-- TODO 3: raw.trades
--   trade_id      text          e.g. T0000001
--   client_id     text
--   ticker        text          (sometimes messy on purpose)
--   side          text          buy / sell
--   quantity      integer       always positive
--   price         numeric(12,4)
--   fee           numeric(8,2)
--   executed_at   timestamptz   (always store the timezone)
--   _loaded_at    timestamptz default now()


-- TODO 4: raw.prices
--   ticker        text
--   price_date    date
--   open, high, low, close   numeric(12,4)
--   volume        bigint
--   _loaded_at    timestamptz default now()
--   Exception to the no-constraints rule: add a UNIQUE (ticker, price_date)
--   so the loader can "upsert" with INSERT ... ON CONFLICT.


-- TODO 5: raw.custodian_positions
--   as_of_date    date
--   client_id     text
--   ticker        text
--   quantity      integer
--   _loaded_at    timestamptz default now()


-- ---------- sim schema: generator's private state + answer keys ----------
-- The pipeline (dbt, ML) must NEVER read from sim. Only evaluation does.

-- TODO 6: sim.client_profiles   (hidden behaviour the generator needs every run)
--   client_id         text
--   trades_per_day    numeric
--   typical_notional  numeric
--   favorite_tickers  text[]      (Postgres array type)


-- TODO 7: sim.anomaly_labels
--   trade_id      text
--   anomaly_type  text   size_spike / off_hours / price_deviation / rapid_fire


-- TODO 8: sim.injected_breaks
--   as_of_date     date
--   client_id      text
--   ticker         text
--   break_type     text   quantity_mismatch / missing_at_custodian / missing_internally
--   true_qty       integer
--   custodian_qty  integer
