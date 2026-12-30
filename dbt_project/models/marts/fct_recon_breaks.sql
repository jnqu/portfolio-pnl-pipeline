-- fct_recon_breaks: every difference between OUR positions and the
-- CUSTODIAN's, one row per break.
--
-- Only days that have a custodian snapshot are compared.

with ours as (

    select as_of_date, client_id, ticker, shares as internal_quantity
    from {{ ref('int_daily_positions') }}
    where shares > 0
      and as_of_date in (select distinct as_of_date from {{ ref('stg_custodian_positions') }})

),

custodian as (

    select as_of_date, client_id, ticker, custodian_quantity
    from {{ ref('stg_custodian_positions') }}

),

compared as (

    -- Full outer join: keep rows that exist on EITHER side.
    -- A missing side shows up as null, which we treat as 0 shares.
    select
        coalesce(o.as_of_date, c.as_of_date) as as_of_date,
        coalesce(o.client_id, c.client_id) as client_id,
        coalesce(o.ticker, c.ticker) as ticker,
        coalesce(o.internal_quantity, 0) as internal_quantity,
        coalesce(c.custodian_quantity, 0) as custodian_quantity
    from ours o
    full outer join custodian c
      on  o.as_of_date = c.as_of_date
      and o.client_id  = c.client_id
      and o.ticker     = c.ticker

)

select
    as_of_date,
    client_id,
    ticker,
    internal_quantity,
    custodian_quantity,
    custodian_quantity - internal_quantity as difference,
    case
        when internal_quantity = 0  then 'missing_internally'
        when custodian_quantity = 0 then 'missing_at_custodian'
        else 'quantity_mismatch'
    end as break_type
from compared
where internal_quantity <> custodian_quantity