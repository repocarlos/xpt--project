# Daily SPY input panel (GRO-46)

`build_daily_spy_panel.py` joins the checksummed Polymarket daily SPY close-above contract, event, and selected price-point files into a typed Parquet input panel. It reads local files only; it does not call Polymarket or Cboe APIs and does not calculate digital probabilities, calls, or implied volatility.

```sh
python3 research/options/build_daily_spy_panel.py \
  /path/to/spy_daily_history \
  /path/to/local/working-copy/gro46-panel
```

The source directory must contain `manifest.json`, `contracts.csv`, `events.csv`, and `snapshots.csv`. Every file listed in the source manifest is checked by size and SHA-256 before joining. Duplicate contract/event keys, missing event metadata, or unexpected PM historical-book availability stop the build instead of silently producing a misleading panel.

## Panel fields

The Parquet panel is versioned (`panel_schema_version=1.0.0`) and keeps these groups distinct:

* **PM observation:** event/market/token identifiers, rule text, resolution source, threshold, binary payout, session date, expiry date, requested local/UTC snapshot, observed UTC/New York time, point age, sampled YES price, retrieval time, and quality flags.
* **Liquidity limits:** cumulative volume is labelled as aggregate only. Historical PM bid, ask, depth, and size are explicit nulls with availability flags set to false; no quote is inferred from price history.
* **Listed-options candidate:** same-date SPY expiry, American exercise, and physical settlement are recorded as candidate contract characteristics. No Cboe quote, size, IV, spot, forward, rate, or dividend input is present until an authorized chain is acquired; unavailable observations carry a reason.
* **Rights and lineage:** the source manifest's stated PM-use basis, a note that it is not an independent legal determination, per-file input hashes, output hashes, and a local-working-copy storage status.

The generated Parquet, summary, and manifest belong in local working storage, not in Git or XPT Files. They are not the canonical durable archive. Keep the matched listed-options comparison unavailable until order-specific coverage, cost, usage rights, reference alignment, and a compatible American/dividend-aware method are confirmed.

The focused tests use synthetic inputs only:

```sh
python3 -m unittest discover -s research/options -p 'test_*.py' -v
```

## Daily PM curve diagnostics (GRO-47)

`derive_daily_spy_curves.py` reads the local GRO-46 Parquet panel and writes a
row-level curve file, one per-session diagnostics file, and a manifest to local
working storage. It does not fetch market data. Only same-day SPY binary
contracts whose rules verify the strict terminal regular-session close-above
payoff can enter a curve. Hit/touch contracts, stale or missing price points,
and rule mismatches remain visible as unsupported rows.

The row-level output retains the source identifiers, exact rule, strike,
expiry, target and actual timestamp, age, and raw historical YES price. The
per-session summary reports strike coverage/gaps, missingness, adjacent raw
price increases, and the size of any adjustment from a decreasing isotonic fit.
That fit is a sensitivity diagnostic only, restricted to observed supported
strikes; it is neither a quote band nor a risk-neutral probability. The
pipeline never infers bid/ask, depth, or snapshot liquidity from the price
series or cumulative volume.

```sh
python3 research/options/derive_daily_spy_curves.py \
  /path/to/local/working-copy/gro46-panel/daily_spy_pm_options_input_panel.parquet \
  /path/to/local/working-copy/gro47-curves
```

Empirical outputs must stay out of Git and XPT Files unless the source-use
scope is separately confirmed for that destination. Tests use synthetic rows.

## PM-price-implied synthetic calls (GRO-48)

`reconstruct_daily_spy_pm_calls.py` reads the local GRO-47 diagnostics and
creates a separate synthetic-call sensitivity grid for observed strikes only.
It integrates raw PM YES price points and the monotone-fit sensitivity
separately, using piecewise-linear, left-step, and right-step interpolation.
For the unobserved upper tail it reports two caps (one or two median observed
strike gaps), three endpoint assumptions (zero, half of the last observed
price, or flat), then imposes zero beyond the declared cap. It does not
extrapolate below the minimum observed strike; a session is suppressed if any
input row is ineligible/unsupported, if strikes duplicate, or if there are too
few supported strikes. Each session/strike/curve-source group also reports the
minimum and maximum across its 18 interpolation/tail combinations and their
range, so readers can see how those assumptions move the integral.

The displayed integral assumes a $1 cash payout and treats nominal PM YES
prices as a digital-state-price proxy **only for sensitivity analysis**. No
discount adjustment is applied, because PM prices are not established as
discounted risk-neutral state prices. Results are PM-price-implied
synthetic-call diagnostics, not traded options or risk-neutral call values,
and are never eligible for IV inversion or an executable-gap claim. The
summary also records how far apart the selected historical observations were
in time; a shared target timestamp does not make asynchronous sampled prices
an executable order book. Each synthetic-call row also carries the requested
snapshot timestamp and contract settlement timestamp so a later Black–Scholes
transformation can calculate its exact remaining time to expiry.

