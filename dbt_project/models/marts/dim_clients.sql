-- dim_clients: one row per client, with their profile and trading activity.

with clients as (

    select * from {{ ref('stg_clients') }}

),

activity as (

    select
        client_id,
        min(trade_date) as first_trade_date,
        max(trade_date) as last_trade_date,
        count(*)        as total_trades
    from {{ ref('stg_trades') }}
    group by client_id

)

select
    c.client_id,
    c.first_name || ' ' || c.last_name          as full_name,
    c.email,
    c.province,
    c.account_type,
    c.risk_profile,
    c.signup_date,
    a.first_trade_date,
    a.last_trade_date,
    coalesce(a.total_trades, 0)                 as total_trades
from clients c
left join activity a on a.client_id = c.client_id