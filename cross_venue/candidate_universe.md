# Candidate universe and selection rules

**Disposition: no verified contract pairs enumerated.** This note defines the search universe and selection rule without making new venue requests. The current source matrix has no approved collection/sample path, and the repository contains no permitted venue IDs or rule snapshots. The sector rows below are discovery cohorts from the brainstorm, not candidate pairs or evidence that a contract currently exists.

## Discovery cohorts

| Cohort | Candidate contract shape | Why screen it | Pair status now |
|---|---|---|---|
| Macro | Same scheduled release or threshold (for example, an inflation print or policy decision) with the same observation window and binary cutoff | Potentially repeatable resolved events; settlement source and timestamp rules must be compared exactly | Not enumerated; no pair metadata available |
| Crypto | Same asset, threshold, observation instant, timezone, and strict/inclusive boundary | Potentially liquid and precise binary payoff; oracle/source and cutoff differences are material | Not enumerated; no pair metadata available |
| Weather | Same station, measured variable, local-day window, threshold/bin, and official observation source | Candidate for multi-family research tie-in; station and daily aggregation rules often differ | Not enumerated; no pair metadata available |

These cohorts are a search order only. The team has not selected a named pilot or approved a source for an enumeration request.

## Candidate registry requirements

When an approved sample becomes available, add one row per proposed pair to `candidate_registry.csv`. Capture both venue IDs, event/outcome text, payoff form, resolution source, observation window/timezone, cutoff, rule versions, history range/granularity, liquidity evidence, user-segment access, independent source-use statuses, review evidence, and classification.

Do not use titles alone to pair contracts. Leave unknown fields blank and mark the pair `conditional`; mark a documented payoff/source mismatch `excluded`. Only a pair marked `matched` after review can enter the clean quote set, and matching does not itself authorize collection or sharing.

## Selection rule

Rank only candidates that pass all prior gates:

1. **Source-use gate:** the intended discovery and subsequent research/storage/display activities are permitted for both venues.
2. **Settlement match:** resolution source, time window, timezone, threshold/payoff, and edge cases are equivalent.
3. **Data feasibility:** both sides have sufficient timestamped history, settled outcomes, and a documented coverage window.
4. **Quote quality:** two-sided quotes and liquidity evidence are available at a synchronized cadence appropriate to the question.
5. **Access feasibility:** note which user segments can access each venue; do not assume universal access or infer it from the contract match.

Only after these gates should liquidity and event-count criteria rank a pilot. Do not rank a pair when any of the first three gates is unresolved.

## Current result

The verified candidate set is empty. This is an evidence-limited no-go, not a claim that the venues have no comparable markets. Reopen after GRO-75 records current source-use decisions and a permitted sample supplies contract IDs and rule text.
