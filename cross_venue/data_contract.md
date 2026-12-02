# Cross-venue data and storage contract (v1)

## Boundary

The files in this folder are code, schemas, prose, and synthetic fixtures. They are not a canonical market-data archive. Do not collect, cache, retain, derive, share, or display venue data until the source matrix records approval for that exact use and the team has an approved durable storage target.

## Records

- `schemas/candidate-pair.v1.schema.json` describes contract identity, settlement equivalence, source-use statuses, and evidence provenance.
- `schemas/quote-observation.v1.schema.json` describes a single binary-contract quote observation, including source/event timestamps and quote sides.
- `schemas/dataset-manifest.v1.schema.json` describes a versioned dataset snapshot and its provenance/checksum.
- `fixtures/manifest.synthetic.json` is an example manifest for synthetic data. It has no real venue IDs, observations, source terms, or credentials.

### Required provenance and evidence labels

Each record carries a schema version, code version/commit, source or fixture origin, timezone, source and event timestamps, rule version where relevant, transformations, and use status. Use status has independent fields for internal research, raw storage, derivation, team sharing, dashboard display, and commercial use. Endpoint access does not populate those approval fields.

`synthetic_fixture` must remain distinguishable from `observed_authorized`. Synthetic observations may exercise transformations and charts but must never count as evidence of a real gap, calibration, execution, or profitability. An observed quote is eligible for shared analysis only when the pair is matched and internal research, raw storage, derivation, and team sharing are approved. Dashboard display and commercial use remain separate gates and must be approved before those uses.

## Storage layout and portability

For an approved future archive, use immutable dataset-version prefixes and Parquet partitions by venue and event/collection date, with market ID as a file or partition key. Keep versioned settlement rules separate from quote rows. A manifest must point to exact object URIs and contain SHA-256 checksums, schema version, transformation/code version, source/use statuses, time zone, and market IDs.

The canonical archive needs team-controlled durable object storage, encryption, least-privilege access, a separate backup/restore path, and a named retention owner. Local DuckDB may query Parquet snapshots for research; it is not by itself the durable archive or dashboard hosting/access-control plan. A MotherDuck Lite choice made for another research leg is not automatically approved or provisioned for this data. Confirm an account, provider, permissions, size budget, retention, and migration path before connection.

## Source-dependent settings not selected

No collection cadence, raw-history retention, trade sampling, top-of-book cadence, expected size budget, or canonical bucket/account is selected for this leg. Resolve these after the source matrix and permitted-sample audit. Do not enable a recorder on the basis of this schema alone.

## Validation boundary

The JSON files use JSON Schema Draft 2020-12 and the included checks verify parseability plus selected safety invariants. Before production ingestion, validate them with a complete Draft 2020-12 validator and add contract-level tests for each producer/consumer. Do not treat a small custom checker as full schema validation.
