"""Track record: when the market said p, how often did it happen?

Input is one row per (contract, decision time) with the YES bid/ask at that
time and the settled result. Optional ``forecast_probability`` lets the same
table score NBM. Output, per lead time:

* reliability bins: mean price vs observed frequency, with a 95% Wilson interval;
* Brier score  B = (1/N) * sum_i (p_i - y_i)^2  for market midpoints (and forecast);
* longshot check: average result minus price for contracts under 10c, a
  well-documented retail cost in betting and prediction markets.

Nothing here needs network access; ``fetch_kalshi`` produces the input CSV.
"""
from __future__ import annotations

import csv
import math
from collections import defaultdict
from pathlib import Path
from typing import Iterable, Optional

BIN_EDGES = [0, 0.05, 0.15, 0.3, 0.5, 0.7, 0.85, 0.95, 1.0000001]


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def _f(value) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def load_rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def score(rows: Iterable[dict]) -> dict:
    by_lead: dict[str, list[dict]] = defaultdict(list)
    events = set()
    for row in rows:
        bid, ask, result = _f(row.get("yes_bid")), _f(row.get("yes_ask")), (row.get("result") or "").lower()
        if bid is None or ask is None or result not in {"yes", "no"}:
            continue
        mid = (bid + ask) / 2
        by_lead[row.get("lead", "all")].append({
            "price": mid, "y": 1 if result == "yes" else 0,
            "forecast": _f(row.get("forecast_probability")),
            "event": row.get("event_ticker", ""),
        })
        events.add(row.get("event_ticker", ""))
    leads = []
    for lead, items in sorted(by_lead.items()):
        bins = []
        for lo, hi in zip(BIN_EDGES, BIN_EDGES[1:]):
            members = [i for i in items if lo <= i["price"] < hi]
            if not members:
                continue
            hits = sum(i["y"] for i in members)
            ci = wilson(hits, len(members))
            bins.append({"price_low": lo, "price_high": min(hi, 1.0),
                         "mean_price": sum(i["price"] for i in members) / len(members),
                         "frequency": hits / len(members), "ci_low": ci[0], "ci_high": ci[1],
                         "n": len(members)})
        brier = sum((i["price"] - i["y"]) ** 2 for i in items) / len(items)
        with_f = [i for i in items if i["forecast"] is not None]
        f_brier = (sum((i["forecast"] - i["y"]) ** 2 for i in with_f) / len(with_f)) if with_f else None
        m_brier_paired = (sum((i["price"] - i["y"]) ** 2 for i in with_f) / len(with_f)) if with_f else None
        longshots = [i for i in items if i["price"] < 0.10]
        leads.append({
            "lead": lead, "n": len(items), "events": len({i['event'] for i in items}),
            "brier_market": brier, "brier_forecast": f_brier, "brier_market_paired": m_brier_paired,
            "n_forecast": len(with_f), "bins": bins,
            "longshot_n": len(longshots),
            "longshot_mean_price": (sum(i["price"] for i in longshots) / len(longshots)) if longshots else None,
            "longshot_frequency": (sum(i["y"] for i in longshots) / len(longshots)) if longshots else None,
        })
    return {"n_events": len(events - {""}), "leads": leads}
