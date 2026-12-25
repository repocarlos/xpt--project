"""Read a ladder of temperature-range contracts as one probability distribution.

Each contract in an event ("59° or below", "60° to 61°", ...) is a separate
order book. Their YES midpoints rarely sum to exactly 100%; the excess (the
*overround*) is partly spread and partly stale quotes. Dividing by the sum
gives a coherent distribution that a reader can summarise as "most likely
range" and "80% range". The raw prices are always kept alongside.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Iterable, Optional


@dataclass
class Bin:
    ticker: str
    label: str
    low: Optional[int]   # inclusive lowest reported whole degree; None = open below
    high: Optional[int]  # inclusive highest reported whole degree; None = open above
    yes_bid: Optional[float]
    yes_ask: Optional[float]
    volume_24h: Optional[float] = None
    open_interest: Optional[float] = None
    ask_size: Optional[float] = None
    rules: str = ""
    result: str = ""
    implied: Optional[float] = field(default=None)  # normalised probability

    @property
    def mid(self) -> Optional[float]:
        if self.yes_bid is None or self.yes_ask is None:
            return None
        return (self.yes_bid + self.yes_ask) / 2

    @property
    def spread(self) -> Optional[float]:
        if self.yes_bid is None or self.yes_ask is None:
            return None
        return self.yes_ask - self.yes_bid

    @property
    def no_ask(self) -> Optional[float]:
        return None if self.yes_bid is None else 1 - self.yes_bid

    def contains(self, degree: int) -> bool:
        return (self.low is None or degree >= self.low) and (self.high is None or degree <= self.high)

    def short_label(self) -> str:
        if self.low is None:
            return f"{self.high}°F or below"
        if self.high is None:
            return f"{self.low}°F or above"
        return f"{self.low}–{self.high}°F"


def _num(value) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def bin_from_kalshi(market: dict) -> Bin:
    """Map a Kalshi market dict to a whole-degree bin.

    Kalshi encodes ``less`` with cap_strike = first excluded degree
    ("59° or below" has cap 60), ``greater`` with floor_strike = last excluded
    degree ("68° or above" has floor 67), and ``between`` with inclusive ends.
    """
    kind = market.get("strike_type")
    floor_strike = _num(market.get("floor_strike"))
    cap_strike = _num(market.get("cap_strike"))
    if kind == "less":
        low, high = None, int(round(cap_strike)) - 1
    elif kind == "greater":
        low, high = int(round(floor_strike)) + 1, None
    elif kind == "between":
        low, high = int(round(floor_strike)), int(round(cap_strike))
    else:
        raise ValueError(f"Unsupported strike_type {kind!r} for {market.get('ticker')}")
    return Bin(
        ticker=market.get("ticker", ""),
        label=market.get("yes_sub_title") or "",
        low=low, high=high,
        yes_bid=_num(market.get("yes_bid_dollars")),
        yes_ask=_num(market.get("yes_ask_dollars")),
        volume_24h=_num(market.get("volume_24h_fp")),
        open_interest=_num(market.get("open_interest_fp")),
        ask_size=_num(market.get("yes_ask_size_fp")),
        rules=market.get("rules_primary") or "",
        result=market.get("result") or "",
    )


def sort_bins(bins: Iterable[Bin]) -> list[Bin]:
    return sorted(bins, key=lambda b: -math.inf if b.low is None else b.low)


def check_ladder(bins: list[Bin]) -> list[str]:
    """Problems that stop the ladder being read as one exhaustive distribution."""
    problems = []
    ordered = sort_bins(bins)
    if not ordered:
        return ["No contracts in the event."]
    if ordered[0].low is not None:
        problems.append("No open-ended lower tail: temperatures below the lowest bin are not priced.")
    if ordered[-1].high is not None:
        problems.append("No open-ended upper tail: temperatures above the highest bin are not priced.")
    for left, right in zip(ordered, ordered[1:]):
        if left.high is None or right.low is None or right.low != left.high + 1:
            problems.append(f"Bins {left.short_label()} and {right.short_label()} leave a gap or overlap.")
    if any(b.mid is None for b in ordered):
        problems.append("At least one contract has no two-sided quote.")
    return problems


@dataclass
class MarketView:
    bins: list[Bin]
    overround: float          # sum of mids minus 1
    sum_bids: float
    sum_asks: float
    most_likely: Bin
    central_range: tuple[Bin, Bin]  # smallest contiguous bin set holding >= coverage
    coverage: float
    problems: list[str]


def market_view(bins: list[Bin], coverage: float = 0.8) -> MarketView:
    ordered = sort_bins(bins)
    mids = [b.mid if b.mid is not None else 0.0 for b in ordered]
    total = sum(mids)
    if total <= 0:
        raise ValueError("Ladder has no priced contracts.")
    for b, m in zip(ordered, mids):
        b.implied = m / total
    most_likely = max(ordered, key=lambda b: b.implied)
    best = None
    for i in range(len(ordered)):
        mass = 0.0
        for j in range(i, len(ordered)):
            mass += ordered[j].implied
            if mass >= coverage - 1e-9:
                if best is None or (j - i) < (best[1] - best[0]) or ((j - i) == (best[1] - best[0]) and mass > best[2]):
                    best = (i, j, mass)
                break
    i, j, mass = best
    return MarketView(
        bins=ordered,
        overround=total - 1,
        sum_bids=sum(b.yes_bid or 0 for b in ordered),
        sum_asks=sum(b.yes_ask or 0 for b in ordered),
        most_likely=most_likely,
        central_range=(ordered[i], ordered[j]),
        coverage=mass,
        problems=check_ladder(ordered),
    )


def range_text(lo: Bin, hi: Bin) -> str:
    """Human text for a contiguous run of bins."""
    if lo is hi:
        return lo.short_label()
    low = "below" if lo.low is None else f"{lo.low}"
    high = "above" if hi.high is None else f"{hi.high}°F"
    if lo.low is None:
        return f"{high} or below"
    if hi.high is None:
        return f"{low}°F or above"
    return f"{low}–{high}"
