-- stg_prices: one row per ticker per trading day, with clearer column names.
-- Rows without a closing price are dropped: they come from a day whose data
-- wasn't finished yet when it was downloaded.

with source as (
    select * from {{ source('raw', 'prices') }}
)
select
    ticker,
    price_date,
    open as open_price,
    high as high_price,
    low as low_price,
    close as close_price,
    volume
from source
where close is not null