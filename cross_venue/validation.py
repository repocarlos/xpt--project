"""Event-grouped validation helpers; synthetic records are never evidence."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from math import sqrt
from statistics import StatisticsError, mean, stdev, correlation
from typing import Any, Iterable


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp must include timezone: {value!r}")
    return parsed.astimezone(timezone.utc)


def event_temporal_split(records: Iterable[dict[str, Any]], *, test_fraction: float = 0.25) -> dict[str, Any]:
    """Split whole event groups chronologically; correlated rows stay together."""
    if not 0 < test_fraction < 1:
        raise ValueError("test_fraction must be between 0 and 1")
    rows = list(records)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        event_group = row.get("event_group_id")
        if not event_group:
            raise ValueError("each resolved row requires event_group_id")
        grouped[event_group].append(row)

    ordered = sorted(
        grouped,
        key=lambda event_group: max(_parse_utc(row["resolved_at_utc"]) for row in grouped[event_group]),
    )
    if len(ordered) < 2:
        return {"train": [], "test": rows, "train_event_groups": [], "test_event_groups": ordered, "status": "insufficient_event_groups"}
    cut = max(1, min(len(ordered) - 1, int(len(ordered) * (1 - test_fraction))))
    train_groups, test_groups = ordered[:cut], ordered[cut:]
    train = [row for group in train_groups for row in grouped[group]]
    test = [row for group in test_groups for row in grouped[group]]
    return {
        "train": train,
        "test": test,
        "train_event_groups": train_groups,
        "test_event_groups": test_groups,
        "status": "split",
    }


def _calibration_summary(group_rows: list[dict[str, Any]], venue: str, bins: int = 5) -> dict[str, Any]:
    points = []
    by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in group_rows:
        by_group[row["event_group_id"]].append(row)
    for group, rows in by_group.items():
        prediction = mean(float(row[f"p_{venue}"]) for row in rows)
        observed = mean(float(row["outcome"]) for row in rows)
        points.append({"event_group_id": group, "prediction": prediction, "observed": observed})
    buckets: list[list[dict[str, Any]]] = [[] for _ in range(bins)]
    for point in points:
        index = min(bins - 1, int(point["prediction"] * bins))
        buckets[index].append(point)
    output = []
    ece = 0.0
    total = len(points)
    for index, bucket in enumerate(buckets):
        if not bucket:
            continue
        forecast = mean(p["prediction"] for p in bucket)
        observed = mean(p["observed"] for p in bucket)
        ece += len(bucket) / total * abs(forecast - observed)
        output.append({"bin": index, "event_groups": len(bucket), "mean_forecast": forecast, "observed_frequency": observed})
    return {"event_groups": total, "expected_calibration_error": ece if total else None, "bins": output}


def score_resolved_events(
    records: Iterable[dict[str, Any]],
    *,
    test_fraction: float = 0.25,
    minimum_test_event_groups: int = 10,
) -> dict[str, Any]:
    """Report event-clustered Brier/calibration with uncertainty and sample gates."""
    rows = list(records)
    if not rows:
        return {"status": "no_resolved_events", "train_event_groups": 0, "test_event_groups": 0}
    for row in rows:
        if row.get("record_origin") not in ("synthetic_fixture", "observed_authorized"):
            raise ValueError("record_origin must be synthetic_fixture or observed_authorized")
        if row.get("match_status") != "matched":
            raise ValueError("outcome scoring requires a matched pair")
        if row.get("record_origin") == "observed_authorized":
            statuses = row.get("source_use_status", {})
            required_uses = ("internal_research", "raw_storage", "derivation", "team_sharing")
            if any(statuses.get(use) != "approved" for use in required_uses):
                raise ValueError("observed outcome row lacks approval for required analysis uses")
        if row.get("outcome") not in (0, 1, 0.0, 1.0):
            raise ValueError("outcome must be binary 0/1")
        for field in ("p_polymarket", "p_kalshi"):
            if not 0 <= float(row[field]) <= 1:
                raise ValueError(f"{field} must be in [0, 1]")

    split = event_temporal_split(rows, test_fraction=test_fraction)
    train, test = split["train"], split["test"]
    train_groups = split["train_event_groups"]
    test_groups = split["test_event_groups"]
    overlap = set(train_groups) & set(test_groups)
    if overlap:
        raise AssertionError(f"event leakage across split: {sorted(overlap)}")
    if not train or not test:
        return {
            "status": "insufficient_event_groups",
            "train_event_groups": len(train_groups),
            "test_event_groups": len(test_groups),
            "event_group_overlap": False,
        }

    train_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    test_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in train:
        train_by_group[row["event_group_id"]].append(row)
    for row in test:
        test_by_group[row["event_group_id"]].append(row)
    prior = mean(mean(float(row["outcome"]) for row in group_rows) for group_rows in train_by_group.values())

    group_scores = []
    for group in test_groups:
        group_rows = test_by_group[group]
        outcomes = [float(row["outcome"]) for row in group_rows]
        group_scores.append({
            "event_group_id": group,
            "polymarket_brier": mean((float(row["p_polymarket"]) - float(row["outcome"])) ** 2 for row in group_rows),
            "kalshi_brier": mean((float(row["p_kalshi"]) - float(row["outcome"])) ** 2 for row in group_rows),
            "prior_baseline_brier": mean((prior - outcome) ** 2 for outcome in outcomes),
        })
    differences = [score["polymarket_brier"] - score["kalshi_brier"] for score in group_scores]
    difference_mean = mean(differences)
    se = stdev(differences) / sqrt(len(differences)) if len(differences) > 1 else None
    synthetic = any(row.get("record_origin") == "synthetic_fixture" for row in rows)
    adequate = len(test_groups) >= minimum_test_event_groups
    status = "synthetic_demonstration_only" if synthetic else ("out_of_sample_descriptive" if adequate else "insufficient_sample")

    return {
        "status": status,
        "sample_adequate": adequate and not synthetic,
        "train_event_groups": len(train_groups),
        "test_event_groups": len(test_groups),
        "train_records": len(train),
        "test_records": len(test),
        "event_group_overlap": False,
        "train_period_start_utc": min(row["resolved_at_utc"] for row in train),
        "train_period_end_utc": max(row["resolved_at_utc"] for row in train),
        "test_period_start_utc": min(row["resolved_at_utc"] for row in test),
        "test_period_end_utc": max(row["resolved_at_utc"] for row in test),
        "training_prior": prior,
        "mean_test_brier": {
            "polymarket": mean(score["polymarket_brier"] for score in group_scores),
            "kalshi": mean(score["kalshi_brier"] for score in group_scores),
            "training_prior_baseline": mean(score["prior_baseline_brier"] for score in group_scores),
        },
        "polymarket_minus_kalshi_brier": difference_mean,
        "difference_95pct_normal_interval": None if se is None else [difference_mean - 1.96 * se, difference_mean + 1.96 * se],
        "calibration": {
            "polymarket": _calibration_summary(test, "polymarket"),
            "kalshi": _calibration_summary(test, "kalshi"),
        },
        "group_scores": group_scores,
        "warning": "Synthetic records are demonstrations only; event-group counts are independent-unit counts, not row counts.",
    }


def summarize_gap_persistence(gap_rows: Iterable[dict[str, Any]], *, minimum_absolute_gap: float) -> dict[str, Any]:
    rows = sorted(
        (row for row in gap_rows if row.get("signed_mid_gap") is not None),
        key=lambda row: _parse_utc(row["observed_at_utc"]),
    )
    if minimum_absolute_gap < 0:
        raise ValueError("minimum_absolute_gap must be non-negative")
    if not rows:
        return {"status": "no_gap_observations", "observation_count": 0}
    gaps = [float(row["signed_mid_gap"]) for row in rows]
    signs = [1 if gap > 0 else -1 if gap < 0 else 0 for gap in gaps]
    nonzero = [sign for sign in signs if sign]
    sign_changes = sum(left != right for left, right in zip(nonzero, nonzero[1:]))
    above = sum(abs(gap) >= minimum_absolute_gap for gap in gaps)
    duration = (_parse_utc(rows[-1]["observed_at_utc"]) - _parse_utc(rows[0]["observed_at_utc"])).total_seconds()
    return {
        "status": "descriptive" if len(rows) >= 3 else "insufficient_sample",
        "record_origin": "synthetic_fixture" if any(row.get("record_origin") == "synthetic_fixture" for row in rows) else "observed_authorized",
        "observation_count": len(rows),
        "observed_span_seconds": duration,
        "fraction_above_threshold": above / len(rows),
        "sign_changes": sign_changes,
        "minimum_absolute_gap": minimum_absolute_gap,
    }


def lead_lag_diagnostics(
    polymarket_changes: Iterable[float],
    kalshi_changes: Iterable[float],
    *,
    max_lag: int = 3,
    minimum_observations: int = 20,
    liquidity_controlled: bool = False,
) -> dict[str, Any]:
    """Estimate lag correlations only with adequate aligned changes.

    A leading-venue interpretation is withheld unless the caller confirms
    liquidity controls; returned lags are observation steps, not seconds.
    """
    poly, kalshi = list(polymarket_changes), list(kalshi_changes)
    if len(poly) != len(kalshi):
        raise ValueError("change series must be synchronized and equal length")
    correlations = []
    for lag in range(-max_lag, max_lag + 1):
        if lag > 0:
            left, right = poly[:-lag], kalshi[lag:]
        elif lag < 0:
            left, right = poly[-lag:], kalshi[:lag]
        else:
            left, right = poly, kalshi
        if len(left) < minimum_observations:
            continue
        try:
            value = correlation(left, right)
        except (StatisticsError, ZeroDivisionError):
            value = None
        correlations.append({"lag_steps": lag, "observations": len(left), "correlation": value})
    if not correlations:
        return {"status": "insufficient_sample", "correlations": [], "leading_venue_claim": None}
    return {
        "status": "controlled_descriptive" if liquidity_controlled else "uncontrolled_descriptive",
        "correlations": correlations,
        "leading_venue_claim": None if not liquidity_controlled else "requires interpretation and robustness review",
    }


def sensitivity_analysis(
    records: Iterable[dict[str, Any]],
    *,
    max_skew_seconds: Iterable[float],
    excluded_quality_flags: Iterable[Iterable[str]] = ((),),
    minimum_test_event_groups: int = 10,
) -> dict[str, Any]:
    """Re-score under quote-skew and quality-exclusion policies.

    Rows missing a skew are excluded from a skew-limited scenario rather than
    silently treated as synchronized.
    """
    rows = list(records)
    scenarios = []
    for skew_limit in max_skew_seconds:
        for flags in excluded_quality_flags:
            flags = set(flags)
            included = [
                row for row in rows
                if row.get("time_skew_seconds") is not None
                and row["time_skew_seconds"] <= skew_limit
                and not (flags & set(row.get("quality_flags", [])))
            ]
            scored = score_resolved_events(included, minimum_test_event_groups=minimum_test_event_groups)
            scenarios.append({
                "max_skew_seconds": skew_limit,
                "excluded_quality_flags": sorted(flags),
                "included_records": len(included),
                "excluded_records": len(rows) - len(included),
                "result": scored,
            })
    return {"status": "synthetic_demonstration_only" if any(r.get("record_origin") == "synthetic_fixture" for r in rows) else "sensitivity_analysis", "scenarios": scenarios}
