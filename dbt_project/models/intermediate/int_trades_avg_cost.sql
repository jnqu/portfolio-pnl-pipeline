-- int_trades_avg_cost: every trade, with the client's running position in
-- that stock AFTER the trade, their average cost per share, and the realized
-- profit/loss on sells.
--
-- One row per trade. Rules (average cost method):
--   buy : avg_cost = (old shares x old avg_cost + qty x price + fee) / new shares
--   sell: avg_cost stays the same
--         realized P&L = qty x (price - avg_cost) - fee

with recursive

trades as (

    -- Number each client's trades in each stock: 1, 2, 3... in time order
    select
        trade_id,
        client_id,
        ticker,
        trade_date,
        executed_at,
        side,
        quantity,
        signed_quantity,
        price,
        fee,
        row_number() over (
            partition by client_id, ticker
            order by executed_at, trade_id
        ) as trade_seq
    from {{ ref('stg_trades') }}

),

running as (

    -- Starting point: each client's FIRST trade in each stock (always a buy)
    select
        t.*,
        t.quantity                                             as shares_after,
        ((t.quantity * t.price + t.fee) / t.quantity)::numeric as avg_cost_after,
        0::numeric                                             as realized_pnl
    from trades t
    where t.trade_seq = 1

    union all

    -- Repeat step: join each row to the SAME client's NEXT trade in that stock
    select
        t.*,
        r.shares_after + t.signed_quantity                     as shares_after,
        case
            when t.side = 'buy' then
                (r.shares_after * r.avg_cost_after + t.quantity * t.price + t.fee)
                / (r.shares_after + t.quantity)
            else r.avg_cost_after
        end                                                    as avg_cost_after,
        case
            when t.side = 'sell' then
                t.quantity * (t.price - r.avg_cost_after) - t.fee
            else 0
        end                                                    as realized_pnl
    from running r
    join trades t
      on  t.client_id = r.client_id
      and t.ticker    = r.ticker
      and t.trade_seq = r.trade_seq + 1

)

select
    trade_id,
    client_id,
    ticker,
    trade_date,
    executed_at,
    trade_seq,
    side,
    quantity,
    signed_quantity,
    price,
    fee,
    shares_after - signed_quantity             as shares_before,
    shares_after,
    round(avg_cost_after, 6)                   as avg_cost_after,
    round(shares_after * avg_cost_after, 4)    as cost_basis_after,
    round(realized_pnl, 4)                     as realized_pnl
from running