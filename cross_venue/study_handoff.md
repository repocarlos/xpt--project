# Polymarket–Kalshi discrepancy study handoff

**Decision: revise / hold at the evidence gate.** The analysis pipeline and reporting contract are ready for approved inputs, but there is no verified real-market pair or authorized source sample in this repository. This is not evidence that comparable markets or opportunities do not exist.

## Purpose and claim levels

The study asks whether the venues price the same outcome differently, whether the gap persists or carries directional information, and whether any observed gap can become a validated executable opportunity. Keep three claims separate:

1. **Observed difference:** synchronized, normalized midpoint and quote-side differences for a verified matched contract. The current repository has zero observed pairs.
2. **Validated directional evidence:** out-of-sample persistence, calibration, or lead/lag results on approved, resolved matched events with event-level splits and uncertainty. No empirical result is available.
3. **Executable opportunity:** a quote-side gap that survives fees, depth/size, settlement/basis risk, capacity, and an execution path for a defined user segment. Nothing here validates an opportunity.

Signed and absolute gaps answer different questions; midpoint and executable-side comparisons also serve different purposes. Keep them side by side when the underlying data supports them.

## Pair universe and settlement rules

| Item | Current evidence |
|---|---|
| Verified Polymarket–Kalshi pairs | 0 |
| Candidate cohorts | Macro, crypto, and weather are discovery suggestions only; none is verified |
| Resolution sources, exact rules, thresholds, and expiry | No pair-level evidence recorded |
| Pair decision | **No-go** until source-use and pair-equivalence review pass |

The candidate registry and equivalence checklist are intentionally empty. Require identical or demonstrably equivalent resolution source, timestamp/expiry, payoff rule, threshold inclusivity, and outcome orientation before comparing prices. See [pilot decision](pilot_decision.md), [matching protocol](matching_protocol.md), and [pair equivalence decision](pair_equivalence_decision.md).

## Proposed analytics and visualizations

| Analytic / visual | Purpose | Required evidence and method |
|---|---|---|
| Matched-pair universe table | Show which contracts truly share an outcome and why | Venue IDs, versioned rules, resolution sources, expiry, payoff, match reviewer and mismatch reasons |
| Signed + absolute discrepancy ranking and sector heatmap | Show direction and magnitude of disagreement while exposing quote quality | Normalize to one target outcome; signed `Polymarket midpoint − Kalshi midpoint`; absolute value for magnitude; show spreads, top-of-book size, skew, staleness and exclusions alongside rank |
| Quote-context time series | Show whether gaps persist or revert | Synchronized bid/ask and midpoint observations; explicit time zone, skew and staleness threshold; quote-source provenance |
| Executable-side comparison | Check whether a displayed gap is crossable at the quote | Compare both buy/sell directions using bids and asks; then include fees, size/depth, settlement risk, capacity and user-specific access before calling anything executable |
| Lead/lag diagnostics | Explore which venue tends to move first | Sufficient high-frequency history, synchronized timestamps, liquidity/depth controls and sensitivity checks; treat as exploratory because venue liquidity and attention differ |
| Outcome calibration / Brier comparison | Test whether disagreement or one venue's prices contain directional information | Matched resolved events, event-level chronological holdout, independent event-group counts, uncertainty intervals and a training-prior baseline |

The current chart is only a format demonstration from hand-authored fixtures:

![Synthetic quote-context chart](figures/synthetic_quote_context.png)

Regenerate with `python3 -m cross_venue.render_synthetic_handoff_chart`. It is explicitly **not venue data**. Staleness is unassessed; sizes are illustrative; no fee, depth, or eligibility conclusion follows from it.

## Data, normalization, and reproducibility

The implementation is fixture-safe and does not make network requests. It expects versioned pair definitions and provenance, normalizes the same binary outcome (complementing probabilities and swapping bid/ask sides when needed), pairs observations within an explicit maximum timestamp skew, records exclusions and quality flags, and requires approval for internal research, raw storage, derivation, and team sharing before observed rows enter shared analysis. Dashboard display is a separate use approval.

