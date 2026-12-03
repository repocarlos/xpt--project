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
