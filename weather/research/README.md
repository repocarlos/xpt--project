# Source-neutral weather research helpers

This package contains validation and analysis utilities for the staged weather
study. The helpers operate on caller-provided records; they do not fetch market,
settlement, or forecast data.

## Settlement mappings

`settlement.validate_mapping` checks a family-aware mapping record for the event,
weather variable and unit, spatial support, timezone, validity window, resolution
authority and source, settlement rule/version, mapping status, and source-use
status. Verified mappings also need independent reviewer and evidence references;
ambiguous mappings need an explanation.

`settlement.outcome_join_eligible` is stricter: the mapping must be verified,
source use must be approved, and an approval evidence reference must be present.
Synthetic fixtures can exercise this path. Real mappings and outcome joins remain
blocked until the source-specific use and retention terms are recorded by the
authorized owner.

## Coverage reports

`coverage.build_coverage_report` aggregates caller-supplied manifest summaries
by weather family and data tier. Each denominator must be explicit; an unknown
denominator remains unknown instead of becoming zero. The report keeps backfill
and prospective summaries separate, distinguishes unknown, partial, and complete
tier coverage, and blocks on unresolved rights. Complete coverage for one tier
does not establish family readiness; that requires the separate cohort, settlement,
forecast, and review gates. It does not inspect market, outcome, or forecast
observations.

## Normalized batches

`dataset.require_source_permissions` must run before an adapter opens or iterates
its input. Normalization requires approved internal analysis and normalized-data
retention, plus a permission evidence reference. Source IDs are removed unless
their retention is explicitly permitted. `normalize_batch` canonicalizes UTC
timestamps, deduplicates identical `(record_type, record_key)` rows, and rejects
conflicting duplicates. Manifests contain counts and checksums, not record
payloads; Parquet output is written only after the same approval check. Every
normalized write needs a non-expired approved retention date, and a manifest
cannot extend beyond that date. Current fixtures use synthetic records only.
The deterministic multi-family time-series fixture is in
[`fixtures/`](fixtures/); regenerate it from the repository root with
`python3 -m weather.research.generate_synthetic_fixture`. It covers daily 2024
and 2025 events across ten named US city cohorts and four weather families.
City-specific values are stylized scenarios, not observed weather or climate
normals. Its rows use `fixture_status=synthetic` and
`source_use_status=synthetic_fixture` and make no source-approval or empirical
claim. It is separate from the permission-gated
normalizer so synthetic data cannot masquerade as approved real-source
records. Unit-level Parquet fixtures are also read back with PyArrow and DuckDB
for portability checks.

## Forecast alignment

`alignment.align_forecast` converts aware timestamps to UTC and accepts a pair
only when the issue time is no later than the decision time and the forecast
covers the contract window with matching variable, unit, timezone, and complete
location set. It reports rejection reasons and lead time; it does not infer
probabilities from ensemble spread or claim calibrated uncertainty.

## Market/model baseline

`baseline.compare_models` retains Yes/No sides, midpoint, spread, quote age,
model/run provenance, and family for each model separately. Midpoints remain
descriptive; executable side comparisons require evidence-backed approval,
verified settlement mapping, a coherent fresh top-of-book quote, and an eligible
forecast alignment. Incomplete ladders and data-quality flags stay visible. A
candidate gap is only a validation candidate, never a trading signal.

## Calibration validation

`calibration.chronological_event_split` orders events by their latest decision
time and keeps all records for one event together. `score_probabilities` reports
Brier score, clipped log loss, reliability-bin counts/rates, and Wilson intervals
for observed rates. `evaluate_chronological_holdout` requires an explicit
minimum holdout-event count and flags sparse results. Metrics require approved
source-use evidence and describe probability calibration only, not profitability.

## Dashboard handoff

`handoff-template.md` is a pending, source-neutral Weather report skeleton.
`handoff.validate_handoff` checks its family scope, evidence classes, deferred
family requirements, and recommendation. Observed/validated claims need approved
source status and validation references; the template contains no findings.

## Source-use inventory

`weather/source-use-inventory-template.md` is a blank provider-neutral register.
`source_registry.validate_source_register` checks per-use approval, coverage and
volume evidence, and retention fields. Raw inspection additionally requires access, internal-analysis, and
raw-retention approval for each exact source/family pair plus an independently
qualified second reviewer; approvals never carry across families. Retention
approvals require a future timezone-aware expiry. The validator never approves
a source itself.

## Cohort selection

