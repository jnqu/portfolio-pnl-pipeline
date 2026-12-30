-- fct_daily_client_pnl: one row per client per trading day, adding up all
-- their stocks: what their portfolio is worth and their total profit/loss.

select
    as_of_date,
    client_id,
    count(*) filter (where shares > 0)                  as positions_held,
    sum(cost_basis)                                     as cost_basis,
    sum(market_value)                                   as market_value,
    sum(unrealized_pnl)                                 as unrealized_pnl,
    sum(realized_pnl_day)                               as realized_pnl_day,
    sum(realized_pnl_to_date)                           as realized_pnl_to_date,
    sum(unrealized_pnl) + sum(realized_pnl_to_date)     as total_pnl
from {{ ref('int_daily_positions') }}
group by as_of_date, client_id
