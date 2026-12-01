# Cross-venue contract matching protocol

## Purpose

This protocol decides whether two contracts represent the same economic outcome before any price comparison. Similar headlines are only discovery hints; they do not establish equivalence.

## Required pair record

Use one row in `candidate_registry.csv` for each proposed pair. Preserve source identifiers and exact rule versions when available. Do not fill unknown fields from assumptions.

| Field group | Required comparison |
|---|---|
| Event and outcome | Same underlying event, threshold, direction, and binary outcome orientation |
| Resolution | Named source/oracle, source hierarchy, fallback rules, and dispute process |
| Time | Observation instant/window, timezone, cutoff, and treatment of delayed or revised data |
| Payoff | Threshold value, strict/inclusive boundary, units, ranges, and normalization to a common binary payoff |
| Edge cases | Cancellation, void, missing data, market suspension, and settlement correction behavior |
| Versioning | Rule text/version and effective dates for both contracts |
| Data coverage | History range, granularity, observed sample status, resolution availability, and timestamp quality |
| Access and use | User-segment/venue eligibility kept separate from contract matching; collection, storage, derivation, sharing, and display rights recorded separately |

## Classification

- **matched** — every required settlement field is supported by source evidence and no material difference changes the payoff. This is not a statement about data-use permission.
- **conditional** — no known contradiction, but one or more material fields, rule versions, coverage facts, or reviewer checks are missing.
- **excluded** — a documented difference changes the outcome, or an applicable source-use gate prevents the proposed data activity.

Unknown is never equivalent to matched. Keep excluded and conditional candidates out of the clean quote comparison set. If a source-use gate blocks collection or display, preserve the candidate only as metadata already permitted in the workspace; do not fetch or archive additional source data.

## Pilot selection

After matching, select a narrow pilot using documented liquidity and synchronized-history criteria. State the coverage window, available resolution outcomes, and any missing quote sides. An empty verified set is a valid no-go result and must not be generalized to the full universe of venue markets.

## Review record

Each matched classification needs a reviewer, review date, source links or permitted evidence references, and both rule versions. Re-run the check when a venue changes the contract rules or the research audience/data uses change.
