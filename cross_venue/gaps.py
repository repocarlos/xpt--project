"""Purpose-separated discrepancy metrics for normalized paired quotes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp must include timezone: {value!r}")
    return parsed.astimezone(timezone.utc)


def _mid(bid: float | None, ask: float | None) -> float | None:
    return None if bid is None or ask is None else (bid + ask) / 2.0


def _cross_margin(sell_bid: float | None, buy_ask: float | None) -> float | None:
    return None if sell_bid is None or buy_ask is None else sell_bid - buy_ask


def compute_gap_metrics(
    pair: dict[str, Any],
    *,
    as_of_utc: str | None = None,
    max_quote_age_seconds: float | None = None,
) -> dict[str, Any]:
    """Compute descriptive mid gaps and gross crossing margins.

    Gross margins exclude fees, settlement/basis risk, capacity, and user access.
    Staleness is only assessed when both an as-of time and threshold are given.
    """
    p_bid, p_ask = pair.get("polymarket_bid"), pair.get("polymarket_ask")
    k_bid, k_ask = pair.get("kalshi_bid"), pair.get("kalshi_ask")
    p_mid, k_mid = _mid(p_bid, p_ask), _mid(k_bid, k_ask)
    signed = None if p_mid is None or k_mid is None else p_mid - k_mid
    flags = list(pair.get("quality_flags", []))

    p_spread = None if p_bid is None or p_ask is None else p_ask - p_bid
    k_spread = None if k_bid is None or k_ask is None else k_ask - k_bid
    poly_buy_kalshi_sell = _cross_margin(k_bid, p_ask)
    kalshi_buy_poly_sell = _cross_margin(p_bid, k_ask)
    sizes = [pair.get(name) for name in (
        "polymarket_bid_size", "polymarket_ask_size", "kalshi_bid_size", "kalshi_ask_size"
    )]
    visible_sizes = [size for size in sizes if size is not None]
    min_visible_size = min(visible_sizes) if len(visible_sizes) == 4 else None
    if min_visible_size is None:
        flags.append("liquidity_unavailable_or_incomplete")
    elif min_visible_size <= 0:
        flags.append("no_visible_top_of_book_depth")

    if as_of_utc is None or max_quote_age_seconds is None:
        flags.append("staleness_unassessed")
        poly_age = kalshi_age = None
    else:
        as_of = _parse_utc(as_of_utc)
        poly_age = (as_of - _parse_utc(pair["polymarket_observed_at_utc"])).total_seconds()
        kalshi_age = (as_of - _parse_utc(pair["kalshi_observed_at_utc"])).total_seconds()
        if poly_age < 0 or kalshi_age < 0:
            flags.append("observation_after_as_of")
        if poly_age > max_quote_age_seconds:
            flags.append("polymarket_stale")
        if kalshi_age > max_quote_age_seconds:
            flags.append("kalshi_stale")

    return {
        "pair_id": pair["pair_id"],
        "record_origin": pair["record_origin"],
        "event_ts_utc": pair["event_ts_utc"],
        "polymarket_mid": p_mid,
        "kalshi_mid": k_mid,
        "signed_mid_gap": signed,
        "absolute_mid_gap": None if signed is None else abs(signed),
        "polymarket_spread": p_spread,
        "kalshi_spread": k_spread,
        "gross_margin_buy_polymarket_sell_kalshi": poly_buy_kalshi_sell,
        "gross_margin_buy_kalshi_sell_polymarket": kalshi_buy_poly_sell,
        "polymarket_quote_age_seconds": poly_age,
        "kalshi_quote_age_seconds": kalshi_age,
        "min_visible_top_of_book_size": min_visible_size,
        "time_skew_seconds": pair["time_skew_seconds"],
        "quality_flags": sorted(set(flags)),
        "label": "synthetic demonstration only" if pair["record_origin"] == "synthetic_fixture" else "observed quote comparison",
    }


def rank_by_absolute_mid_gap(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rank descriptive gap rows while keeping liquidity and quality visible."""
    return sorted(
        (row for row in rows if row.get("absolute_mid_gap") is not None),
        key=lambda row: (-row["absolute_mid_gap"], row["pair_id"], row["event_ts_utc"]),
    )
