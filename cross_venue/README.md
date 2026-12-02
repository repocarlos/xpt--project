# Polymarket–Kalshi discrepancy research

This folder contains the matching and analysis contracts for the cross-venue study. It currently contains **no observed market data**. Any examples added for development must be synthetic and clearly labelled.

## Current decision

The pilot is **not selected**. The workspace data plan records that the Polymarket and Kalshi sources still need intended-use approval for collection, storage, derivation, sharing, and display. There is also no permitted pair-level market metadata or quote sample in this repository from which to verify settlement equivalence. Do not treat this as evidence that no comparable markets exist; it means none is verified from currently approved evidence.

See:

- [`candidate_registry.csv`](candidate_registry.csv) — header-only registry; no pair is currently proposed as verified.
- [`matching_protocol.md`](matching_protocol.md) — required pair-level review.
- [`pilot_decision.md`](pilot_decision.md) — current no-go and reopening conditions.

## Data-use boundary

The XPT knowledge-base data collection plan (`/docs/research/data-collection-plan`) distinguishes API reachability from permission to collect, store, derive, share, or display. Until those intended uses are approved for each source, this repository must not contain raw venue data or make live collection requests. Synthetic fixtures may be used for software development but cannot support empirical findings.

## Candidate lifecycle

`conditional` means evidence is incomplete; `excluded` means a documented mismatch or an applicable source-use gate prevents inclusion; `matched` is reserved for pairs whose required settlement fields have been checked against source evidence. Only `matched` pairs with separately approved data uses may enter quote normalization.
