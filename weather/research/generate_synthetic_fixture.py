"""Create deterministic synthetic weather time series for pipeline rehearsal.

This generator is intentionally offline. Named cities label synthetic cohorts
and timezones; none of the values model historical weather, real stations,
venues, or providers. Its outputs are fixtures, not market evidence or
forecast-performance results.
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


GENERATOR_VERSION = "weather-synthetic-v2"
MODELS = ("fixture-model-a", "fixture-model-b", "fixture-model-c")
LEADS_HOURS = (72, 48, 24, 6)
FIRST_DAY = date(2024, 1, 1)
LAST_DAY = date(2025, 12, 31)

# The named cities make location/timezone handling testable. The scenario
# parameters are hand-authored synthetic knobs, not observed climate normals.
CITIES = (
    {"city_id": "seattle-wa", "city": "Seattle", "state": "WA", "us_region": "Pacific Northwest", "timezone": "America/Los_Angeles", "temperature_mean_c": 11.0, "temperature_amplitude_c": 8.0, "precipitation_wet_probability": 0.58, "precipitation_scale_mm": 10.0, "wind_mean_mps": 9.0, "snow_activity": 0.22},
    {"city_id": "los-angeles-ca", "city": "Los Angeles", "state": "CA", "us_region": "West", "timezone": "America/Los_Angeles", "temperature_mean_c": 19.0, "temperature_amplitude_c": 7.0, "precipitation_wet_probability": 0.24, "precipitation_scale_mm": 9.0, "wind_mean_mps": 8.0, "snow_activity": 0.02},
    {"city_id": "phoenix-az", "city": "Phoenix", "state": "AZ", "us_region": "Southwest", "timezone": "America/Phoenix", "temperature_mean_c": 23.0, "temperature_amplitude_c": 13.0, "precipitation_wet_probability": 0.16, "precipitation_scale_mm": 11.0, "wind_mean_mps": 8.5, "snow_activity": 0.01},
    {"city_id": "denver-co", "city": "Denver", "state": "CO", "us_region": "Mountain West", "timezone": "America/Denver", "temperature_mean_c": 10.0, "temperature_amplitude_c": 13.0, "precipitation_wet_probability": 0.31, "precipitation_scale_mm": 9.0, "wind_mean_mps": 10.5, "snow_activity": 0.35},
    {"city_id": "dallas-tx", "city": "Dallas", "state": "TX", "us_region": "South", "timezone": "America/Chicago", "temperature_mean_c": 20.0, "temperature_amplitude_c": 12.0, "precipitation_wet_probability": 0.35, "precipitation_scale_mm": 13.0, "wind_mean_mps": 10.0, "snow_activity": 0.08},
    {"city_id": "chicago-il", "city": "Chicago", "state": "IL", "us_region": "Midwest", "timezone": "America/Chicago", "temperature_mean_c": 10.0, "temperature_amplitude_c": 13.0, "precipitation_wet_probability": 0.40, "precipitation_scale_mm": 11.0, "wind_mean_mps": 10.5, "snow_activity": 0.34},
    {"city_id": "minneapolis-mn", "city": "Minneapolis", "state": "MN", "us_region": "Midwest", "timezone": "America/Chicago", "temperature_mean_c": 8.0, "temperature_amplitude_c": 16.0, "precipitation_wet_probability": 0.35, "precipitation_scale_mm": 10.0, "wind_mean_mps": 10.0, "snow_activity": 0.42},
    {"city_id": "atlanta-ga", "city": "Atlanta", "state": "GA", "us_region": "Southeast", "timezone": "America/New_York", "temperature_mean_c": 17.0, "temperature_amplitude_c": 10.0, "precipitation_wet_probability": 0.45, "precipitation_scale_mm": 12.0, "wind_mean_mps": 9.0, "snow_activity": 0.05},
    {"city_id": "miami-fl", "city": "Miami", "state": "FL", "us_region": "Southeast", "timezone": "America/New_York", "temperature_mean_c": 25.0, "temperature_amplitude_c": 5.0, "precipitation_wet_probability": 0.51, "precipitation_scale_mm": 14.0, "wind_mean_mps": 10.0, "snow_activity": 0.0},
    {"city_id": "new-york-ny", "city": "New York", "state": "NY", "us_region": "Northeast", "timezone": "America/New_York", "temperature_mean_c": 13.0, "temperature_amplitude_c": 12.0, "precipitation_wet_probability": 0.42, "precipitation_scale_mm": 10.0, "wind_mean_mps": 9.5, "snow_activity": 0.28},
)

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


def _seasonal_temperature(day: date, city: dict[str, object]) -> float:
    phase = 2.0 * math.pi * (day.timetuple().tm_yday - 200) / 365.25
    return float(city["temperature_mean_c"]) + float(city["temperature_amplitude_c"]) * math.cos(phase)


def _synthetic_observation(rng: random.Random, family: str, day: date, city: dict[str, object]) -> float:
    if family == "temperature":
        return rng.gauss(_seasonal_temperature(day, city), 4.5)
    if family == "precipitation":
        return 0.0 if rng.random() >= float(city["precipitation_wet_probability"]) else rng.gammavariate(1.5, float(city["precipitation_scale_mm"]))
    if family == "wind":
        season = 1.4 * math.cos(2.0 * math.pi * (day.timetuple().tm_yday - 40) / 365.25)
        return max(1.0, rng.gauss(float(city["wind_mean_mps"]) + season, 4.0))
    if family == "snowfall":
        winter_strength = max(0.0, math.cos(2.0 * math.pi * (day.timetuple().tm_yday - 15) / 365.25))
        storm_probability = float(city["snow_activity"]) * winter_strength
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
    day_count = (LAST_DAY - FIRST_DAY).days + 1

    for city in CITIES:
        city_tz = ZoneInfo(str(city["timezone"]))
        city_id = str(city["city_id"])
        for family, definition in FAMILIES.items():
            for event_index in range(day_count):
                event_day = FIRST_DAY + timedelta(days=event_index)
                valid_start_local = datetime.combine(event_day, time.min, tzinfo=city_tz)
                valid_end_local = datetime.combine(event_day + timedelta(days=1), time.min, tzinfo=city_tz)
                valid_start_utc = valid_start_local.astimezone(timezone.utc)
                valid_end_utc = valid_end_local.astimezone(timezone.utc)
                valid_start = _utc(valid_start_utc)
                valid_end = _utc(valid_end_utc)
                observed_value = _synthetic_observation(rng, family, event_day, city)
                outcome = int(observed_value >= float(definition["threshold"]))
                event_id = f"syn-{family}-{city_id}-{event_day.isoformat()}"
                cohort_id = f"synthetic-{family}-{city_id}"
                contract_id = f"{event_id}-threshold"

                for snapshot_index, lead_hours in enumerate(LEADS_HOURS):
                    decision_utc = valid_start_utc - timedelta(hours=lead_hours)
                    quote_age = 7200 if (event_index + snapshot_index) % 31 == 0 else 90
                    quote_utc = decision_utc - timedelta(seconds=quote_age)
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
                        forecast_issued_utc = decision_utc - timedelta(minutes=30)
                        forecast_unit = definition["unit"]
                        forecast_timezone = str(city["timezone"])
                        if model_index == 2 and event_index % 23 == 0:
                            forecast_issued_utc = decision_utc + timedelta(minutes=5)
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
                            forecast_issued_utc <= decision_utc
                            and forecast_unit == definition["unit"]
                            and forecast_timezone == str(city["timezone"])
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
                            "year": event_day.year,
                            "city_id": city_id,
                            "city": city["city"],
                            "state": city["state"],
                            "us_region": city["us_region"],
                            "location_mode": "synthetic_named_city",
                            "variable": definition["variable"],
                            "unit": definition["unit"],
                            "forecast_unit": forecast_unit,
                            "threshold": definition["threshold"],
                            "threshold_operator": definition["threshold_operator"],
                            "location_ref": f"fixture:us:{city_id}",
                            "timezone": str(city["timezone"]),
                            "forecast_timezone": forecast_timezone,
                            "valid_start_utc": valid_start,
                            "valid_end_utc": valid_end,
                            "decision_at_utc": _utc(decision_utc),
                            "quote_at_utc": _utc(quote_utc),
                            "quote_age_seconds": quote_age,
                            "quote_type": "simulated_top_of_book" if not missing_quote else "missing",
                            "yes_bid": yes_bid,
                            "yes_ask": yes_ask,
                            "no_bid": (1.0 - yes_ask) if yes_ask is not None else None,
                            "no_ask": (1.0 - yes_bid) if yes_bid is not None else None,
                            "spread": (yes_ask - yes_bid) if yes_bid is not None and yes_ask is not None else None,
                            "forecast_model": model,
                            "forecast_run_id": f"{event_id}-{model}-t{lead_hours:02d}",
                            "forecast_issued_at_utc": _utc(forecast_issued_utc),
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
    events_by_city = Counter(str(row["city_id"]) for row in rows if str(row["forecast_model"]) == MODELS[0] and int(row["forecast_lead_hours"]) == LEADS_HOURS[0])
    events_by_year = Counter(str(row["year"]) for row in rows if str(row["forecast_model"]) == MODELS[0] and int(row["forecast_lead_hours"]) == LEADS_HOURS[0])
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
            "No real venue, forecast provider, station, market, or historical weather data is represented.",
            "Named US cities identify synthetic cohorts and timezones only; scenario values are hand-authored and are not observed weather or climate normals.",
            "Probabilities, quotes, outcomes, and cross-family relationships are simulated and are not empirical findings.",
            "Do not use this fixture to claim source coverage, forecast calibration, predictive skill, or tradeability.",
        ],
        "date_range_local": {"start": FIRST_DAY.isoformat(), "end": LAST_DAY.isoformat()},
        "years": [2024, 2025],
        "cities": [
            {key: city[key] for key in ("city_id", "city", "state", "us_region", "timezone")}
            for city in CITIES
        ],
        "city_count": len(CITIES),
        "data_file": data_path.name,
        "sha256": digest,
        "row_count": len(rows),
        "event_count": len({str(row["event_id"]) for row in rows}),
        "snapshot_count": len({(str(row["event_id"]), str(row["decision_at_utc"])) for row in rows}),
        "rows_by_family": dict(sorted(counts.items())),
        "events_by_year": dict(sorted(events_by_year.items())),
        "events_by_city": dict(sorted(events_by_city.items())),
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
