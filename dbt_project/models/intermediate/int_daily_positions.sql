-- int_daily_positions: one row per client, per stock, per trading day,
-- showing what they held at the END of that day and what it was worth.
--
-- Days with no trade copy forward the last known position
-- (if you bought on Monday and did nothing Tuesday, you still own it Tuesday).

with trading_days as (

    select distinct price_date as as_of_date
    from {{ ref('stg_prices') }}

),

numbered as (

    -- Number each client+stock+day's trades from the LAST one backwards,
    -- and add up that day's realized profit/loss
    select
        client_id,
        ticker,
        trade_date,
        shares_after,
        avg_cost_after,
        sum(realized_pnl) over (partition by client_id, ticker, trade_date) as realized_pnl_day,
        row_number() over (
            partition by client_id, ticker, trade_date
            order by trade_seq desc
        ) as last_first
    from {{ ref('int_trades_avg_cost') }}

),

end_of_day as (

    -- The day's last trade = the position at the end of that day
    select client_id, ticker, trade_date, shares_after, avg_cost_after, realized_pnl_day
    from numbered
    where last_first = 1

),

first_trade as (

    -- When each client first traded each stock
    select client_id, ticker, min(trade_date) as first_trade_date
    from end_of_day
    group by client_id, ticker

),

calendar as (

    -- Every trading day from each client+stock's first trade onwards
    select f.client_id, f.ticker, d.as_of_date
    from first_trade f
    join trading_days d on d.as_of_date >= f.first_trade_date

),

with_trades as (

    -- Attach end-of-day positions to the calendar. Days without a trade are
    -- empty (null). The running count gives every day a "group number" that
    -- only goes up on trade days, so each empty day shares a group with the
    -- last trade day before it.
    select
        c.client_id,
        c.ticker,
        c.as_of_date,
        e.shares_after,
        e.avg_cost_after,
        coalesce(e.realized_pnl_day, 0) as realized_pnl_day,
        count(e.trade_date) over (
            partition by c.client_id, c.ticker
            order by c.as_of_date
        ) as grp
    from calendar c
    left join end_of_day e
      on  e.client_id  = c.client_id
      and e.ticker     = c.ticker
      and e.trade_date = c.as_of_date

),

filled as (

    -- Copy the trade day's values to every empty day in the same group
    select
        client_id,
        ticker,
        as_of_date,
        realized_pnl_day,
        max(shares_after)   over (partition by client_id, ticker, grp) as shares,
        max(avg_cost_after) over (partition by client_id, ticker, grp) as avg_cost
    from with_trades

)

select
    f.client_id,
    f.ticker,
    f.as_of_date,
    f.shares,
    f.avg_cost,
    round(f.shares * f.avg_cost, 4)                          as cost_basis,
    p.close_price,
    round(f.shares * p.close_price, 4)                       as market_value,
    round(f.shares * (p.close_price - f.avg_cost), 4)        as unrealized_pnl,
    f.realized_pnl_day,
    sum(f.realized_pnl_day) over (
        partition by f.client_id, f.ticker
        order by f.as_of_date
    )                                                        as realized_pnl_to_date
from filled f
join {{ ref('stg_prices') }} p
  on  p.ticker     = f.ticker
  and p.price_date = f.as_of_date