-- stg_trades: one clean row per trade.
--   * removes duplicate trades (same trade_id sent twice)
--   * fixes messy tickers (' aapl ' -> 'AAPL')
--   * adds signed_quantity, gross_amount and trade_date

with source as (
    select * from {{ source('raw', 'trades') }}
),

numbered as (
    -- Number each copy of a trade_id: 1, 2, 3... Duplicates get 2 and up.
    select
        *,
        row_number() over (partition by trade_id order by _loaded_at) as copy_number
    from source
)

select
    trade_id,
    client_id,
    upper(trim(ticker)) as ticker,
    lower(trim(side)) as side,
    quantity,
    case when lower(trim(side)) = 'buy' then quantity
         else -quantity end as signed_quantity,
    price,
    fee,
    quantity * price as gross_amount,
    executed_at,
    (executed_at at time zone 'America/New_York')::date as trade_date
from numbered
where copy_number = 1          -- keep only the first copy of each trade