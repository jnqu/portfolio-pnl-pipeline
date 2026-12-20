"""
generate_custodian.py: create the custodian's snapshot for ONE day.

Main function:
    generate_custodian_for_day(as_of_date)

Reads:   raw.trades (de-duplicated!) up to and including as_of_date
Writes:  raw.custodian_positions, sim.injected_breaks

Steps:
    1. TRUE holdings per (client_id, ticker) as of the end of that day.
       Clean the tickers and de-duplicate trade_ids in this query, or the
       "truth" will be wrong. Keep only quantity > 0.
    2. Corrupt ~custodian.break_rate of rows:
         quantity_mismatch    change the quantity (never to the same value)
         missing_at_custodian drop the row
         missing_internally   add a row for a ticker the client doesn't hold
    3. Log every corruption in sim.injected_breaks (true_qty, custodian_qty)
    4. Idempotent load: DELETE that as_of_date, then INSERT

Check yourself:
    SELECT break_type, count(*) FROM sim.injected_breaks GROUP BY 1;
"""
