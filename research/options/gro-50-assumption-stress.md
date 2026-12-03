# GRO-50: Daily SPY price-slice assumption stress

## Purpose and evidence class

This is a descriptive stress of the historical Polymarket SPY daily terminal
close-above price series. It uses only observed CLOB YES-price points. It does
not create historical order books, liquidity measures, risk-neutral
probabilities, listed-option IV, or a tradable gap. The PM data-use basis is
recorded as the user's educational-use representation and is not an
independent rights determination.

## Reproduction

Run `research/options/stress_daily_spy_assumptions.py` against the local GRO-46
panel and source `history_points.csv`. The script selects the most recent
point at or before targets 29, 24, 19, and 15 minutes before each contract's
settlement, requiring age no greater than 120 seconds. The settlement-relative
schedule handles Nov. 27, 2026's early close. It stresses all 11 strikes and
centered 9- and 7-strike ordinal windows. These are not ATM windows because
there is no aligned spot input. Each slice is run through the GRO-47 raw and
monotone-fit diagnostics and the GRO-48 18 interpolation/tail cases.

Empirical Parquet outputs are in local working storage at
`/work/work/spy_daily_history/derived/gro50/`; they are not in Git or XPT
Files. The manifest there records input/output hashes.

## Findings

* The 84-session panel has a usable full selected strike window in 80/84
  sessions at T-29 minutes and 83/84 sessions at T-24, T-19, and T-15 minutes.
  Median maximum selected point age is about 45–46 seconds where reported.
* For the full 11-strike ladder, raw curves are nonincreasing in only 2/84
  sessions at T-29, 0/84 at T-24, 0/84 at T-19, and 1/84 at T-15. Median raw
  upward steps range from 3 to 4 per session across these targets.
* Full-ladder isotonic fit median absolute adjustments range from about 0.0049
  to 0.0115 PM price units across targets. Maximum single adjustments reach
  about 0.394. A monotone fit is therefore a large and visible transformation
  in some cells, not a small quote correction.
* Under the GRO-48 interpolation and tail assumptions, full-ladder raw-curve
  synthetic-call integral ranges have median widths of about 1.61–2.46
  underlying USD/share-equivalent units, depending on target; the maximum is
  about 6.23. The fitted-curve median widths are about 1.35–1.82, with maxima
  near 5.57. These are sensitivity widths for an integral of nominal PM prices,
  not option price uncertainty or a confidence interval.
* Narrower strike windows do not resolve the main problem: their curves also
  show frequent monotonicity violations and have less tail/strike coverage.
* No spot, forward, rates, or dividend input was acquired with matching
  timestamps and approved provenance. Consequently no BS-equivalent IV cell
  is released. There is no Cboe SPY chain in the sample, so listed IV and
  delta-IV are unavailable.
* Historical bid, ask, depth, and size remain absent at all target times. No
  executable-price or liquidity conclusion is supported.

## Handoff / remaining gates

This sample supports a price-history quality and assumption-sensitivity
display only. It does not yet support a PM-derived IV visualization. To
continue toward that output, acquire permitted, timestamp-aligned Pyth SPY
spot/carry inputs for every sample date; then independently review whether the
PM integral is suitable for the stated BS-equivalent transformation. A listed
comparison additionally requires an order-specific Cboe SPY same-expiry chain,
confirmed price and storage/derived-display terms, timestamp/reference
alignment, and an approved American-exercise/dividend-aware common-model
method. Historical executable-gap claims would also need historical quote
depth on both venues.

## Validation

The stress selector tests assert as-of-only selection, stale/missing-point
withholding, early-close timestamp alignment, and the ordinal (not moneyness)
strike-window definition. The full options test suite and `git diff --check`
are run with the task implementation.
