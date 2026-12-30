-- fct_daily_positions: one row per client, per stock, per trading day,
-- for stocks the client actually holds (shares > 0).

select
    as_of_date,
    client_id,
    ticker,
    shares,
    avg_cost,
    cost_basis,
    close_price,
    market_value,
    unrealized_pnl
from {{ ref('int_daily_positions') }}
where shares > 0