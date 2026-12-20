"""
generate_clients.py: create the fake clients (run once).

Reads:   config.yaml (clients, risk_profiles, seed, dates)
Writes:  raw.clients        (what a real system would store)
         sim.client_profiles (hidden behaviour, only the generator uses this)

Steps:
    1. Seed everything: random.seed, numpy's default_rng(seed), Faker.seed(seed)
    2. Make n_clients IDs: C0001 ... C0200
    3. Assign each a risk_profile using the `share` weights
    4. Signup dates: the first n_initial get start_date; the rest get random
       dates spread across the simulation period
    5. Faker for first_name, last_name, email; random province + account_type
    6. Hidden profile per client:
         trades_per_day, typical_notional  <- from their risk profile
         favorite_tickers                  <- 3 to 6 tickers, drawn from the
                                              profile's preferred list first
    7. Write both tables. Make it re-runnable: clear the tables first
       (TRUNCATE), since this script always regenerates all clients.

Check yourself:
    SELECT risk_profile, count(*) FROM raw.clients GROUP BY 1;   -- ~60/100/40
"""
