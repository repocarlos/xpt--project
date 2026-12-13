#!/usr/bin/env python3
"""Generate a deterministic, synthetic 2025 daily-weather-market dashboard sample."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import random
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

MODEL_NAMES = ["synthetic-model-a", "synthetic-model-b", "synthetic-model-c"]
CITIES = [
    ("New York", "NY", "Northeast", "America/New_York", 2.0, 0.26),
    ("Chicago", "IL", "Midwest", "America/Chicago", -2.0, 0.22),
    ("Los Angeles", "CA", "West", "America/Los_Angeles", 8.0, 0.12),
    ("Miami", "FL", "Southeast", "America/New_York", 13.0, 0.32),
    ("Denver", "CO", "Mountain", "America/Denver", 0.0, 0.18),
]
FAMILIES = ["temperature", "precipitation", "wind", "snowfall"]
START_DATE = date(2025, 1, 1)
END_DATE = date(2025, 12, 31)


def stable_rng(key: str) -> random.Random:
    seed = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big")
    return random.Random(seed)


def clamp(value: float, low: float = 0.01, high: float = 0.99) -> float:
    return max(low, min(high, value))


def sigmoid(value: float) -> float:
    return 1 / (1 + math.exp(-max(-20, min(20, value))))


def daily_conditions(family: str, city: tuple, day: date, rng: random.Random) -> tuple:
    city_name, _state, _region, _tz, temp_adjust, rain_factor = city
    day_of_year = day.timetuple().tm_yday
    season = math.cos(2 * math.pi * (day_of_year - 200) / 365.25)
    if family == "temperature":
        mean = 64 + 24 * season + temp_adjust
        threshold = round(mean + rng.uniform(-10, 10))
        scale = 5.5
        observed = rng.gauss(mean, 7.5)
        yes = observed >= threshold
        variable, unit, operator = "daily_high_temperature", "°F", "greater_than_or_equal"
        forecast_value = mean
        probability = sigmoid((mean - threshold) / scale)
    elif family == "precipitation":
        threshold = rng.choice([0.01, 0.05, 0.1, 0.25])
        wet_probability = min(0.78, rain_factor + 0.10 * (0.5 - season))
        probability = clamp(wet_probability * sigmoid((0.18 - threshold) * 5), 0.04, 0.85)
        yes = rng.random() < probability
        observed = rng.expovariate(1 / max(0.01, rain_factor * 0.32)) if yes else 0.0
        variable, unit, operator = "daily_precipitation", "in", "greater_than_or_equal"
        forecast_value = probability * max(threshold, 0.1) * 2.4
    elif family == "wind":
        mean = 16 + 5 * abs(season) + (4 if city_name in {"Chicago", "Denver"} else 0)
        threshold = round(rng.uniform(18, 38))
        probability = sigmoid((mean - threshold) / 5.0)
        observed = max(0, rng.gauss(mean, 7.0))
        yes = observed >= threshold
        variable, unit, operator = "daily_max_wind", "mph", "greater_than_or_equal"
        forecast_value = mean
    else:
        seasonal = max(0.02, min(0.88, (0.45 - season) * 0.8))
        city_snow = 1.35 if city_name in {"Chicago", "Denver", "New York"} else 0.38
        threshold = rng.choice([1.0, 2.0, 4.0, 6.0])
        probability = clamp(seasonal * sigmoid((city_snow - threshold / 2.3) * 1.1), 0.01, 0.82)
        yes = rng.random() < probability
        observed = max(0, rng.expovariate(1 / city_snow)) if yes else 0.0
        variable, unit, operator = "daily_snowfall", "in", "greater_than_or_equal"
        forecast_value = probability * city_snow * 1.8
    return variable, unit, threshold, operator, round(observed, 2), int(yes), clamp(probability), round(forecast_value, 2)


def make_event(family: str, city: tuple, day: date) -> list:
    city_name, state, region, tz_name, _temp_adjust, _rain_factor = city
    event_id = f"synthetic-2025-{family}-{city_name.lower().replace(' ', '-')}-{day.isoformat()}"
    rng = stable_rng(event_id)
    variable, unit, threshold, operator, observed, outcome, latent_probability, expected_value = daily_conditions(family, city, day, rng)
    threshold_label = int(threshold) if float(threshold).is_integer() else threshold
    valid_start = datetime.combine(day, time.min, tzinfo=timezone.utc)
    valid_end = datetime.combine(day, time(23, 59, 59), tzinfo=timezone.utc)
    metadata = [
        family, city_name, state, region, 2025, variable, unit, threshold_label, operator,
        tz_name, valid_start.isoformat().replace("+00:00", "Z"),
        valid_end.isoformat().replace("+00:00", "Z"), observed, outcome,
    ]

    # Real global ensembles are initialized in multiple daily cycles. Represent
    # four forecast updates and let each hourly market quote use the latest run
    # available by its decision time. The values remain entirely synthetic.
    model_biases = [-0.28, 0.0, 0.24]
    target_logit = math.log(latent_probability / (1 - latent_probability))
    value_scales = {"temperature": 10.0, "precipitation": 0.7, "wind": 12.0, "snowfall": 4.0}
    model_runs = []
    for model_index, model_name in enumerate(MODEL_NAMES):
        forecast_logit = target_logit + model_biases[model_index] + rng.gauss(0, 0.48)
        runs = []
        for cycle_index, cycle_hour in enumerate((0, 6, 12, 18)):
            if cycle_index:
                # Forecasts tend to move toward the synthetic event's latent
                # distribution as the valid period approaches, with fresh
                # cycle-to-cycle noise so revisions are not monotonic.
                forecast_logit += 0.32 * (target_logit + model_biases[model_index] - forecast_logit) + rng.gauss(0, 0.34)
            probability = clamp(sigmoid(forecast_logit))
            value = expected_value + (probability - latent_probability) * value_scales[family]
            value += rng.gauss(0, value_scales[family] * (0.035 + 0.012 * (3 - cycle_index)))
            uncertainty = max(0.035, 0.12 - 0.014 * cycle_index + abs(rng.gauss(0, 0.012)))
            issue_at = (valid_start + timedelta(hours=cycle_hour)).isoformat().replace("+00:00", "Z")
            runs.append([
                round(probability, 5), round(value, 2), round(uncertainty, 4),
                issue_at, True, f"{model_name}_cycle_{cycle_hour:02d}z_synthetic",
            ])
        model_runs.append(runs)
    models_by_cycle = [
        [model_runs[model_index][cycle_index] for model_index in range(len(MODEL_NAMES))]
        for cycle_index in range(4)
    ]

    # The market path is hourly for the full UTC day of each daily contract.
    # A deterministic AR process creates visible intraday changes around a
    # synthetic market belief; it is not based on venue observations.
    market_target = clamp(latent_probability + rng.gauss(0, 0.07))
    midpoint = clamp(market_target + rng.gauss(0, 0.10))
    snapshots = []
    for hour in range(24):
        decision_at = valid_start + timedelta(hours=hour)
        midpoint = clamp(midpoint + 0.16 * (market_target - midpoint) + rng.gauss(0, 0.026))
        spread = rng.uniform(0.018, 0.055) + (0.012 if midpoint < 0.08 or midpoint > 0.92 else 0)
        bid = max(0.01, math.floor((midpoint - spread / 2) * 100) / 100)
        ask = min(0.99, math.ceil((midpoint + spread / 2) * 100) / 100)
        if ask <= bid:
            ask = min(0.99, bid + 0.01)
        yes_spread = round(ask - bid, 3)
        quote = [
            24 - hour, decision_at.isoformat().replace("+00:00", "Z"), 0,
            "simulated_top_of_book", round(bid, 3), round(ask, 3),
            round(1 - ask, 3), round(1 - bid, 3), yes_spread,
        ]
        latest_cycle = hour // 6
        snapshots.append([quote[1], quote, models_by_cycle[latest_cycle]])
    return [event_id, metadata, snapshots]


def build() -> dict:
    events = []
    day = START_DATE
    while day <= END_DATE:
        for family in FAMILIES:
            for city in CITIES:
                events.append(make_event(family, city, day))
        day += timedelta(days=1)

    body = {
        "meta": {
            "claim_status": "synthetic",
            "fixture_sha256": "",
            "row_count": len(events) * 24 * len(MODEL_NAMES),
            "unique_model_forecast_count": len(events) * 4 * len(MODEL_NAMES),
            "event_count": len(events),
            "snapshot_count": len(events) * 24,
            "city_count": len(CITIES),
            "family_count": len(FAMILIES),
            "years": [2025],
            "market_observations_per_contract": 24,
            "market_observation_cadence": "hourly UTC within each daily contract day",
            "model_forecast_cadence": "four synthetic runs per contract at 00, 06, 12, and 18 UTC; each market snapshot uses the latest run",
            "model_issue_cycles_utc": ["00:00", "06:00", "12:00", "18:00"],
            "model_run_availability_assumption": "synthetic runs are treated as available at their nominal cycle time; operational publication delays are not modeled",
            "models": MODEL_NAMES,
            "source_used": False,
            "empirical": False,
            "live_execution_eligible": False,
            "synthetic_generator": "generate_synthetic_2025_weather.py",
            "schema": {
                "event": ["id", "metadata", "snapshots"],
                "event_metadata": ["family", "city", "state", "region", "year", "variable", "unit", "threshold", "operator", "timezone", "valid_start_utc", "valid_end_utc", "synthetic_observed_value", "synthetic_outcome"],
                "snapshot": ["decision_at_utc", "quote", "models"],
                "quote": ["lead_hours", "quote_at_utc", "quote_age_seconds", "quote_type", "yes_bid", "yes_ask", "no_bid", "no_ask", "spread"],
                "model": ["probability", "value", "uncertainty", "issued_at_utc", "alignment_eligible", "synthetic_case"],
            },
        },
        "events": events,
    }
    canonical = json.dumps(body, separators=(",", ":"), allow_nan=False).encode()
    body["meta"]["fixture_sha256"] = hashlib.sha256(canonical).hexdigest()
    return body


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path, help="Compressed JSON destination (for example weather-data.json.gz)")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    payload = build()
    with args.output.open("wb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", compresslevel=9, mtime=0) as compressed:
            compressed.write(json.dumps(payload, separators=(",", ":"), allow_nan=False).encode())
    print(json.dumps({
        "output": str(args.output),
        "events": payload["meta"]["event_count"],
        "snapshots": payload["meta"]["snapshot_count"],
        "model_records": payload["meta"]["row_count"],
        "bytes": args.output.stat().st_size,
        "sha256": payload["meta"]["fixture_sha256"],
    }, indent=2))


if __name__ == "__main__":
    main()
