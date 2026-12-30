-- Nobody can hold fewer than 0 shares. Any row returned = a bug.

select trade_id, client_id, ticker, shares_after
from {{ ref('int_trades_avg_cost') }}
where shares_after < 0