"""Summarize coverage and quality of a daily_spy_history.py output directory."""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def quantiles(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"min": None, "p25": None, "median": None, "p75": None, "max": None}
    values = sorted(values)

    def at(fraction: float) -> float:
        pos = (len(values) - 1) * fraction
        lower = int(pos)
        upper = min(lower + 1, len(values) - 1)
        weight = pos - lower
        return values[lower] * (1 - weight) + values[upper] * weight

    return {
        "min": values[0],
        "p25": at(0.25),
        "median": statistics.median(values),
        "p75": at(0.75),
        "max": values[-1],
    }


def summarize(root: Path) -> dict[str, Any]:
    events = read_csv(root / "events.csv")
    contracts = read_csv(root / "contracts.csv")
    snapshots = read_csv(root / "snapshots.csv")
    points = read_csv(root / "history_points.csv")

    found = [row for row in events if row.get("event_found", "").lower() == "true"]
    found_dates = [row["session_date"] for row in found]
    contracts_by_date = Counter(row["session_date"] for row in contracts)
    status_counts = Counter(row.get("snapshot_status") or "unknown" for row in snapshots)
    ages = [float(row["selected_point_age_seconds"]) for row in snapshots if row.get("selected_point_age_seconds")]
    zero_volume = sum(
        1 for row in contracts
        if row.get("market_volume_cumulative") not in (None, "") and float(row["market_volume_cumulative"]) == 0
    )
    event_volumes = [float(row["event_volume_cumulative"]) for row in found if row.get("event_volume_cumulative")]
    source_counts = Counter(row.get("resolution_source") or "missing" for row in found)

    rule_checks = Counter()
    for row in contracts:
        rule = (row.get("rule") or "").lower()
        checks = {
            "mentions_pyth": "pyth" in rule,
            "strict_equality_resolves_no": "exactly equal" in rule and '"no"' in rule,
            "terminal_regular_session_close": "final minute" in rule and "regular trading hours" in rule,
            "fallback_documented": "last valid pyth price" in rule,
            "no_trade_day_rule_documented": "does not trade at all" in rule,
        }
        for key, passed in checks.items():
            rule_checks[key] += int(passed)

    by_date: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for row in snapshots:
        if row.get("yes_price") not in (None, "") and row.get("strike") not in (None, "") and row.get("snapshot_status") == "usable":
            by_date[row["session_date"]].append((float(row["strike"]), float(row["yes_price"])))
    adjacent_pairs = 0
    upward_steps = 0
    monotone_curves = 0
    for rows in by_date.values():
        rows.sort(key=lambda item: item[0])
        pairs = list(zip(rows, rows[1:]))
        adjacent_pairs += len(pairs)
        upward_steps += sum(right[1] > left[1] for left, right in pairs)
        monotone_curves += int(all(right[1] <= left[1] for left, right in pairs))

    sizes = Counter(contracts_by_date.values())
    return {
        "analysis": "polymarket_spy_daily_close_above_quality_summary",
        "events_found": len(found),
        "events_missing_or_failed": len(events) - len(found),
        "sessions_with_event": len(set(found_dates)),
        "contracts": len(contracts),
        "markets_per_session_distribution": {str(key): value for key, value in sorted(sizes.items())},
        "snapshot_rows": len(snapshots),
        "snapshot_status_counts": dict(status_counts),
        "snapshot_age_seconds": quantiles(ages),
        "history_point_rows_in_window": len(points),
        "resolution_source_counts": dict(source_counts),
        "rule_check_counts_out_of_contract_rows": dict(rule_checks),
        "zero_cumulative_volume_contracts": zero_volume,
        "event_cumulative_volume": quantiles(event_volumes),
        "adjacent_strike_comparisons": adjacent_pairs,
        "upward_yes_price_steps_as_strike_increases": upward_steps,
        "upward_step_fraction": upward_steps / adjacent_pairs if adjacent_pairs else None,
        "fully_nonincreasing_curves": monotone_curves,
        "curves_with_usable_prices": len(by_date),
        "historical_bid_ask_or_depth_available": False,
        "interpretation": "Historical sampled prices describe an indicative terminal-threshold curve only. Non-monotone raw curves and the absence of historical order books prevent executable quote bounds or a tradeability conclusion.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = summarize(args.input_dir)
    content = json.dumps(result, indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(content + "\n", encoding="utf-8")
    print(content)


if __name__ == "__main__":
    main()
