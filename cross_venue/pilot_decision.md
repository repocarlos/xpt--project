# Cross-venue pilot decision

**Status: NO-GO — no pilot pair verified from currently approved evidence.**

This is a narrow evidence decision, not a finding that Polymarket and Kalshi have no comparable markets.

## Basis

1. The workspace data-collection plan identifies intended-use review as a prerequisite for collection, storage, derivation, sharing, and dashboard display for both venues. Public endpoint availability is not permission for those uses.
2. The repository contains no venue market IDs, rule snapshots, permitted quote history, resolution samples, or checked cross-venue pair.
3. The brainstorm's candidate sectors (macro, crypto, and weather) and its equivalence criteria are discovery guidance only; they do not name a verified contract pair.

Therefore no real pair can presently pass the matching protocol or support coverage ranking. `candidate_registry.csv` is intentionally header-only; it must not be populated with guessed identifiers or synthetic observations.

## Reopen conditions

- A source owner documents the approved uses for each venue/source: internal research, raw storage, derived analysis, team sharing, and dashboard display, as applicable.
- A permitted candidate sample supplies both venue IDs, contract rule text/version, resolution sources, observation windows, and relevant edge cases.
- A reviewer completes the pair-level checklist and marks at least one candidate `matched`.
- Coverage, timestamp synchronization, and resolution availability are verified using an approved sample or licensed archive.

## Next data requirements after reopening

- Market metadata and versioned settlement rules (T1).
- Historical prices/candles and settled outcomes (T2), with explicit retention limits.
- Trades and top-of-book only where the intended analysis needs quote-side feasibility (T3); full depth (T4) remains conditional on a validated signal and approved access.
- Report historical candles separately from executable depth: candles do not reconstruct past bid/ask size.
- For any outcome validation, split by event and chronology; correlated contracts from one event must not cross train/test partitions.

## Access note

Venue access is segment-specific and must be assessed per user segment and platform. It is not a reason to declare execution universally impossible, and it does not alter contract equivalence.
