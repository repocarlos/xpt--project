# Synthetic weather fixture

Regenerate the deterministic Parquet time series and its manifest from the repository root:

```sh
python3 -m weather.research.generate_synthetic_fixture
```

The default seed is recorded in `synthetic_weather_manifest.json`. The fixture contains four **simulated** families (temperature, precipitation, wind, and snowfall), repeated decision-time snapshots, three forecast-model series, synthetic quotes, outcomes, and deliberate negative controls for stale/missing quotes and forecast alignment errors. It uses abstract fixture locations and does not read a venue, forecast API, station, or historical dataset.

Every row carries `fixture_status=synthetic`, `source_mode=synthetic`, and `source_use_status=synthetic_fixture`; the manifest explicitly says no source approval or empirical evidence is claimed. Keep these records separate from real observations. They can support schema, pipeline, chart, and failure-mode rehearsal, but cannot establish source coverage, calibration, predictive skill, settlement validity, or tradeability. The fixture does not clear or replace the project's source-specific collection and use approvals.
