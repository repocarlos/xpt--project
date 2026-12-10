"""Create deterministic synthetic weather time series for pipeline rehearsal.

This generator is intentionally offline. It does not model any named station,
venue, provider, or historical weather period. Its outputs are fixtures, not
market evidence or forecast-performance results.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import random
from zoneinfo import ZoneInfo

import pyarrow as pa
import pyarrow.parquet as pq


GENERATOR_VERSION = "weather-synthetic-v1"
LOCAL_TZ = ZoneInfo("America/New_York")
MODELS = ("fixture-model-a", "fixture-model-b", "fixture-model-c")
LEADS_HOURS = (72, 48, 24, 6)
EVENTS_PER_FAMILY = 60

FAMILIES = {
    "temperature": {
        "variable": "daily_max_temperature",
        "unit": "degC",
        "threshold": 15.0,
        "threshold_operator": ">=",
        "base_sigma": 5.5,
    },
    "precipitation": {
        "variable": "daily_precipitation_total",
        "unit": "mm",
        "threshold": 5.0,
        "threshold_operator": ">=",
        "base_sigma": 7.0,
    },
    "wind": {
        "variable": "daily_max_gust",
        "unit": "m_per_s",
        "threshold": 16.0,
        "threshold_operator": ">=",
        "base_sigma": 5.0,
    },
    "snowfall": {
        "variable": "daily_snowfall_total",
        "unit": "cm",
        "threshold": 3.0,
        "threshold_operator": ">=",
        "base_sigma": 4.5,
    },
}


def _utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _seasonal_temperature(day: date) -> float:
    phase = 2.0 * math.pi * (day.timetuple().tm_yday - 200) / 365.25
    return 10.0 + 12.0 * math.cos(phase)


def _synthetic_observation(rng: random.Random, family: str, day: date) -> float:
    if family == "temperature":
        return rng.gauss(_seasonal_temperature(day), 4.5)
    if family == "precipitation":
        return 0.0 if rng.random() < 0.62 else rng.gammavariate(1.5, 7.0)
    if family == "wind":
        season = 1.4 * math.cos(2.0 * math.pi * (day.timetuple().tm_yday - 40) / 365.25)
        return max(1.0, rng.gauss(10.5 + season, 4.0))
    if family == "snowfall":
        winter_strength = max(0.0, math.cos(2.0 * math.pi * (day.timetuple().tm_yday - 15) / 365.25))
        storm_probability = 0.08 + 0.34 * winter_strength
        return 0.0 if rng.random() >= storm_probability else rng.gammavariate(2.0, 2.4)
    raise ValueError(f"unsupported synthetic family: {family}")


def _forecast_probability(
    rng: random.Random,
    *,
    observed_value: float,
    threshold: float,
    base_sigma: float,
    lead_hours: int,
    model_index: int,
) -> tuple[float, float]:
    lead_scale = 0.28 + 0.012 * lead_hours
    model_bias = (-0.35, 0.0, 0.4)[model_index] * base_sigma * 0.12
    forecast_value = observed_value + rng.gauss(0.0, base_sigma * lead_scale) + model_bias
    uncertainty = max(0.2, base_sigma * lead_scale * (1.0 + (model_index - 1) * 0.08))
    probability = min(0.995, max(0.005, _normal_cdf((forecast_value - threshold) / uncertainty)))
    return forecast_value, probability


def make_rows(seed: int) -> tuple[list[dict[str, object]], Counter[str]]:
    rng = random.Random(seed)
    rows: list[dict[str, object]] = []
    negative_controls: Counter[str] = Counter()
    first_day = date(2024, 1, 3)
    location_ref = "fixture:region-northeast"

    for family_index, (family, definition) in enumerate(FAMILIES.items()):
        for event_index in range(EVENTS_PER_FAMILY):
            event_day = first_day + timedelta(days=event_index * 5 + family_index)
            valid_start_local = datetime.combine(event_day, time.min, tzinfo=LOCAL_TZ)
            valid_end_local = valid_start_local + timedelta(days=1)
            valid_start = _utc(valid_start_local)
            valid_end = _utc(valid_end_local)
            observed_value = _synthetic_observation(rng, family, event_day)
            outcome = int(observed_value >= float(definition["threshold"]))
            event_id = f"syn-{family}-{event_day.isoformat()}"
            cohort_id = f"synthetic-{family}-fixture-region"
            contract_id = f"{event_id}-threshold"

            for snapshot_index, lead_hours in enumerate(LEADS_HOURS):
                decision_local = valid_start_local - timedelta(hours=lead_hours)
                decision_at = _utc(decision_local)
                quote_age = 7200 if (event_index + snapshot_index) % 31 == 0 else 90
                quote_at = _utc(decision_local - timedelta(seconds=quote_age))
                missing_quote = lead_hours == 72 and event_index % 29 == 0

                forecasts = [
                    _forecast_probability(
                        rng,
                        observed_value=observed_value,
                        threshold=float(definition["threshold"]),
                        base_sigma=float(definition["base_sigma"]),
                        lead_hours=lead_hours,
                        model_index=model_index,
                    )
                    for model_index in range(len(MODELS))
                ]
                forecast_values = [forecast[0] for forecast in forecasts]
                model_probabilities = [forecast[1] for forecast in forecasts]
                quote_mid = min(0.98, max(0.02, sum(model_probabilities) / len(model_probabilities) + rng.gauss(0.0, 0.075)))
                spread = rng.uniform(0.025, 0.09)
                yes_bid = max(0.0, quote_mid - spread / 2.0)
                yes_ask = min(1.0, quote_mid + spread / 2.0)
                if missing_quote:
                    yes_bid = yes_ask = None

                for model_index, model in enumerate(MODELS):
                    case = "normal"
                    forecast_issued_local = decision_local - timedelta(minutes=30)
                    forecast_unit = definition["unit"]
                    forecast_timezone = LOCAL_TZ.key
                    if model_index == 2 and event_index % 23 == 0:
                        forecast_issued_local = decision_local + timedelta(minutes=5)
                        case = "lookahead_negative_control"
                    elif model_index == 1 and event_index % 37 == 0:
                        forecast_unit = "deliberate_unit_mismatch"
                        case = "unit_mismatch_negative_control"
                    elif model_index == 0 and event_index % 41 == 0:
                        forecast_timezone = "Etc/UTC"
                        case = "timezone_mismatch_negative_control"
                    elif missing_quote:
                        case = "missing_quote_negative_control"
                    elif quote_age > 600:
                        case = "stale_quote_negative_control"

                    if case != "normal":
                        negative_controls[case] += 1
                    alignment_expected = (
                        forecast_issued_local <= decision_local
                        and forecast_unit == definition["unit"]
                        and forecast_timezone == LOCAL_TZ.key
                    )
                    rows.append({
                        "fixture_id": f"{event_id}-t{lead_hours:02d}-{model}",
                        "fixture_status": "synthetic",
                        "source_mode": "synthetic",
                        "source_use_status": "synthetic_fixture",
                        "is_empirical": False,
                        "is_live_execution_eligible": False,
                        "synthetic_case": case,
                        "family": family,
                        "cohort_id": cohort_id,
                        "event_id": event_id,
                        "contract_id": contract_id,
                        "record_type": "synthetic_event_snapshot",
                        "variable": definition["variable"],
                        "unit": definition["unit"],
                        "forecast_unit": forecast_unit,
                        "threshold": definition["threshold"],
                        "threshold_operator": definition["threshold_operator"],
                        "location_ref": location_ref,
                        "timezone": LOCAL_TZ.key,
                        "forecast_timezone": forecast_timezone,
                        "valid_start_utc": valid_start,
                        "valid_end_utc": valid_end,
                        "decision_at_utc": decision_at,
                        "quote_at_utc": quote_at,
                        "quote_age_seconds": quote_age,
                        "quote_type": "simulated_top_of_book" if not missing_quote else "missing",
                        "yes_bid": yes_bid,
                        "yes_ask": yes_ask,
                        "no_bid": (1.0 - yes_ask) if yes_ask is not None else None,
                        "no_ask": (1.0 - yes_bid) if yes_bid is not None else None,
                        "spread": (yes_ask - yes_bid) if yes_bid is not None and yes_ask is not None else None,
                        "forecast_model": model,
                        "forecast_run_id": f"{event_id}-{model}-t{lead_hours:02d}",
                        "forecast_issued_at_utc": _utc(forecast_issued_local),
                        "forecast_probability": model_probabilities[model_index],
                        "forecast_value": forecast_values[model_index],
                        "forecast_uncertainty": float(definition["base_sigma"]) * (0.28 + 0.012 * lead_hours),
                        "forecast_lead_hours": lead_hours,
                        "alignment_expected_eligible": alignment_expected,
                        "synthetic_observed_value": observed_value,
                        "synthetic_outcome": outcome,
                        "outcome_observed_at_utc": valid_end,
                        "seed": seed,
                    })

    rows.sort(key=lambda row: (str(row["family"]), str(row["event_id"]), -int(row["forecast_lead_hours"]), str(row["forecast_model"])))
    return rows, negative_controls


def generate(output_dir: Path, seed: int) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    rows, negative_controls = make_rows(seed)
    data_path = output_dir / "synthetic_weather_timeseries.parquet"
    manifest_path = output_dir / "synthetic_weather_manifest.json"
    table = pa.Table.from_pylist(rows)
    pq.write_table(table, data_path, compression="zstd")
    digest = hashlib.sha256(data_path.read_bytes()).hexdigest()
    counts = Counter(str(row["family"]) for row in rows)
    manifest = {
        "fixture_status": "synthetic",
        "source_mode": "synthetic",
        "generator": GENERATOR_VERSION,
        "seed": seed,
        "live_source_used": False,
        "source_approval_claimed": False,
        "empirical_evidence": False,
        "live_execution_eligible": False,
        "purpose": "pipeline, schema, chart, and failure-mode rehearsal only",
        "limitations": [
            "No real venue, forecast provider, station, location, market, or historical weather data is represented.",
            "Probabilities, quotes, outcomes, and cross-family relationships are simulated and are not empirical findings.",
            "Do not use this fixture to claim source coverage, forecast calibration, predictive skill, or tradeability.",
        ],
        "data_file": data_path.name,
        "sha256": digest,
        "row_count": len(rows),
        "event_count": len({str(row["event_id"]) for row in rows}),
        "snapshot_count": len({(str(row["event_id"]), str(row["decision_at_utc"])) for row in rows}),
        "rows_by_family": dict(sorted(counts.items())),
        "negative_control_rows": dict(sorted(negative_controls.items())),
        "schema": table.schema.names,
        "family_definitions": FAMILIES,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).parent / "fixtures",
        help="directory for the Parquet fixture and manifest",
    )
    parser.add_argument("--seed", type=int, default=20261210)
    args = parser.parse_args()
    manifest = generate(args.output_dir, args.seed)
    print(json.dumps({key: manifest[key] for key in ("data_file", "sha256", "row_count", "event_count", "rows_by_family")}, indent=2))


if __name__ == "__main__":
    main()