Midpoint metrics include signed and absolute gap, venue spreads, quote ages when supplied, visible top-of-book size when complete, and both gross crossing directions. Gross margins are pre-fee diagnostics, not opportunities. There is no validated liquidity-weighting composite or meaningful-gap null threshold; avoid inventing either.

Outcome methods keep correlated contracts from one event in the same chronological partition, report independent event-group counts and uncertainty, include a prior baseline, and label fixture outputs as synthetic-only. Lead/lag diagnostics withhold conclusions when the sample or liquidity controls are insufficient. Sensitivity analysis varies synchronization skew and quality exclusions.

Useful implementation references: [data contract](data_contract.md), [normalizer](normalize.py), [gap metrics](gaps.py), [validation methods](validation.py), [source matrix](source_matrix.md), and [history coverage](history_coverage.md). The source/retention audit was copied from workspace evidence last reviewed 2026-11-18 and was not revalidated for this handoff; recheck current provider terms, routes, retention, and eligibility before collection.

## Feasibility and evidence gates

| Gate | Current state | To proceed |
|---|---|---|
| Source-use and data feasibility | **Blocked** | Confirm current rights separately for internal research, raw storage, derived analysis, team sharing, dashboard display, and any commercial use; confirm approved sample and retention |
| Matched-market equivalence | **Not assessed on a real pair** | Enumerate candidates from approved metadata; review exact rules, source, expiry, threshold, and edge cases; mark at least one pair matched |
| Gap existence / quote quality | **Methods tested only on synthetic fixtures** | Capture approved synchronized bid/ask and size; assess staleness and whether quote-side margins survive fees |
| Directional signal | **No empirical evidence** | Build enough resolved, independent event groups; run chronological event-level holdout and sensitivity checks |
| Executability | **Not evaluated** | Validate actual depth, fees, settlement/basis risk, capacity, and access route for each relevant user segment/platform |

Polymarket history retention, archive coverage, and vendor availability cited in older workspace material are not current-verified facts. Historical candles cannot reconstruct historical executable depth; high-frequency data may need prospective recording once its intended use is approved. Cross-venue access is segment- and platform-dependent, so assess it for the specific user and venue rather than assuming universal access or impossibility.

## Research and implementation sequence

1. Approve source uses and identify a permitted sample; confirm current terms and retention.
2. Build the candidate universe from approved metadata and pass the pair-level equivalence review. Stop if no clean pair exists.
3. Audit available history and start prospective capture at an approved cadence if intraday views or lead/lag are still in scope.
4. Normalize synchronized quotes and report signed/absolute midpoint gaps, spreads, quote quality, exclusions, and both gross executable-side directions.
5. Test persistence and lead/lag with liquidity controls; validate directional claims on resolved events using chronological event-level holdout and uncertainty.
6. Only after earlier gates pass, assess fee-adjusted execution, depth, size, capacity, settlement risks, and user-specific access.
7. Integrate the study card into the dashboard once an application repository and display-use approval are available.

## Open decisions

- Which source and intended-use approvals unlock a permitted real sample?
- Which verified pair and pilot sector are feasible after metadata review?
- What capture cadence and retention are authorized and sufficient for the chosen analyses?
- Is a licensed historical archive needed, and do its license and coverage fit the intended uses?
- Which user segment/platform should an eventual access feasibility view describe?
- Which dashboard application repository owns the eventual UI integration?

## Reproduction and current disposition

Run `python3 -m unittest discover -s tests -v` from the repository root. Synthetic fixtures exercise normalization, quote-quality handling, gap metrics, and validation guards; they are not evidence about either venue. Current implementation has no live collection and makes no empirical discrepancy, calibration, lead/lag, or arbitrage claim.

**Disposition:** keep the research direction; revise the timeline around source-use approval and matched-pair feasibility. Do not present a real-market discrepancy ranking or executable opportunity until those gates and later evidence requirements pass.
