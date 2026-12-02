# Persistence and outcome validation protocol

## Gap persistence

Run persistence summaries only on eligible, synchronized quote pairs. Predeclare the minimum absolute gap used for descriptive persistence; report the observation count, time span, fraction above that threshold, and sign changes. Two points are not a reliable persistence study. Lead/lag must use aligned changes and quote freshness/depth controls; otherwise return an insufficient or uncontrolled status, not a “leader” claim.

## Outcome scoring

Use settled, matched binary outcomes. Before looking at backtest results, split by **event group** and chronology. All correlated contracts from one event group stay wholly in train or test. Build the cutoff from group resolution times and record both periods.

On the newer held-out groups, report Polymarket and Kalshi Brier scores, a training-prior baseline, calibration bins, the paired event-group Brier difference, group counts, and a 95% normal interval when at least two independent test groups exist. Count event groups as the independent unit; correlated contract rows within one group are averaged before uncertainty. Report calibration as descriptive when the sample gate is not met.

Run a sensitivity grid over caller-selected maximum timestamp skew and quality-flag exclusions. A skew-limited scenario drops records whose skew is missing or above the limit, then re-splits by event group and re-scores. Show retained/excluded row and event-group counts for every scenario; choose limits before inspecting the outcome score.

The implementation uses a configurable minimum test-group count (default 10) only as a reporting gate. It is not a claim that 10 groups are sufficient for a definitive result. Synthetic fixtures always return `synthetic_demonstration_only` and `sample_adequate=false`, regardless of row count.

## Current evidence

There are no approved resolved Polymarket–Kalshi records, so no empirical persistence, calibration, Brier, lead/lag, or directional result is available. Fixture tests validate split isolation and formulas only. A future report must include event counts, exclusions, synchronization sensitivity, uncertainty, and explicit source/use provenance before it can describe validated directional evidence.
