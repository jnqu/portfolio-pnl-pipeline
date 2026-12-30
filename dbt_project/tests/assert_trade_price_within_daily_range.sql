-- Every trade's price should be between that day's low and high.
-- Set to WARN, not fail: the planted "price_deviation" anomalies break this
-- on purpose. It's a finding about the data, not a broken pipeline.

{{ config(severity = 'warn') }}

select t.trade_id, t.ticker, t.trade_date, t.price, p.low_price, p.high_price
from {{ ref('stg_trades') }} t
join {{ ref('stg_prices') }} p
  on  p.ticker     = t.ticker
  and p.price_date = t.trade_date
where t.price < p.low_price
   or t.price > p.high_price
   