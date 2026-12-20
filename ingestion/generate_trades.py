"""
generate_trades.py: create ONE trading day of fake trades.

Main function:
    generate_trades_for_day(trade_date) -> loads that day's trades

Reads:   config.yaml, raw.prices (that day's low/high/close),
         raw.clients + sim.client_profiles,
         current holdings (sum of signed quantities of all EARLIER trades,
                           de-duplicated by trade_id!)
Writes:  raw.trades, sim.anomaly_labels

Steps for each client who has signed up by trade_date:
    1. n = Poisson(trades_per_day)            # usually 0
    2. For each trade:
         ticker   favourite (favorite_prob) or any ticker
         side     not holding -> buy; holding -> buy with buy_prob_when_holding
         quantity buy:  lognormal(typical_notional, notional_sigma) / price,
                        rounded, minimum 1
                  sell: a sell_fraction of current holding (never more!)
         price    uniform between that day's low and high
         time     random between market_open and market_close, New York time
         fee      config fee
       Update the in-memory holdings after each trade, so a later trade
       on the same day sees it.
    3. Inject anomalies (~anomalies.rate) and record each in sim.anomaly_labels
    4. Inject dirty data: duplicates + messy tickers (NOT labelled; they're
       pipeline-quality problems, not suspicious trades)
    5. Idempotent load: DELETE that day's trades (and their labels), then INSERT

Seeding tip: seed the RNG with (seed + day number) so regenerating one
day gives the same trades without regenerating everything before it.

trade_id tip: must be unique across ALL days. One option: date-based,
e.g. T20250102-0001.

Check yourself:
    SELECT executed_at::date, count(*) FROM raw.trades GROUP BY 1 ORDER BY 1;
"""
