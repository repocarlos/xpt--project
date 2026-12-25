# Daily SPY terminal-threshold feasibility screen

This tool studies the Polymarket daily SPY “closes above K” family. It is not for the monthly “SPY hit” markets, which resolve on intramonth high/low touches and are path-dependent.

## Collection

`daily_spy_history.py` discovers daily events with Gamma and reads YES-token price points from the CLOB price-history endpoint. It requests the 15-minute window ending 15 minutes before the regular-session close in America/New_York; the 2026-11-27 early close is handled at 12:45 p.m. ET. It selects the latest point at or before the target and records point age and missing/stale status.

```sh
python3 research/options/daily_spy_history.py \
  --start 2026-08-03 --end 2026-11-30 \
  --output /path/to/approved/working-copy/spy_daily_history
```

Outputs are `events.csv`, `contracts.csv`, `history_points.csv`, `snapshots.csv`, `summary.json`, and a checksum `manifest.json`. All raw and derived PM records should be retained/shared only under the source-use and approved storage rules documented in the project data-collection plan. No live order book or option-chain input is requested.

## Quality summary

`summarize_daily_spy_history.py` computes event/strike coverage, point age, strict-rule and Pyth-source checks, missing/stale rows, and raw YES-price monotonicity diagnostics.

```sh
python3 research/options/summarize_daily_spy_history.py \
  /path/to/approved/working-copy/spy_daily_history \
  --output /path/to/approved/working-copy/quality_summary.json
```

Historical CLOB price points are not historical bids, asks, sizes, or depth. Cumulative volume is not point-in-time liquidity. A PM price curve can be shown as an indicative market-price series, but its monotonic repair is a model choice. It cannot establish executable quotes or a listed-options mispricing.

For the Aug–Nov 2026 SPY sample and the candidate Cboe listed-options source, see [`historical-options-source-audit.md`](historical-options-source-audit.md). The current route is PM-only descriptive research until Cboe confirms exact study-date coverage, price, and applicable storage/derived-display rights in writing. The Cboe product's American/binomial IV also must not be directly compared with a PM-derived European Black–Scholes-equivalent IV without a common-model treatment.

The consolidated route decision is in [`options-study-feasibility.md`](options-study-feasibility.md).

## Tests

```sh
python3 -m unittest discover -s research/options -p 'test_*.py' -v
```
