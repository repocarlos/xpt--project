"""Fixture-safe normalization for synchronized binary-market quote pairs.

This module makes no network requests. Real observations are accepted only when
the pair is matched and source-use statuses cover the requested shared analysis.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Iterable


REQUIRED_ANALYSIS_USES = ("internal_research", "raw_storage", "derivation", "team_sharing")
VENUES = ("polymarket", "kalshi")


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp must include timezone: {value!r}")
    return parsed.astimezone(timezone.utc)


def _eligible(row: dict[str, Any], pair: dict[str, Any]) -> str | None:
    origin = row.get("record_origin")
    if origin not in ("synthetic_fixture", "observed_authorized"):
        return "unknown_record_origin"
    if row.get("match_status") != "matched" or pair.get("match_status") != "matched":
        return "pair_not_matched"
    expected_id = pair.get("market_ids", {}).get(row.get("venue"))
    if expected_id and row.get("market_id") != expected_id:
        return "market_id_mismatch"
    expected_rule = pair.get("rule_versions", {}).get(row.get("venue"))
    if expected_rule and row.get("rule_version") != expected_rule:
        return "rule_version_mismatch"
    if origin == "observed_authorized":
        statuses = row.get("source_use_status", {})
        if any(statuses.get(use) != "approved" for use in REQUIRED_ANALYSIS_USES):
            return "source_use_not_approved"
    return None


def _orient_quote(row: dict[str, Any], target_outcome: str) -> tuple[float | None, float | None]:
    bid = row.get("bid_probability")
    ask = row.get("ask_probability")
    if row.get("outcome") == target_outcome:
        return bid, ask
    # The quoted outcome is the complement of our common target. Complementing
    # probabilities also swaps the sides: target bid = 1 - source ask.
    return (None if ask is None else 1.0 - ask, None if bid is None else 1.0 - bid)


def _orient_sizes(row: dict[str, Any], target_outcome: str) -> tuple[float | None, float | None]:
    liquidity = row.get("liquidity", {})
    bid_size = liquidity.get("bid_size")
    ask_size = liquidity.get("ask_size")
    if row.get("outcome") == target_outcome:
        return bid_size, ask_size
    return ask_size, bid_size


def normalize_quotes(
    rows: Iterable[dict[str, Any]],
    pairs: dict[str, dict[str, Any]],
    *,
    max_skew_seconds: float = 5.0,
) -> dict[str, Any]:
    """Return synchronized pairs, explicit exclusions, and coverage counts.

    `pairs` maps pair_id to an approved pair definition with `match_status`,
    `market_ids`, `rule_versions`, and per-venue `target_outcome` values.
    Synthetic fixtures may exercise the pipeline but remain labelled as such.
    """
    grouped: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    excluded: list[dict[str, Any]] = []
    input_count = 0

    for row in rows:
        input_count += 1
        pair_id = row.get("pair_id")
        pair = pairs.get(pair_id)
        if pair is None:
            excluded.append({"pair_id": pair_id, "venue": row.get("venue"), "reason": "unknown_pair"})
            continue
        venue = row.get("venue")
        if venue not in VENUES:
            excluded.append({"pair_id": pair_id, "venue": venue, "reason": "unknown_venue"})
            continue
        reason = _eligible(row, pair)
        if reason:
            excluded.append({"pair_id": pair_id, "venue": venue, "reason": reason})
            continue
        grouped[pair_id][venue].append(row)

    normalized: list[dict[str, Any]] = []
    for pair_id, venues in grouped.items():
        pair = pairs[pair_id]
        left = sorted(venues.get("polymarket", []), key=lambda r: _parse_utc(r["observed_at_utc"]))
        right = sorted(venues.get("kalshi", []), key=lambda r: _parse_utc(r["observed_at_utc"]))
        used_right: set[int] = set()
        target_outcome = pair.get("target_outcome", {})

        for poly in left:
            poly_event = _parse_utc(poly["event_ts_utc"])
            poly_time = _parse_utc(poly["observed_at_utc"])
            candidates = []
            for index, kalshi in enumerate(right):
                if index in used_right:
                    continue
                if _parse_utc(kalshi["event_ts_utc"]) != poly_event:
                    continue
                kalshi_time = _parse_utc(kalshi["observed_at_utc"])
                candidates.append((abs((poly_time - kalshi_time).total_seconds()), index, kalshi))

            if not candidates:
                excluded.append({"pair_id": pair_id, "venue": "polymarket", "reason": "no_synchronized_kalshi_match"})
                continue
            skew, index, kalshi = min(candidates, key=lambda item: (item[0], item[1]))
            if skew > max_skew_seconds:
                excluded.append({"pair_id": pair_id, "venue": "polymarket", "reason": "timestamp_skew"})
                continue
            used_right.add(index)

            poly_target = target_outcome.get("polymarket")
            kalshi_target = target_outcome.get("kalshi")
            if poly_target not in ("yes", "no") or kalshi_target not in ("yes", "no"):
                excluded.append({"pair_id": pair_id, "venue": "pair", "reason": "target_outcome_not_defined"})
                continue

            poly_bid, poly_ask = _orient_quote(poly, poly_target)
            kalshi_bid, kalshi_ask = _orient_quote(kalshi, kalshi_target)
            poly_bid_size, poly_ask_size = _orient_sizes(poly, poly_target)
            kalshi_bid_size, kalshi_ask_size = _orient_sizes(kalshi, kalshi_target)
            flags = []
            if poly_bid is None or poly_ask is None:
                flags.append("polymarket_one_sided_quote")
            if kalshi_bid is None or kalshi_ask is None:
                flags.append("kalshi_one_sided_quote")
            if poly_bid is None and poly_ask is None:
                flags.append("polymarket_missing_quote")
            if kalshi_bid is None and kalshi_ask is None:
                flags.append("kalshi_missing_quote")

            normalized.append({
                "pair_id": pair_id,
                "record_origin": "synthetic_fixture" if "synthetic_fixture" in (poly["record_origin"], kalshi["record_origin"]) else "observed_authorized",
                "match_status": "matched",
                "event_ts_utc": poly["event_ts_utc"],
                "polymarket_market_id": poly["market_id"],
                "kalshi_market_id": kalshi["market_id"],
                "polymarket_observed_at_utc": poly["observed_at_utc"],
                "kalshi_observed_at_utc": kalshi["observed_at_utc"],
                "time_skew_seconds": skew,
                "polymarket_bid": poly_bid,
                "polymarket_ask": poly_ask,
                "polymarket_bid_size": poly_bid_size,
                "polymarket_ask_size": poly_ask_size,
                "kalshi_bid": kalshi_bid,
                "kalshi_ask": kalshi_ask,
                "kalshi_bid_size": kalshi_bid_size,
                "kalshi_ask_size": kalshi_ask_size,
                "quality_flags": flags,
                "rule_versions": {"polymarket": poly["rule_version"], "kalshi": kalshi["rule_version"]},
                "source_references": {"polymarket": poly["provenance"]["source_reference"], "kalshi": kalshi["provenance"]["source_reference"]},
            })

        for index in range(len(right)):
            if index not in used_right:
                excluded.append({"pair_id": pair_id, "venue": "kalshi", "reason": "unpaired_kalshi_observation"})

    reasons = Counter(item["reason"] for item in excluded)
    return {
        "schema_version": 1,
        "pairs": normalized,
        "excluded": excluded,
        "coverage": {
            "input_observations": input_count,
            "normalized_pairs": len(normalized),
            "excluded_observations": len(excluded),
            "exclusions_by_reason": dict(sorted(reasons.items())),
            "quality_flag_counts": dict(sorted(Counter(flag for item in normalized for flag in item["quality_flags"]).items())),
        },
    }
