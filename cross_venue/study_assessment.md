# Cross-venue discrepancy study assessment

**Evidence status:** fixture methods implemented; empirical work blocked at source-use and matched-pair gates.

## Current deliverables

- Pair discovery and equivalence gate: [candidate universe](candidate_universe.md), [matching protocol](matching_protocol.md), [pair review decision](pair_equivalence_decision.md), and empty [candidate registry](candidate_registry.csv).
- Source-use and storage conventions: [source matrix](source_matrix.md), [data contract](data_contract.md), and versioned schemas under `schemas/`.
- Quote pipeline: [normalizer](normalize.py) checks pair identity, rule version, common outcome, timestamp skew, provenance, and required source-use statuses; [gap metrics](gaps.py) report signed/absolute midpoint gaps, spreads, two quote-side margins, displayed-size context, and staleness flags.
- Outcome methods: [validation helpers](validation.py) support chronological event-group splits, persistence, calibration/Brier summaries with uncertainty, sensitivity checks, and guarded lead/lag diagnostics.
- Research handoff and chart: [study handoff](study_handoff.md) with a [synthetic-only quote-context figure](figures/synthetic_quote_context.png).

## Evidence ledger

| Claim level | Evidence in repository | Status |
|---|---|---|
| Verified comparable pair universe | No real market IDs or pair-level rule review; registry and checklist are empty | **Not established** |
| Observed price differences | Four hand-authored synthetic observations normalize into two synchronized fixture pairs | **Synthetic demonstration only** |
| Validated persistence/directional signal | Methods are implemented and tested; no eligible resolved real events | **No empirical evidence** |
| Executable opportunity/arbitrage | No approved real quotes, fees, historical depth, capacity, settlement-risk review, or segment-specific route | **Not evaluated** |

The signed and absolute gaps and midpoint and quote-side measures are complementary. The fixture pipeline shows how each is computed; it does not establish a real gap, a meaningful-gap threshold, or a trade.

## Gate assessment

1. **Source-use/data feasibility — blocked.** Existing workspace source audit records all venue and archive uses as unresolved/not approved; its provider and retention notes need current revalidation. No source collection was performed.
2. **Matched-pair equivalence — no-go on current evidence.** There is no candidate pair with IDs, exact resolution rules, timestamps, and reviewer sign-off. This says nothing about whether overlap exists in the venues.
3. **Gap existence — methods only.** Normalization and midpoint/executable-side calculations pass synthetic tests; no observed quote comparison exists.
4. **Directional evidence — methods only.** Event-group chronological splitting and uncertainty/sample guards are tested; no resolved real event sample exists.
5. **Executability — not evaluated.** Requires approved quote/depth history, fees, settlement/basis analysis, capacity, and a user-segment-specific access path.

## Disposition and reopening order

**Revise / hold.** Keep the research objective, but do not report a market ranking, directional finding, or arbitrage signal until the upstream gates pass. First approve the intended uses for each source; then enumerate candidates from approved metadata and review an exact matched pair. After that, audit usable history and begin only authorized prospective collection, run empirical gap and event-level outcome tests, and assess execution costs and user access last.

The dashboard is a separate integration task: this repository contains no dashboard application. Use the [integration contract](dashboard_integration_contract.md) when an application repository and display-use approval are available.

## Reproducibility

From the repository root:

```sh
python3 -m unittest discover -s tests -v
python3 -m cross_venue.render_synthetic_handoff_chart
```

The automated suite contains 20 tests covering schemas, normalization, quote-quality flags, gap calculations, source-use guards, event grouping, uncertainty/sample statuses, persistence, sensitivity, and lead/lag withholding.
