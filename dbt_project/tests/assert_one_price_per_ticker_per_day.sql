-- Each ticker should have exactly one price per day. Any row returned = a duplicate.

select ticker, price_date, count(*) as copies
from {{ ref('stg_prices') }}
group by ticker, price_date
having count(*) > 1