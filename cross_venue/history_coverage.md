# Cross-venue history coverage audit

**Decision: no pilot selected; pair-level coverage is not measured.** There is no verified matched pair in the current registry and no source has an approved collection/sample path for this project. The facts below are claims transcribed from the XPT data-collection plan (source review dates recorded there, primarily 2026-11-18); they are not a fresh provider check or observed sample. Recheck before relying on them.

## Documented source coverage

| Source | History/retention described in workspace docs | What remains unknown | Evidence class |
|---|---|---|---|
| Polymarket Data API | 1-minute history retained at least 7 days; 5-minute at least 60 days; 30-minute at least 90 days; 3h/12h permanent. Explicit ranges are limited per request in the referenced plan. | Exact pilot-market availability, missing intervals, timestamp semantics, resolution history, and the current retention behavior. Candles do not supply historical executable depth. | Documented claim; not revalidated or sampled |
| Kalshi direct API | Live and settled-market routes are separate; the plan says settled data must be queried through historical endpoints. | Exact historical horizon for the proposed pair, returned rule versions/resolutions, matching candle granularity, and historical book/depth coverage. | Documented behavior; pilot coverage unverified |
| Oddpool | Plan describes 6-hour OHLCV and history beginning 2026-03-21; historical book endpoints are documented but archive start is not. | Current access/subscription, exact pair identifiers, fine-grained synchronized history, and book archive start. | Dated plan/vendor documentation; not sampled |
| Kalshi Eye | Plan reports daily Parquet and a recording start of 2026-10-12. | Current availability, exact pair coverage, gaps, synchronization, license, and whether daily cadence fits analysis. | Dated plan/vendor claim; not sampled |
| PolymarketData | Vendor claims 1-minute price and full-depth history from August 2025. | Exact pair coverage, sample integrity, resolution fields, synchronization, license, and cost. | Vendor claim only; not sampled |
| Predexon | Public docs were reported to advertise Kalshi market data and order-book tick history. | Exact market/date coverage, sample quality, alignment, price, and rights from vendor/upstream source. | Vendor documentation claim; not sampled |

## Coverage gates

Before naming a pilot, verify from a permitted sample:

1. Both exact market IDs and settlement versions are present.
2. Quote/event timestamps use known time zones and can be synchronized under a predeclared skew threshold.
3. The history window includes enough resolved, independent events for the intended outcome test.
4. Missing intervals, one-sided books, stale quotes, and resolution gaps are counted.
5. The actual source permissions cover the specific sample, archive, derivation, team sharing, and planned audience.

Separate each source statement as **documented**, **vendor claimed**, **observed in permitted sample**, or **unknown**. A generic endpoint description is not proof that a given pair has coverage.

## Prospective capture and storage

Intraday history may decay before a later analysis, especially the finer Polymarket buckets above. The shared plan's proposed capture cadence is not a source-specific approval or recorder configuration. No cadence, start date, retention duration, or size budget is chosen for this leg. Do not start capture until GRO-75 and GRO-76 are resolved and a specific source/pair is approved.

Historical candles support price-context analysis only. They do not reconstruct historical bid/ask size; execution or capacity claims need permitted trade/book data or future recording at a cadence justified by a tested strategy.

## Current pilot decision

There is no clean pair to audit, so synchronization, sample counts, event outcomes, and liquidity coverage are **not measured**. The current feasibility result is **no-go pending source approval and a permitted sample**, not a finding that the venues lack overlap. Reopen after a pair is matched, then assess coverage pair by pair.