```sh
python3 research/options/reconstruct_daily_spy_pm_calls.py \
  /path/to/local/working-copy/gro47/daily_spy_pm_curve_diagnostics.parquet \
  /path/to/local/working-copy/gro48-calls
```

Both Parquet outputs and their manifest stay in local working storage; they
are not committed or uploaded.

## PM-price-implied BS-equivalent IV gate (GRO-49)

`derive_daily_pm_bs_equivalent_iv.py` implements a European spot-Black–Scholes
inverter for the synthetic-call scenarios. It requires one per-session input
row with spot timestamp/price, continuous risk-free rate and dividend yield,
source labels, and `rights_status=approved`. Spot must explicitly reference
the Pyth SPY underlying and fall within 60 seconds of the PM snapshot target.
Time to settlement is computed from the contract's exact snapshot and terminal
settlement timestamps using ACT/365F, so early closes use their actual close
time.

An IV cell is only released when its full 18-scenario interpolation/tail
family inverts, the curve is nonincreasing, the call grid is decreasing and
convex, at least five strikes are present, and the IV sensitivity width is at
most 0.05 decimal volatility (5 volatility points). Failed cells are withheld;
candidate inversions remain diagnostic. The daily PM history has no underlying
spot/carry input, so the Aug–Nov run produces withheld cells. Listed SPY IV and
a direct IV difference remain unavailable until an authorized same-expiry
chain and a validated American/dividend-aware common-model conversion exist.

```sh
python3 research/options/derive_daily_pm_bs_equivalent_iv.py \
  /path/to/local/working-copy/gro48/daily_spy_pm_synthetic_calls.parquet \
  /path/to/local/working-copy/gro49-iv
```

Pass `--market-inputs` only with a permitted CSV/Parquet containing the
required underlying input fields. Omitting it explicitly writes withheld
status rows; it does not invent a spot or carry series.

## Daily assumption stress and handoff (GRO-50)

`stress_daily_spy_assumptions.py` reselects observed historical CLOB YES-price
points from the existing local history at 29, 24, 19, and 15 minutes before
each contract's settlement timestamp. For a regular 16:00 ET close, those are
15:31, 15:36, 15:41, and 15:45 ET. Deriving targets from each settlement also
handles early-close sessions such as Nov 27, 2026. For each target it takes
the latest point at or before the target, with a 120-second freshness ceiling;
it never interpolates a market price or uses a future point. Each snapshot is
tested on all 11 listed strikes and centered
ordinal windows of 9 and 7 strikes. The narrower windows are not called
ATM/moneyness windows because an aligned spot input is unavailable.

Each selected slice is passed through the same raw and decreasing-isotonic
diagnostics as GRO-47 and the 18 interpolation/upper-tail combinations from
GRO-48. Results report price-curve violations, fit adjustments, point ages,
strike coverage, and the range of synthetic-call integrals across those
assumptions. The listed-option IV comparison, IV sensitivity to forward/rates/
dividends, and any executable gap remain withheld: no authorized aligned SPY
spot/rate/dividend sample or Cboe option chain is present. The stress tool does
not invent such inputs. The user-reported educational-use basis is recorded as
a representation, not as an independent rights determination. No historical
PM books, sizes, or liquidity are inferred from these price points.

```sh
python3 research/options/stress_daily_spy_assumptions.py \
  /path/to/local/working-copy/gro46-panel/daily_spy_pm_options_input_panel.parquet \
  /path/to/local/spy_daily_history/history_points.csv \
  /path/to/local/working-copy/gro50-stress
```

Both Parquet outputs and their checksum manifest stay in local working
storage; they are not committed or uploaded. The focused checks use synthetic
fixtures, followed by the full options suite:

```sh
python3 -m unittest discover -s research/options -p 'test_*.py' -v
```

## Dashboard handoff prototype (GRO-60)

The connected repository contains research code but no dashboard application
or frontend build system. `dashboard-prototype/index.html` is therefore a
portable, local-only view prototype, not an integration into a deployed app.
Open the file in a browser and select a CSV export of the GRO-46 input panel.
It draws only observed PM price points, provides a dated slice selector and
accessible table, and shows separate PM-IV/listed-IV/common-model status
cards. Missing/stale rows remain visible; the page does not fetch data or
embed the empirical PM sample. Its built-in example is synthetic and labeled.

The prototype only shows model-gated PM IV, listed IV with explicit approved
display rights and reviewed model status, and a common-model delta when the
corresponding explicit status fields are present. A listed IV number by itself
does not enable delta-IV. Actual integration remains pending
the dashboard app repository, upstream GRO-50/GRO-57 acceptance, and verified
data/display rights. Run the focused browser checks with:

```sh
python3 -m unittest discover -s research/options/dashboard-prototype -p 'test_dashboard_prototype.py' -v
```
