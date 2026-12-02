# Cross-venue source and use matrix

**Review status:** evidence audit only. The source and retention statements below are copied from the XPT [prediction-market data collection plan](/docs/research/data-collection-plan), last reviewed there on 2026-11-18. They were not revalidated against current provider terms or a permitted data sample on 2026-12-01. Recheck terms, routes, retention, and eligibility before any future use.

**Collection state: disabled.** No venue source is approved in the current workspace record for the shared study's collection, storage, derivation, team sharing, or dashboard display. This records a project gate, not a legal opinion. Endpoint availability and provider marketing claims do not establish permission or measured coverage.

## Source inventory

| Source | Access/route recorded in the plan | Coverage and retention evidence | Intended-use status in this project | Evidence needed to reopen |
|---|---|---|---|---|
| Kalshi direct API | The plan records a selected Trade API v2 base and public market-data documentation. Route parity and the selected host were still to be checked on a permitted request. | Separate historical endpoints are needed for settled markets. Exact pilot history, event IDs, synchronized depth, and resolution coverage are not established. | Internal research, raw storage, derived analysis, team sharing, dashboard display, and commercial use: **unresolved/not approved** pending source-specific confirmation. | Current written terms or authorization for each intended use; permitted pilot metadata/sample; settled-history and quote coverage; named source reviewer. |
| Polymarket CLOB / Data API / Gamma | The plan records CLOB for books/trades, Gamma for discovery, and Data API v2 for bucketed history. | Plan-documented history retention: 1m at least 7 days, 5m at least 60 days, 30m at least 90 days, and 3h/12h permanent. These values are not rechecked here; historical prices do not reconstruct past executable depth. | Internal research, raw storage, derived analysis, team sharing, dashboard display, and commercial use: **unresolved/not approved** pending project/use classification and confirmation. | Current terms/use classification; permitted sample with exact pair identifiers and resolution data; rechecked retention and history limits; named source reviewer. |
| Oddpool | Cross-venue normalizer described in the plan; access was reported as constrained. | Plan says OHLCV is 6-hour cadence and history starts 2026-03-21; depth-history start was undocumented. | All shared project uses: **unresolved/not approved**. Subscription/access and upstream rights require recheck. | Current account/access state, sample for exact pilot IDs, coverage and timestamp audit, and written rights for intended uses. |
| PolymarketData | Archive vendor candidate listed in the plan. | Vendor claims 1-minute prices and full-depth history from August 2025; no sample was verified in the plan. | All shared project uses: **unresolved/not approved**. Vendor claims do not establish upstream or downstream rights. | Permitted sample, exact coverage/quality audit, written license for storage/derivation/sharing/display, and upstream rights confirmation. |
| Kalshi Eye | Archive vendor candidate listed in the plan. | Plan reports daily Parquet for both venues and a recording start of 2026-10-12; coverage and current availability are not revalidated here. | All shared project uses: **unresolved/not approved**. | Current access, sample for exact pilot IDs, coverage/quality audit, and written license for the intended uses. |
| Predexon | Candidate Kalshi archive route listed in the plan. | Public documentation was said to advertise market/order-book tick history; exact pilot coverage and sample quality were unverified. | All shared project uses: **unresolved/not approved**. | Permitted sample for exact IDs, date/granularity/gap audit, pricing, and written rights from the vendor and upstream source. |

## Intended-use ledger

| Use | Current disposition | Reopening evidence |
|---|---|---|
| Internal research on newly collected data | **Unresolved; do not collect** | Source-specific terms or written authorization covering this research use. |
| Raw storage / archive | **Unresolved; do not persist** | Permission for retention and archive location; approved durable-storage owner and retention policy. |
| Derived analytics | **Unresolved; do not publish derived results** | Confirmation that transformations, analysis, and derived-output use are covered. |
| Team sharing | **Unresolved; do not share source records** | Permission for access by the project team and any vendor restrictions. |
| Dashboard display | **Unresolved; do not display source-derived market outputs** | Permission for the intended retail audience, display mode, and attribution requirements. |
| Commercial use | **Unresolved; no commercial-use approval recorded** | Explicit source/vendor terms or written authorization covering commercial use. |

## Access and eligibility

Trading eligibility is a separate, per-user and per-platform feasibility question. The brainstorm records separate Polymarket US/international platforms and Kalshi US/eligible-international access; this matrix does not determine an individual's eligibility or the current rules. Recheck current venue access for a defined user segment only after a pair is matched. Access eligibility does not change settlement equivalence or data-use permission.

## Decision

Treat both venue sources and all named archives as **not approved for new collection or shared display in this project** until the evidence above is obtained and reviewed. The existing recorder gate remains authoritative. No live requests, credentials, samples, or raw source data were added for this matrix.
