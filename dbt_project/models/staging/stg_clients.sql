-- stg_clients: one row per client.

with source as (
    select * from {{ source('raw', 'clients') }}
)
select
    client_id,
    first_name,
    last_name,
    email,
    province,
    account_type,
    risk_profile,
    signup_date
from source