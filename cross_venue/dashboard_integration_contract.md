# Dashboard integration contract: Polymarket–Kalshi study tab

**Delivery status: integration contract only.** The only enabled repository is `xpt-project`, a research repository with no dashboard application or component framework. No UI implementation is claimed here. UI work also depends on the study handoff and shared dashboard evidence vocabulary (`GRO-42`, `GRO-57`).

## Study identity and claim boundary

Integrate this study as a typed domain payload within the dashboard's shared study envelope. Keep shared identity, coverage, provenance, evidence status, uncertainty, limitations, and reproducibility metadata separate from cross-venue-specific measures. Do not collapse the study into one score.

The tab must communicate three separate claim levels:

1. **Observed difference:** a signed and absolute midpoint gap for an eligible, synchronized, matched pair.
2. **Directional evidence:** a result from approved, resolved matched events, with event-level chronological holdout, uncertainty, and sample adequacy shown.
3. **Executable opportunity:** a later-stage assessment including executable bids/asks, fees, depth/size, settlement/basis risk, capacity, and a feasible execution path for the specific user segment/platform.

Midpoint and quote-side views are complementary. The first describes consensus price; the latter supports execution analysis. A gross quote-side margin must never be labeled an arbitrage or profit estimate.

## Suggested view structure

1. **Study status banner:** current gate, last update, coverage period, source attribution, and whether the view contains observed, synthetic, or no data.
2. **Pair universe table:** venue market IDs, normalized outcome, resolution sources, exact rule versions/expiry, match decision, mismatch notes, and source links. Do not show unmatched rows as direct price comparisons.
3. **Discrepancy table/heatmap:** signed gap (`p_polymarket_mid - p_kalshi_mid`) and absolute gap, selected time, quote basis, venue spreads, top-of-book sizes if comparable, timestamp skew, freshness state, and exclusions.
4. **Pair detail chart:** synchronized venue bid/ask bands and midpoint lines; show signed gap, time skew, staleness, and missing-side flags. Offer an accessible table fallback with caption, column headers, and row headers.
5. **Outcome panel:** Brier/calibration and persistence only after approved resolved observations exist. Include train/test event-group counts, periods, uncertainty, sensitivity, and sample status.
6. **Execution panel:** separate from midpoint analytics; show both quote-side directions before fees, then costs, depth, settlement risk, capacity, and eligibility for a named user segment. Hide any “opportunity” label unless all required evidence gates pass.

## Data and domain fields

Use the versioned records already defined in `schemas/candidate-pair.v1.schema.json`, `schemas/quote-observation.v1.schema.json`, and `schemas/dataset-manifest.v1.schema.json`. The view adapter should map normalized quote fields to:

| UI field | Source field / rule | Empty or unavailable state |
|---|---|---|
| Pair key and market links | `pair_id`, venue IDs, source references | “No verified matched pairs” |
| Rule and resolution context | versioned pair definition and reviewer evidence | “Settlement equivalence not reviewed” |
| Probability by venue | normalized bid, ask, and midpoint for common outcome | “Quote side unavailable”; never substitute zero |
| Signed / absolute gap | signed difference and its absolute value from `gaps.py` | “Not computable from incomplete quotes” |
| Spread and quote-side margins | venue bid/ask and gross crossing metrics | “Quote-side data unavailable”; gross margins remain pre-fee |
| Time and freshness | per-venue observation timestamps, skew, optional quote-age flags | “Staleness unassessed” unless an as-of time and threshold are supplied |
| Liquidity | displayed bid/ask size with units and venue context | “Depth unavailable”; do not imply sizes are comparable across venues |
| Directional result | event-level holdout summaries from `validation.py` | “No approved resolved-event sample” / “Insufficient independent events” |
| Source-use state | separate per-source rights for research, storage, derivation, sharing, display, commercial use | Block any restricted downstream view |
| Access state | venue/platform eligibility for the selected audience segment | “Eligibility not assessed”; never assume universal access or impossibility |

For table and chart data, preserve provenance, schema version, source/update time, quote basis, pair match status, sample counts, quality flags, and a link to the reproducible study output. Use labels and evidence-status keys from the dashboard's shared registry; do not introduce a competing global vocabulary in this adapter.

## Empty, synthetic, and blocked states

- **Current production state:** show that no verified pair or approved observed quote data is available. Keep the discrepancy ranking and empirical chart empty; explain the next gate without fabricating values.
- **Development fixture:** if used to test layout, label every row and chart “Synthetic demonstration only,” keep it outside production results, and make no external data requests.
- **Source gate unresolved:** do not display source-derived observations or derived outputs unless dashboard-display rights are approved. Internal analysis approval does not imply display approval.
- **Pair not matched:** exclude from ranked comparisons and show its review state separately.
- **Partial quote:** display available side(s) with an explicit missing-side label; do not calculate a midpoint unless both sides exist.
- **Stale quote:** show stale separately from wide spread and unknown freshness; only classify stale under a declared quote-age threshold.
- **Insufficient sample:** show counts and “insufficient” status rather than implying a null score means zero gap or neutral result.

## Accessibility, quality, and validation

Follow the shared chart/data-quality pattern: keep the study plot, accessible table, and quality metadata as distinct inputs. Missing values remain unavailable, never zero. Show source, update time, freshness assessment, coverage gaps, uncertainty, and stale/wide flags separately. The figure needs a text description; the table needs caption, column headers, and row headers.

When a dashboard repository becomes available, validate:

- empty/no-go view and a synthetic complete row;
- partial quote and missing source/time states;
- stale, wide-spread, and timestamp-skew states independently;
- matched versus unmatched pair behavior;
- evidence labels and sample adequacy;
- display-use gate and source attribution;
- accessible chart description and tabular fallback;
- no unintended external network requests from fixture mode.

## Dependencies and handoff

- Research outputs and evidence decision: [`study_handoff.md`](study_handoff.md) and [`study_assessment.md`](study_assessment.md).
- Matching and source restrictions: [`pair_equivalence_decision.md`](pair_equivalence_decision.md) and [`source_matrix.md`](source_matrix.md).
- Shared dashboard evidence vocabulary and handoff are tracked separately in `GRO-57`; this contract should consume its accepted labels.
- A dashboard application repository and a display-use approval are still required before implementation.

**Current decision:** keep the tab in the planned dashboard scope, but leave UI implementation blocked until the frontend repository is linked and upstream evidence/display gates are clear.