`weather/cohort-selection-template.md` holds the broad candidate families and
selection-wave rules with no default venue or geography. `cohort_selection`
allows selection only when source rights, settlement, forecast match, coverage,
volume, and second-review evidence all pass; otherwise the cohort stays pending
or blocked.

## Study coordinator

`study.run_weather_study` coordinates approved cohort packages without pooling
families. It checks selection, source, settlement, and reviewer gates before
iterating quote or calibration records, then returns per-family comparison rows
and chronological holdout summaries. Sparse results remain insufficient, and
the top-level claim stays pending when packages are blocked or absent. The
envelope labels the output as research, not profitability or live execution.

## Paper screen

`screen.screen_candidate` accepts an explicit policy for calibration sample
size, log loss, quote age, spread, minimum edge, and fill assumption. It requires
approved sources, verified settlement, aligned forecast, chronological held-out
calibration, top-of-book price and displayed size, and explicit fees. Results
can include a one-unit hypothetical settlement payoff, but always set
`live_execution` to false; candles and midpoint quotes cannot produce a paper
candidate.

## End-to-end synthetic demonstration

`synthetic_demo.py` builds a deterministic fixture for daily temperature,
precipitation threshold, and tropical-cyclone landfall event families. It runs
the mapping, time-alignment, normalization/Parquet, coverage, comparison,
chronological calibration, paper-screen, and handoff helpers. Generate outputs
outside the repository with:

```sh
python3 -m weather.research.synthetic_demo --output /tmp/weather-synthetic-demo
```

Every event, quote, forecast, outcome, approval token, and reviewer reference in
this demo is fictitious. Fixture approval tokens only exercise software gates;
they are not provider permission or real reviewer sign-off. The real cohort
register and real-data gate remain pending, and the synthetic report cannot be
used as evidence of source coverage, forecast skill, or a market opportunity.

The same command emits `weather-dashboard-record.json` in the shared study-record
v1.0.0 shape, `weather-dashboard-chart.json` with family-stratified quote/forecast
rows, and a self-contained `weather-dashboard-preview.html`. The static chart plots
each generated forecast against the generated market Yes midpoint and shows its
bid–ask range. A synthetic-only notice and evidence labels travel with the outputs.
This rehearses schema and UI handling; it does not satisfy real-source dashboard
acceptance or provide empirical findings.

## Full 2024–2025 multi-city synthetic study

`full_synthetic_study.py` audits the larger offline fixture: 350,880 generated
forecast/quote snapshot rows, 29,240 simulated daily events, ten U.S. city
labels, and four families (temperature, precipitation, wind, snowfall) over
calendar years 2024 and 2025. The years are fixture dates, not a rolling current
two-year sample. It emits cohort and settlement-rule registers, per-cohort and
per-year coverage counts, alignment-control checks, model/quote comparisons,
chronological holdout diagnostics, paper-screen rejection reasons, storage
validation, and a static dashboard preview.

Run it from the repository root:

```sh
python3 -m weather.research.full_synthetic_study \
  --output weather/research/reports/synthetic-2024-2025
```

The reports identify every row as synthetic and keep real cohort selection and
source-use status pending. The generated forecast probabilities are conditioned
on the generator's synthetic outcomes, so even chronological holdout scores
are useful only to rehearse the scoring code. No empirical calibration, source
coverage, settlement correctness, or tradeability finding follows from them.
The paper screen intentionally rejects all examples: the fixture has no
provider permission, independent real settlement review, displayed quote size,
or venue fee schedule. There is no live execution path.

Run the package's synthetic checks with:

```sh
python3 -m unittest discover -s weather/research/tests -p 'test_*.py'
```

## Full synthetic study rehearsal (calendar 2024–2025)

Run `python3 -m weather.research.full_synthetic_study --output weather/research/reports/synthetic-2024-2025` to regenerate the complete synthetic rehearsal. It verifies the fixture manifest/checksum; exports a 40-row candidate register and provisional settlement map; validates cohort, mapping, forecast-alignment and coverage gates; creates cohort/year/model baseline and chronological holdout calibration summaries; runs paper-screen rejection controls; validates storage; and emits a static synthetic dashboard preview plus a machine-readable report.

The accompanying `cohort-selection-validation.json`, `settlement-validation.json`, `coverage-helper-validation.json`, and `source-use-boundary.json` explicitly keep the generated cohorts pending, prevent outcome joins on unverified mappings, mark external source coverage blocked, and record that no external source or raw market rows were used. The fixture contains generated 2024–2025 records only. Its calibration and quote fields are designed for pipeline testing and cannot support claims about forecast skill or market opportunities.
