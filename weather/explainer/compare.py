"""Compare the market's distribution with the forecast and explain the gap.

The output is a "reading card": plain sentences first, numbers second. A
difference between market and forecast is reported as a *question with
ordinary explanations to rule out*, never as an edge. Only when every check
passes and a forecast bound clears the full cost of trading does a bin get
the label "paper candidate", which still is not a recommendation.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Optional
from zoneinfo import ZoneInfo

from .contracts import ContractSpec
from .forecast import ForecastBin, NBMForecast
from .ladder import MarketView, range_text

NY = ZoneInfo("America/New_York")
KALSHI_TAKER_RATE = 0.07


def kalshi_taker_fee(price: float, contracts: int = 100, rate: float = KALSHI_TAKER_RATE) -> float:
    """Per-contract taker fee in dollars: ceil_to_cent(rate*C*P*(1-P)) / C.

    Kalshi's general schedule; some series carry a multiplier. Check the
    series' fee settings before relying on this for a specific market.
    """
    raw = rate * contracts * price * (1 - price)
    return math.ceil(round(raw * 100, 6)) / 100 / contracts


def _parse_time(value: str) -> Optional[datetime]:
    if not value:
        return None
    text = value.strip().replace("Z", "+00:00")
    for fmt in (None, "%Y-%m-%d %H:%M"):
        try:
            parsed = datetime.fromisoformat(text) if fmt is None else datetime.strptime(text, fmt)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


@dataclass
class Check:
    id: str
    status: str  # "ok" | "check" | "unknown"
    title: str
    detail: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def explanation_checks(view: MarketView, forecast: NBMForecast, spec: ContractSpec,
                       snapshot_utc: Optional[datetime], comparisons: list[dict],
                       observed_high_so_far: Optional[int] = None) -> list[Check]:
    checks: list[Check] = []
    rules = " ".join(b.rules for b in view.bins)

    # 1. Same thermometer?
    station_ok = forecast.station.upper() in {"KNYC"} and ("CLINYC" in rules or "Central Park" in rules)
    source_note = " The market's rules name The Weather Company as publisher." if "Weather Company" in rules else ""
    checks.append(Check(
        "station", "ok" if station_ok else "check", "Same station?",
        (f"Forecast is for {forecast.station} (Central Park); the contract settles on the Central Park climate value.{source_note}"
         if station_ok else
         f"Forecast station {forecast.station} may not be the settlement station ({spec.station_name}). Compare like with like first.")))

    # 2. Same hours?
    checks.append(Check(
        "window", "check", "Same hours?",
        "The NBM daily maximum covers daytime hours (roughly 7 a.m.–7 p.m. local), while the contract counts the whole "
        "climate-report day. If the warmest moment is near midnight (for example ahead of a cold front), the two can "
        "disagree for a reason that has nothing to do with mispricing."))

    # 3. Fresh forecast?
    cycle = _parse_time(forecast.cycle_utc)
    if cycle and snapshot_utc:
        age_h = (snapshot_utc - cycle).total_seconds() / 3600
        stale = age_h > 7.5  # NBM text bulletins are issued every 6 hours, published ~1h after cycle time
        checks.append(Check(
            "freshness", "check" if stale else "ok", "Fresh forecast?",
            f"The forecast run is {age_h:.1f} h older than the prices." +
            (" A newer run was probably available to traders; the market may be reacting to it." if stale else
             " Traders were unlikely to have a newer NBM run.")))
    else:
        checks.append(Check("freshness", "unknown", "Fresh forecast?", "Forecast or price timestamp missing."))

    # 4. Already observed?
    if snapshot_utc:
        local = snapshot_utc.astimezone(NY)
        if observed_high_so_far is not None:
            dead = [c["label"] for c in comparisons if c["high"] is not None and c["high"] < observed_high_so_far]
            checks.append(Check("observed", "ok", "Weather already observed?",
                                f"The high so far is {observed_high_so_far}°F, so {', '.join(dead) or 'no range'} can no longer win."))
        else:
            early = local.hour < 9
            checks.append(Check(
                "observed", "unknown", "Weather already observed?",
                f"Prices were taken at {local:%-I:%M %p} New York time. " +
                ("Most of the day's heating is still ahead, so the forecast still matters most."
                 if early else "Part of the day has been observed; traders may know things the morning forecast does not.") +
                " No observation is attached to this snapshot."))

    # 5. Real prices?
    important = [b for b in view.bins if (b.implied or 0) >= 0.05]
    wide = [b for b in important if (b.spread or 0) >= 0.05]
    checks.append(Check(
        "spread", "check" if wide else "ok", "Tight quotes?",
        (f"Wide bid–ask spread on {', '.join(b.short_label() for b in wide)}: the midpoint is a rough guide only."
         if wide else "Spreads on the likely ranges are narrow (under 5¢), so midpoints are meaningful.")))

    checks.append(Check(
        "overround", "check" if view.overround > 0.05 else "ok", "Prices add up?",
        f"The YES midpoints add up to {100 * (1 + view.overround):.1f}%, not 100%. "
        "We rescale them to read the ladder as one distribution; the excess is the cost of crossing spreads." ))

    thin = [b for b in important if b.volume_24h is not None and b.volume_24h < 500]
    checks.append(Check(
        "volume", "check" if thin else "ok", "Enough trading?",
        (f"Fewer than 500 contracts traded in 24 h on {', '.join(b.short_label() for b in thin)}." if thin
         else "Every likely range traded at least 500 contracts in the last 24 h.")))

    # 6. Bigger than rounding?
    outside = [c for c in comparisons if c["status"] != "within"]
    checks.append(Check(
        "rounding", "check" if outside else "ok", "Bigger than forecast rounding?",
        ("The NBM bulletin rounds its mean and spread to whole degrees. Every market probability lies inside the range "
         "those rounded numbers allow, so this bulletin cannot show the market is wrong."
         if not outside else
         f"{len(outside)} range(s) sit outside what the rounded forecast allows: "
         + ", ".join(c['label'] for c in outside) + ".")))
    return checks


def compare(view: MarketView, forecast: NBMForecast) -> list[dict]:
    fbins: list[ForecastBin] = forecast.bins(view.bins)
    rows = []
    for b, f in zip(view.bins, fbins):
        half_spread_norm = (b.spread or 0) / 2 / (1 + view.overround)
        lo, hi = f.low_bound - half_spread_norm, f.high_bound + half_spread_norm
        status = "within" if lo <= b.implied <= hi else ("market_higher" if b.implied > hi else "market_lower")
        yes_be = None if b.yes_ask is None else b.yes_ask + kalshi_taker_fee(b.yes_ask)
        no_be = None if b.no_ask is None else b.no_ask + kalshi_taker_fee(b.no_ask)
        if yes_be is not None and f.low_bound > yes_be:
            candidate = "yes"
        elif no_be is not None and (1 - f.high_bound) > no_be:
            candidate = "no"
        else:
            candidate = None
        rows.append({
            "ticker": b.ticker, "label": b.short_label(), "low": b.low, "high": b.high,
            "yes_bid": b.yes_bid, "yes_ask": b.yes_ask, "mid": b.mid, "spread": b.spread,
            "market_probability": b.implied,
            "forecast_probability": f.probability,
            "forecast_low": f.low_bound, "forecast_high": f.high_bound,
            "difference": b.implied - f.probability,
            "status": status,
            "volume_24h": b.volume_24h, "open_interest": b.open_interest,
            "yes_breakeven": None if yes_be is None else round(yes_be, 4), "no_ask": None if b.no_ask is None else round(b.no_ask, 4),
            "no_breakeven": None if no_be is None else round(no_be, 4),
            "fee_yes_per_contract": None if b.yes_ask is None else round(kalshi_taker_fee(b.yes_ask), 4),
            "paper_candidate": candidate,
            "result": b.result,
        })
    return rows


def headline(view: MarketView, forecast: NBMForecast, rows: list[dict], checks: list[Check]) -> dict:
    ml = view.most_likely
    lo, hi = view.central_range
    market_line = (f"The market's most likely range is {ml.short_label()}, at about {round(100 * ml.implied)}%. "
                   f"It puts {round(100 * view.coverage)}% on {range_text(lo, hi)}.")
    f_best = max(rows, key=lambda r: r["forecast_probability"])
    forecast_line = (f"NOAA's blended forecast also favors {f_best['label']} "
                     f"({round(100 * f_best['forecast_probability'])}%)."
                     if f_best["ticker"] == ml.ticker else
                     f"NOAA's blended forecast favors {f_best['label']} ({round(100 * f_best['forecast_probability'])}%) instead.")
    tvd = 0.5 * sum(abs(r["difference"]) for r in rows)
    biggest = max(rows, key=lambda r: abs(r["difference"]))
    direction = "more" if biggest["difference"] > 0 else "less"
    gap_line = (f"The biggest difference is {biggest['label']}: the market gives it {round(100 * biggest['market_probability'])}%, "
                f"the forecast {round(100 * biggest['forecast_probability'])}% (rounding allows "
                f"{round(100 * biggest['forecast_low'])}–{round(100 * biggest['forecast_high'])}%). The market prices it {direction} likely.")
    outside = [r for r in rows if r["status"] != "within"]
    if not outside:
        verdict, verdict_line = "consistent", ("Every difference fits inside the forecast's own rounding, so "
                                               "this snapshot does not show the market disagreeing with NOAA.")
    elif tvd < 0.15:
        verdict, verdict_line = "mostly_consistent", "Small differences remain after allowing for rounding; check the explanations below before reading anything into them."
    else:
        verdict, verdict_line = "different", "The market and forecast tell different stories. Work through the checks below: most gaps have ordinary causes."
    open_checks = [c.title for c in checks if c.status == "check"]
    return {
        "market": market_line, "forecast": forecast_line, "gap": gap_line,
        "verdict": verdict, "verdict_text": verdict_line,
        "distance": tvd,
        "open_checks": open_checks,
    }
