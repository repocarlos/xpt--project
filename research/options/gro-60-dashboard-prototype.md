# GRO-60: Options study dashboard prototype

## Decision

The initial options view shows raw daily SPY terminal-threshold price points
and data-quality context. PM-derived IV, listed SPY IV, and delta-IV are
separate states and remain unavailable unless their required status/provenance
fields are present. No unmatched daily expiries are combined into a term
surface. There are no trading labels or recommendations.

## Implemented

`dashboard-prototype/index.html` is a self-contained, local-only page. A reader
can select a CSV export of the GRO-46 panel, pick one expiry, inspect raw
strike/YES-price points, contract rules/source, snapshot time, coverage,
monotonicity warnings, point age, and an accessible table. Missing and stale
rows remain visible. It contains a labeled synthetic example so empty, partial,
stale, and model-mismatch states can be reviewed without embedding the actual
PM sample. The page makes no network requests and stores no uploaded file.

Model values are gated independently: PM-IV requires an explicit qualified
status; listed IV requires available data, approved display rights, and
reviewed model status; a delta requires an explicit common-model availability
flag. A listed IV value alone cannot create a difference.

## Plan deviation and scope

The connected repository contains research scripts and documentation but no
dashboard application, frontend dependencies, or build setup. GRO-57 and
GRO-50 are still in Review, and the plan's integration gate has not cleared.
Following the user's instruction to keep moving, this task delivers a
portable prototype rather than integrating into a deployed dashboard. It is
not a production route or a substitute for GRO-57 acceptance. The GRO-46
empirical panel and any Cboe data are not bundled in the prototype.

The user's PM educational-use statement remains recorded as a representation,
not an independent rights determination. Cboe coverage, configured price, and
specific retention/derived-display rights remain unresolved. The prototype
therefore ships no actual market observations by default.

## Validation

Two headless-browser tests cover a labeled synthetic partial/stale slice, an
accessible scatter/table, PM and listed IV availability, unresolved display
rights, and suppression of delta-IV when model compatibility is false. Both
also confirm that the page makes no external network requests. Run with:

```sh
python3 -m unittest discover -s research/options/dashboard-prototype -p 'test_dashboard_prototype.py' -v
```

Actual dashboard integration remains blocked on access to the application
repository, upstream GRO-50/GRO-57 review, and accepted display rights/data
contracts.
