# Discrepancy metrics and interpretation

For each synchronized, matched pair, normalize both venues to the same target event outcome first. Then compute:

- **Midpoints:** each venue's `(bid + ask) / 2` when both sides exist.
- **Signed mid gap:** `p_polymarket_mid - p_kalshi_mid`; positive means Polymarket's midpoint is higher for the common outcome.
- **Absolute mid gap:** `abs(signed_mid_gap)`; this ranks disagreement magnitude without its direction.
- **Spreads:** each venue's ask minus bid, shown beside the midpoint comparison.
- **Gross crossing margins:** `Kalshi bid - Polymarket ask` (buy Polymarket / sell Kalshi) and `Polymarket bid - Kalshi ask` (buy Kalshi / sell Polymarket). These are quote-side comparisons before fees and are **not** validated opportunities.
- **Quality context:** timestamp skew, configurable quote age, one-sided/missing quote flags, and visible top-of-book size where available.

The absolute-gap rank keeps displayed size and quality flags next to every row. It does not silently apply a liquidity weight: venue size units and available depth may not be comparable, and no project threshold/null model has been validated yet. A large midpoint gap can be noise or non-executable. A gross crossing margin says nothing about fees, settlement mismatch, capacity, user-specific access, or legal execution path.

Staleness cannot be inferred from timestamp skew alone. Callers must supply both an analysis `as_of_utc` and an explicit maximum quote age; otherwise the result is tagged `staleness_unassessed`. The threshold is a study parameter, not a universal constant.

Synthetic fixture rows are always labelled “synthetic demonstration only.” They validate formulas and rendering but cannot support empirical statements.
