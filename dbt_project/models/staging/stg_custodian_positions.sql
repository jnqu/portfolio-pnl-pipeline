-- stg_custodian_positions: the custodian's end-of-day holdings, one row per
-- client per stock per day.

with source as (
    select * from {{ source('raw', 'custodian_positions') }}
)

select
    as_of_date,
    client_id,
    upper(trim(ticker))   as ticker,
    quantity              as custodian_quantity
from source