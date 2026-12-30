-- fct_trades: one row per trade, with the position and profit/loss it produced.

select
    trade_id,
    client_id,
    ticker,
    trade_date,
    executed_at,
    side,
    quantity,
    price,
    fee,
    round(quantity * price, 4)  as trade_value,
    shares_before,
    shares_after,
    avg_cost_after,
    realized_pnl
from {{ ref('int_trades_avg_cost') }}