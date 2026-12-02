# Pair equivalence review status

**Current clean set: empty.** The checklist in `pair_equivalence_checklist.csv` has no pair rows because the candidate universe has no permitted venue identifiers or settlement-rule snapshots. This is an explicit no-go for pair-level review today; it is not a claim that no comparable contracts exist.

## Reviewer protocol

For every future row, a reviewer must compare the source named by each contract (including oracle/data-source hierarchy), exact observation window and timezone, event cutoff, threshold inclusivity, units, cancellation/void behavior, corrections, and effective rule versions. A row with any unknown material field is `conditional`; a documented payoff or source mismatch is `excluded`; only evidence-backed equivalence is `matched`.

The reviewer records an evidence reference, reviewer, and UTC review date. A matched classification says only that the outcomes align; it does not approve collection, storage, derivation, sharing, or dashboard display. Keep the latter statuses in the source-use matrix and pair record.

## Reopen condition

Populate the checklist only after a permitted sample or other approved source documentation provides both venue IDs and the actual terms. GRO-75 must resolve the intended-use status first. A second reviewer should confirm any pair admitted to the clean comparison set.
