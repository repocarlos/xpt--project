"""Collect price-only Polymarket history for daily SPY close-above events.

This is a research feasibility tool, not an order-book recorder. It records
historical YES price points and explicitly leaves bid/ask/depth unavailable.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import time as time_module
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable
from zoneinfo import ZoneInfo

import requests

NY = ZoneInfo("America/New_York")
UTC = timezone.utc
GAMMA_EVENTS = "https://gamma-api.polymarket.com/events"
CLOB_HISTORY = "https://clob.polymarket.com/prices-history"
USER_AGENT = "XPT Agent support@xpt.ai"
HOLIDAYS = {date(2026, 9, 7), date(2026, 11, 26)}
EARLY_CLOSE = {date(2026, 11, 27): time(13, 0)}
STRIKE_RE = re.compile(r"\$\s*([\d,]+(?:\.\d+)?)")


def candidate_sessions(start: date, end: date) -> list[date]:
    """Weekday session candidates, excluding the known US equity holidays."""
    if end < start:
        raise ValueError("end must not precede start")
    days: list[date] = []
    current = start
    while current <= end:
        if current.weekday() < 5 and current not in HOLIDAYS:
            days.append(current)
        current += timedelta(days=1)
    return days


def event_slug(session_date: date) -> str:
    return f"spy-closes-above-on-{session_date.strftime('%B').lower()}-{session_date.day}-{session_date.year}"


def snapshot_target(session_date: date) -> datetime:
    """Return 15 minutes before the regular-session close in New York time."""
    close = EARLY_CLOSE.get(session_date, time(16, 0))
    local_close = datetime.combine(session_date, close, tzinfo=NY)
    return local_close - timedelta(minutes=15)


def epoch_seconds(value: datetime) -> int:
    if value.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    return int(value.astimezone(UTC).timestamp())


def parse_json_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else []
    return []


def market_yes_token(market: dict[str, Any]) -> str | None:
    outcomes = parse_json_list(market.get("outcomes"))
    tokens = parse_json_list(market.get("clobTokenIds"))
    for index, outcome in enumerate(outcomes):
        if str(outcome).strip().lower() == "yes" and index < len(tokens):
            return str(tokens[index])
    return None


def parse_strike(market: dict[str, Any]) -> float | None:
    text = " ".join(str(market.get(key) or "") for key in ("question", "groupItemTitle", "description"))
    match = STRIKE_RE.search(text)
    return float(match.group(1).replace(",", "")) if match else None


def latest_snapshot_point(points: Iterable[dict[str, Any]], target: datetime, max_age_seconds: int = 900) -> dict[str, Any]:
    """Choose the latest point at/before target and label stale or missing data."""
    target_epoch = epoch_seconds(target)
    eligible = []
    for point in points:
        try:
            stamp = int(point["t"])
            price = float(point["p"])
        except (KeyError, TypeError, ValueError):
            continue
        if stamp <= target_epoch:
            eligible.append((stamp, price))
    if not eligible:
        return {"price": None, "point_epoch": None, "age_seconds": None, "snapshot_status": "missing"}
    stamp, price = max(eligible, key=lambda item: item[0])
    age = target_epoch - stamp
    return {
        "price": price,
        "point_epoch": stamp,
        "age_seconds": age,
        "snapshot_status": "usable" if age <= max_age_seconds else "stale",
    }


def _get_json(url: str, params: dict[str, Any], session: requests.Session, retries: int = 4) -> Any:
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            response = session.get(url, params=params, timeout=30)
            if response.status_code == 429 or response.status_code >= 500:
                time_module.sleep(min(2**attempt, 8))
                continue
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            if attempt + 1 < retries:
                time_module.sleep(min(2**attempt, 8))
    raise RuntimeError(f"GET {url} failed after {retries} tries: {last_error}")


def fetch_event(session_date: date) -> dict[str, Any] | None:
    with requests.Session() as session:
        session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        data = _get_json(GAMMA_EVENTS, {"slug": event_slug(session_date)}, session)
    if not isinstance(data, list) or not data:
        return None
    return data[0]


def fetch_history(token_id: str, target: datetime) -> list[dict[str, Any]]:
    end_ts = epoch_seconds(target)
    params = {
        "market": token_id,
        "startTs": end_ts - 900,
        "endTs": end_ts,
        "fidelity": 1,
    }
    with requests.Session() as session:
        session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        data = _get_json(CLOB_HISTORY, params, session)
    history = data.get("history", []) if isinstance(data, dict) else []
    return history if isinstance(history, list) else []


def _iso_utc(epoch: int | None) -> str | None:
    return datetime.fromtimestamp(epoch, UTC).isoformat().replace("+00:00", "Z") if epoch is not None else None


def _write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def collect(start: date, end: date, output_dir: Path, max_workers: int = 4) -> dict[str, Any]:
    sessions = candidate_sessions(start, end)
    event_rows: list[dict[str, Any]] = []
    contract_rows: list[dict[str, Any]] = []
    point_rows: list[dict[str, Any]] = []
    snapshot_rows: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    retrieval_started = datetime.now(UTC).isoformat().replace("+00:00", "Z")

    discovered: list[tuple[date, dict[str, Any]]] = []
    for session_date in sessions:
        try:
            event = fetch_event(session_date)
            if event is None:
                event_rows.append({"session_date": session_date.isoformat(), "event_slug": event_slug(session_date), "event_found": False})
                continue
            discovered.append((session_date, event))
            event_rows.append({
                "session_date": session_date.isoformat(),
                "event_slug": event.get("slug") or event_slug(session_date),
                "event_id": event.get("id"),
                "event_title": event.get("title"),
                "event_found": True,
                "start_date": event.get("startDate"),
                "end_date": event.get("endDate"),
                "resolution_source": event.get("resolutionSource"),
                "event_volume_cumulative": event.get("volume"),
                "market_count": len(event.get("markets") or []),
                "rule_excerpt": (event.get("markets") or [{}])[0].get("description", "")[:500],
                "api": GAMMA_EVENTS,
            })
        except Exception as exc:  # retain discovery failures as explicit rows
            errors.append({"session_date": session_date.isoformat(), "stage": "gamma", "error": repr(exc)})
            event_rows.append({"session_date": session_date.isoformat(), "event_slug": event_slug(session_date), "event_found": False, "error": repr(exc)})

    jobs: list[tuple[date, dict[str, Any], dict[str, Any], str, datetime]] = []
    for session_date, event in discovered:
        target = snapshot_target(session_date)
        markets = event.get("markets") or []
        for market in markets:
            yes_token = market_yes_token(market)
            strike = parse_strike(market)
            contract_rows.append({
                "session_date": session_date.isoformat(),
                "event_slug": event.get("slug"),
                "market_id": market.get("id"),
                "market_slug": market.get("slug"),
                "question": market.get("question"),
                "strike": strike,
                "yes_token_id": yes_token,
                "resolution_source": market.get("resolutionSource") or event.get("resolutionSource"),
                "rule": market.get("description"),
                "market_volume_cumulative": market.get("volumeNum", market.get("volume")),
                "final_outcome_prices": market.get("outcomePrices"),
                "payout_type": "binary_yes_no",
                "pm_historical_bid_ask_available": False,
                "pm_historical_depth_available": False,
                "snapshot_target_local": target.isoformat(),
                "snapshot_target_utc": target.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            })
            if yes_token:
                jobs.append((session_date, event, market, yes_token, target))

    history_results: dict[tuple[str, str], list[dict[str, Any]]] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(fetch_history, token_id, target): (session_date, event, market, token_id, target)
            for session_date, event, market, token_id, target in jobs
        }
        for future in as_completed(futures):
            session_date, event, market, token_id, target = futures[future]
            key = (session_date.isoformat(), str(market.get("id")))
            try:
                points = future.result()
                history_results[key] = points
                strike = parse_strike(market)
                for point in points:
                    try:
                        stamp = int(point["t"])
                        price = float(point["p"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    point_rows.append({
                        "session_date": session_date.isoformat(),
                        "event_slug": event.get("slug"),
                        "market_id": market.get("id"),
                        "strike": strike,
                        "yes_token_id": token_id,
                        "point_epoch": stamp,
                        "point_time_utc": _iso_utc(stamp),
                        "yes_price": price,
                        "api": CLOB_HISTORY,
                        "historical_bid_ask_available": False,
                        "historical_depth_available": False,
                    })
            except Exception as exc:
                errors.append({"session_date": session_date.isoformat(), "stage": "history", "market_id": str(market.get("id")), "error": repr(exc)})
                history_results[key] = []

    for session_date, event, market, token_id, target in jobs:
        key = (session_date.isoformat(), str(market.get("id")))
        points = history_results.get(key, [])
        selected = latest_snapshot_point(points, target)
        snapshot_rows.append({
            "session_date": session_date.isoformat(),
            "event_slug": event.get("slug"),
            "market_id": market.get("id"),
            "market_slug": market.get("slug"),
            "strike": parse_strike(market),
            "yes_token_id": token_id,
            "target_local": target.isoformat(),
            "target_utc": target.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            "selected_point_epoch": selected["point_epoch"],
            "selected_point_time_utc": _iso_utc(selected["point_epoch"]),
            "selected_point_age_seconds": selected["age_seconds"],
            "yes_price": selected["price"],
            "snapshot_status": selected["snapshot_status"],
            "history_points_in_15m_window": len(points),
            "market_volume_cumulative": market.get("volumeNum", market.get("volume")),
            "historical_bid_ask_available": False,
            "historical_depth_available": False,
        })

    sessions_with_event = {row["session_date"] for row in event_rows if row.get("event_found")}
    usable = [row for row in snapshot_rows if row["snapshot_status"] == "usable"]
    stale = [row for row in snapshot_rows if row["snapshot_status"] == "stale"]
    missing = [row for row in snapshot_rows if row["snapshot_status"] == "missing"]
    upward_steps = 0
    upward_events: dict[str, int] = {}
    for session_date in sorted({row["session_date"] for row in usable}):
        rows = sorted((row for row in usable if row["session_date"] == session_date and row["strike"] is not None), key=lambda row: row["strike"])
        count = sum(1 for left, right in zip(rows, rows[1:]) if right["yes_price"] > left["yes_price"])
        upward_steps += count
        upward_events[session_date] = count

    output_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(output_dir / "events.csv", event_rows, ["session_date", "event_slug", "event_id", "event_title", "event_found", "start_date", "end_date", "resolution_source", "event_volume_cumulative", "market_count", "rule_excerpt", "api", "error"])
    _write_csv(output_dir / "contracts.csv", contract_rows, ["session_date", "event_slug", "market_id", "market_slug", "question", "strike", "yes_token_id", "resolution_source", "rule", "market_volume_cumulative", "final_outcome_prices", "payout_type", "pm_historical_bid_ask_available", "pm_historical_depth_available", "snapshot_target_local", "snapshot_target_utc"])
    _write_csv(output_dir / "history_points.csv", point_rows, ["session_date", "event_slug", "market_id", "strike", "yes_token_id", "point_epoch", "point_time_utc", "yes_price", "api", "historical_bid_ask_available", "historical_depth_available"])
    _write_csv(output_dir / "snapshots.csv", snapshot_rows, ["session_date", "event_slug", "market_id", "market_slug", "strike", "yes_token_id", "target_local", "target_utc", "selected_point_epoch", "selected_point_time_utc", "selected_point_age_seconds", "yes_price", "snapshot_status", "history_points_in_15m_window", "market_volume_cumulative", "historical_bid_ask_available", "historical_depth_available"])

    summary = {
        "dataset": "polymarket_spy_daily_close_above_price_history",
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "retrieved_at_utc": retrieval_started,
        "sources": {"discovery": GAMMA_EVENTS, "price_history": CLOB_HISTORY},
        "headers": {"user_agent": USER_AGENT},
        "session_candidates": len(sessions),
        "sessions_with_event": len(sessions_with_event),
        "events_found": sum(1 for row in event_rows if row.get("event_found")),
        "events_missing_or_failed": sum(1 for row in event_rows if not row.get("event_found")),
        "contracts_discovered": len(contract_rows),
        "yes_token_histories_requested": len(jobs),
        "history_point_rows": len(point_rows),
        "snapshot_rows": len(snapshot_rows),
        "snapshot_status_counts": {"usable": len(usable), "stale": len(stale), "missing": len(missing)},
        "upward_adjacent_yes_price_steps": upward_steps,
        "upward_steps_by_session": upward_events,
        "cumulative_volume_is_not_snapshot_liquidity": True,
        "historical_bid_ask_depth_size_available": False,
        "errors": errors,
        "data_use_basis": "User-stated educational dashboard use; recorded as a representation, not an independent legal determination.",
        "storage_note": "No listed-options data included. Retain and share only under the approved source-use and storage policy.",
    }
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    files = {}
    for path in sorted(output_dir.glob("*.csv")) + [output_dir / "summary.json"]:
        files[path.name] = {
            "size_bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    manifest = {
        "schema_version": "1.0.0",
        "dataset": summary["dataset"],
        "retrieved_at_utc": retrieval_started,
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "collection_method": "Gamma event discovery plus CLOB YES-token price-history endpoint; latest point at/before 15 minutes before session close.",
        "timezone": "America/New_York",
        "max_snapshot_age_seconds": 900,
        "rights_basis": summary["data_use_basis"],
        "files": files,
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2026-08-03", help="inclusive ISO date")
    parser.add_argument("--end", default="2026-11-30", help="inclusive ISO date")
    parser.add_argument("--output", type=Path, default=Path("data/spy_daily_history"))
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    summary = collect(date.fromisoformat(args.start), date.fromisoformat(args.end), args.output, args.workers)
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
