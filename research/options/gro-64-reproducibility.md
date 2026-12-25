# GRO-64 reproducibility check

**Status:** PM-only outputs reproduced; empirical IV and listed comparison remain unavailable.

## Run record

- PM source archive: local `/work/work/spy_daily_history`, period 2026-08-03 through 2026-11-30.
- Source manifest and all five listed files passed byte-size and SHA-256 checks before processing.
- Code revision: `553a006337f4e6dc0f5bb3e7adf04e1dd161b71c` (`GRO-60 add local options study view prototype`).
- Regenerated to a fresh local directory under `spy_daily_history/reproduced_gro64/`; raw market rows and derived Parquet files remain local and are not committed or uploaded.
- All nine regenerated Parquet tables compare exactly, row-for-row and column-for-column, with the prior GRO-46–50 outputs.

## Reproduced evidence

- GRO-46: 924 usable PM price-point rows over 84 sessions; no historical PM bid/ask; no listed option rows.
- GRO-47: 924 observed strike rows and 84 session summaries. Raw strike prices are mostly non-monotone; the isotonic fit remains a sensitivity diagnostic only.
- GRO-48: 33,264 synthetic-call diagnostic rows across the 18 interpolation/tail scenarios. These are not traded calls or discounted risk-neutral prices.
- GRO-49: all 33,264 IV rows remain `withheld_missing_underlying_market_inputs`; zero candidate or qualified IV cells. Listed IV and common-model ΔIV remain unavailable.
- GRO-50: 1,008 curve-stress rows and 1,974 call-sensitivity rows across settlement-relative snapshots and strike windows; no historical PM book fields or supported IV cells.

## Source follow-up

Cboe's public Option Quotes sample was inspected for schema only. It contains a 60-minute example dated 2023-09-21 and a one-minute example dated 2022-02-02, so it is not matched to the 2026 PM sample and was not used in the calculations. The current Cboe product documentation describes one-minute option NBBO and sizes plus underlying ETF bid/ask. The order calculator showed **$24.00** for historical SPY, one date (2026-08-03), one-minute intervals, with open interest and optional calculations excluded. A linear estimate for 84 PM sessions is about **$2,016 before any adjustments**; this is not a full order quote. No order was placed. The exact multi-date total and rights for derived public display still need confirmation. See [Option Quotes](https://datashop.cboe.com/option-quote-intervals).

Pyth documents historical prices-at-timestamp access but requires an API key or short-lived access token. No aligned Pyth observations were supplied for this run. See [Pyth historical price endpoint](https://docs.pyth.network/api-reference/historical-prices/price).

An IEX-based one-minute bar library was considered as a free spot substitute and excluded: it is single-venue trade data, not consolidated NBBO, and its published terms limit use to academic/educational research and explicitly exclude pricing/valuation. It is therefore not an appropriate input for this IV calculation. See [HF Data Library terms](https://hfdatalibrary.com/pages/terms) and [IEX historical-data terms](https://www.iex.io/legal/hist-data-terms).

## Conclusion and reopening inputs

The current PM-only result is reproducible, but this run does not produce empirical IV. Reopen IV calculation only with a timestamp-aligned, rights-approved SPY spot (preferably Pyth historical spot or licensed Cboe ETF underlying quote), dated short-rate input, verified cash-distribution schedule, and a documented source-basis rule. The noisy price-only PM curves still require scenario-stability gates; new spot/carry inputs do not cure their lack of historical bid/ask or depth. A listed comparison additionally requires the matched 2026 SPY option-chain extract and the reviewed American-option/discrete-dividend bridge.

## Validation

- PM archive source checksums: 5/5 passed.
- Exact Parquet output comparisons: 9/9 passed.
- `python3 -m unittest discover -s research/options -p 'test_*.py' -v`: 27 tests passed.
- `python3 -m unittest discover -s research/options/dashboard-prototype -p 'test_dashboard_prototype.py' -v`: 2 tests passed.
- `git diff --check`: passed for the new note.

No market rows, options quotes, or purchased data are included in this document.
