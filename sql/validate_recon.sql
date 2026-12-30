-- validate_recon.sql: grade marts.fct_recon_breaks against the answer key.
-- Run with:  psql -U postgres -d pnl -f sql/validate_recon.sql
--
-- This lives OUTSIDE dbt on purpose: dbt models must never read the sim schema.

with found as (
    select as_of_date, client_id, ticker, break_type from marts.fct_recon_breaks
),

planted as (
    select as_of_date, client_id, ticker, break_type from sim.injected_breaks
)

select
    count(*) filter (where f.client_id is not null and p.client_id is not null) as caught,
    count(*) filter (where f.client_id is null)                                as missed,
    count(*) filter (where p.client_id is null)                                as extra,
    count(*) filter (where f.break_type = p.break_type)                        as right_type
from found f
full outer join planted p
  on  f.as_of_date = p.as_of_date
  and f.client_id  = p.client_id
  and f.ticker     = p.ticker;