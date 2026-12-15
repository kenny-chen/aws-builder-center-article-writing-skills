# pricer/

FX knock-in barrier pricing on simulated macro factor paths. Golden serial and chunk workers must import the same functions.

Planned modules:

- `paths.py` — load Parquet shocks for index range
- `barrier.py` — path-dependent PV along spot path
- `portfolio.py` — sum legs, loss stats