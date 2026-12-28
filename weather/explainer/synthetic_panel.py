"""Synthetic panel with *planted* market behaviors, used to check the scoring engine.

    python3 -m weather.explainer.synthetic_panel            # -> weather/data/synthetic_panel.csv
    python3 -m weather.explainer.trust --panel weather/data/synthetic_panel.csv \
        --status synthetic_method_check --out dashboard/app/weather-league.json

This is a method check, not evidence about real markets. The generator gives
every city a true temperature, a NOAA-like forecast with known error, and a
market whose behavior is set on purpose. The engine passes if it finds exactly
what was planted:

=====================  ===========================================================
New York (high)        sees part of the forecast error -> beats NOAA
Philadelphia (high)    shares a behavioral error with New York -> correlated gaps
Denver (high)          under-weights the forecast -> fails the encompassing test
Miami (high)           too narrow a distribution -> overconfident
Austin (high)          thin and wide spreads -> low liquidity score
Chicago, LA (high)     copy the unrounded forecast -> as good as NOAA or slightly better
Houston (rain)         ignores the forecast -> fails the encompassing test
Seattle, O'Hare (rain) copy the forecast
New York, Chicago (low) copy the forecast
=====================  ===========================================================
"""
from __future__ import annotations

import argparse
import csv
import math
import random
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from .fetch_kalshi import FIELDS
from .forecast import bin_probability, phi
from .panel import MODEL_FIELDS
from .registry import timezone_for

# station: (variable, base °F, seasonal amplitude, region, behavior, spread_cents, volume)
MARKETS = [
    ("KNYC", "high", 62, 20, "east", "informed", (1, 2), 4000),
    ("KPHL", "high", 64, 20, "east", "herd", (1, 3), 1500),
    ("KMDW", "high", 59, 24, "central", "copy", (1, 3), 2500),
    ("KDEN", "high", 64, 20, "mountain", "ignores_model", (1, 3), 1200),
    ("KMIA", "high", 84, 6, "south", "overconfident", (1, 2), 1800),
    ("KAUS", "high", 80, 16, "south", "thin", (6, 11), 150),
    ("KLAX", "high", 72, 6, "west", "copy", (1, 3), 2200),
    ("KNYC", "low", 48, 18, "east", "copy", (1, 3), 900),
    ("KMDW", "low", 44, 22, "central", "copy", (2, 4), 700),
    ("KHOU", "rain_day", 0.30, 0.10, "south", "ignores_model", (2, 4), 600),
    ("KSEA", "rain_day", 0.45, 0.25, "west", "copy", (1, 3), 900),
    ("KORD", "rain_day", 0.30, 0.08, "central", "copy", (1, 3), 1100),
]
# --- national panel: every U.S. city with a daily market that has traded on Kalshi (Dec 2026)
# station: region, mean daily high, its seasonal swing, mean low, its swing (rough °F), behavior of high, of low
CITIES = {
    "KNYC": ("northeast", 62, 23, 48, 21, "informed", "copy"), "KEWR": ("northeast", 64, 23, 47, 21, "herd_ne", "copy"),
    "KTTN": ("northeast", 63, 23, 45, 20, "herd_ne", "thin"), "KPHL": ("northeast", 65, 23, 48, 21, "herd_ne", "copy"),
    "KBOS": ("northeast", 59, 22, 45, 21, "copy", "winter_weak"), "KDCA": ("midatlantic", 68, 22, 51, 21, "copy", "copy"),
    "KSDF": ("ohio", 68, 22, 49, 20, "copy", "copy"), "KATL": ("southeast", 72, 18, 54, 18, "copy", "copy"),
    "KMCO": ("florida", 83, 10, 64, 11, "copy", "copy"), "KMIA": ("florida", 85, 6, 71, 7, "overconfident", "copy"),
    "KMSY": ("gulf", 79, 14, 62, 15, "copy", "copy"), "KHOU": ("gulf", 80, 15, 61, 16, "copy", "copy"),
    "KAUS": ("texas", 81, 17, 58, 18, "thin", "herd_tx"), "KSAT": ("texas", 81, 16, 59, 17, "herd_tx", "herd_tx"),
    "KDFW": ("texas", 77, 20, 56, 19, "herd_tx", "copy"), "KOKC": ("plains", 73, 21, 50, 20, "copy", "ignores_model"),
    "KMDW": ("midwest", 60, 25, 45, 22, "copy", "winter_weak"), "KMSP": ("midwest", 56, 29, 38, 27, "winter_weak", "winter_weak"),
    "KDEN": ("mountain", 65, 21, 37, 19, "ignores_model", "ignores_model"), "KPHX": ("desert", 87, 20, 64, 20, "copy", "overconfident"),
    "KLAS": ("desert", 81, 23, 59, 21, "overconfident", "copy"), "KLAX": ("socal", 71, 6, 57, 7, "copy", "copy"),
    "KSAN": ("socal", 70, 6, 58, 8, "informed", "copy"), "KSFO": ("norcal", 65, 6, 51, 4, "copy", "ignores_model"),
    "KSEA": ("northwest", 61, 16, 45, 10, "informed", "copy"),
}
# station: region, chance of rain on an average day, seasonal swing (positive = wetter in July), behavior
RAIN = {
    "KNYC": ("northeast", 0.33, 0.01, "copy"), "KBOS": ("northeast", 0.34, 0.0, "copy"), "KPHL": ("northeast", 0.32, 0.01, "copy"),
    "KPIT": ("ohio", 0.41, -0.05, "ignores_model"), "KDTW": ("midwest", 0.37, -0.03, "copy"), "KORD": ("midwest", 0.34, 0.0, "copy"),
    "KMKE": ("midwest", 0.34, 0.0, "thin"), "KMIA": ("florida", 0.37, 0.16, "overconfident"), "KTPA": ("florida", 0.29, 0.18, "copy"),
    "KMCO": ("florida", 0.32, 0.17, "ignores_model"), "KHOU": ("gulf", 0.28, 0.02, "copy"), "KDFW": ("texas", 0.22, -0.03, "copy"),
    "KAUS": ("texas", 0.23, -0.02, "copy"), "KSAT": ("texas", 0.22, 0.0, "copy"), "KSEA": ("northwest", 0.42, -0.22, "informed"),
    "KSFO": ("norcal", 0.18, -0.15, "copy"), "KSAN": ("socal", 0.11, -0.08, "copy"), "KONT": ("socal", 0.10, -0.08, "thin"),
}


def national_markets() -> list[tuple]:
    spread = {"thin": (6, 11), "informed": (1, 2), "overconfident": (1, 2)}
    out = []
    for station, (region, hi, hi_amp, lo, lo_amp, b_hi, b_lo) in CITIES.items():
        out.append((station, "high", hi, hi_amp, region, b_hi, spread.get(b_hi, (1, 3)), 1500))
        out.append((station, "low", lo, lo_amp, region, b_lo, spread.get(b_lo, (1, 3)), 700))
    for station, (region, p, amp, b) in RAIN.items():
        out.append((station, "rain_day", p, amp, region, b, spread.get(b, (1, 3)), 600))
    return out


LEAD_ERROR_SD = {"day_before_noon": 2.4, "morning_of": 1.6, "evening_before": 1.8}
LEADS = {"high": ("day_before_noon", "morning_of"), "low": ("day_before_noon", "evening_before"),
         "rain_day": ("day_before_noon", "morning_of")}


def _cents(x: float) -> float:
    return round(min(0.99, max(0.0, x)) * 100) / 100


def _quote(p: float, spread_range: tuple[int, int], rng: random.Random) -> tuple[float, float]:
    spread = rng.randint(*spread_range) / 100
    bid = _cents(p - spread / 2)
    ask = _cents(max(bid + 0.01, p + spread / 2))
    return bid, min(ask, 1.0)


@lru_cache(maxsize=None)
def _model_bounds(low, high, mean_r: int, sd_r: int) -> tuple[float, float, float]:
    sd_c = max(0.5, sd_r)
    central = bin_probability(low, high, mean_r, sd_c)
    grid = [bin_probability(low, high, mean_r - 0.5 + a / 10, max(0.5, sd_r - 0.5 + b / 10)) for a in range(11) for b in range(11)]
    return central, min(grid), max(grid)


def generate(days: int = 240, start: date = date(2026, 3, 1), seed: int = 11, markets: list[tuple] | None = None) -> list[dict]:
    markets = markets or MARKETS
    regions = list(dict.fromkeys(["east", "central", "mountain", "south", "west"] + [m[4] for m in markets]))
    rng = random.Random(seed)
    rows: list[dict] = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        season = math.cos(2 * math.pi * (day.timetuple().tm_yday - 200) / 365.25)
        regional = {r: rng.gauss(0, 5) for r in regions}
        herd = rng.gauss(0, 1.3)  # shared behavioral error, New York and Philadelphia
        shared = {} if markets is MARKETS else {g: rng.gauss(0, 1.5) for g in ("herd_ne", "herd_tx")}
        winter = day.month in (12, 1, 2)
        for station, variable, base, amp, region, behavior, spread_range, volume in markets:
            tz = ZoneInfo(timezone_for(station) or "America/New_York")
            series = {"high": "KXHIGH", "low": "KXLOW", "rain_day": "KXRAIN"}[variable] + station[1:]
            event = f"{series}-{day:%y%b%d}".upper()
            if variable in {"high", "low"}:
                truth = base + amp * season + 0.8 * regional[region] + rng.gauss(0, 3)
                settled = round(truth)
                for lead in LEADS[variable]:
                    sigma = LEAD_ERROR_SD[lead]
                    error = rng.gauss(0, sigma)
                    mu = truth + error
                    mean_r, sd_r = round(mu), max(1, round(sigma))
                    clim = base + amp * season
                    if behavior == "informed":
                        m, s = mu - 0.45 * error + rng.gauss(0, 0.4), sigma * 0.85
                    elif behavior == "herd":
                        m, s = mu + herd + rng.gauss(0, 0.4), sigma
                    elif behavior in shared:
                        m, s = mu + shared[behavior] + rng.gauss(0, 0.3), sigma
                    elif behavior == "winter_weak" and winter:
                        m, s = mu + rng.gauss(0, 2.6), sigma
                    elif behavior == "ignores_model":
                        m, s = clim + 0.35 * (mu - clim) + rng.gauss(0, 0.6), sigma * 1.3
                    elif behavior == "overconfident":
                        m, s = mu + rng.gauss(0, 0.5), sigma * 0.45
                    elif behavior == "thin":
                        m, s = mu + rng.gauss(0, 1.5), sigma * 1.1
                    else:  # copies the unrounded forecast, as traders reading gridded guidance would
                        m, s = mu + rng.gauss(0, 0.1), sigma
                    if variable == "high" and station == "KNYC":
                        m += 0.6 * herd  # New York also shares part of the herd error
                    centre = 2 * math.floor(m / 2)
                    edges = [(None, centre - 5), (centre - 4, centre - 3), (centre - 2, centre - 1), (centre, centre + 1),
                             (centre + 2, centre + 3), (centre + 4, None)]
                    decision = datetime.combine(day + timedelta(days=-1 if lead != "morning_of" else 0),
                                                datetime.min.time(), tzinfo=tz).replace(hour=12 if lead == "day_before_noon" else (8 if lead == "morning_of" else 20))
                    for low, high in edges:
                        p = bin_probability(low, high, m, max(0.4, s))
                        bid, ask = _quote(p, spread_range, rng)
                        f, f_lo, f_hi = _model_bounds(low, high, mean_r, sd_r)
                        strike, floor, cap = ("less", None, high + 1) if low is None else ("greater", low - 1, None) if high is None else ("between", low, high)
                        y = (low is None or settled >= low) and (high is None or settled <= high)
                        label = f"{high}° or below" if low is None else f"{low}° or above" if high is None else f"{low}° to {high}°"
                        rows.append(_row(series, variable, station, event, day, f"{event}-{label}", label, strike, floor, cap,
                                         lead, decision, bid, ask, volume, rng, y, settled, f, f_lo, f_hi))
            else:
                p_clim = min(0.9, max(0.05, base + amp * season + 0.02 * regional[region]))
                latent = math.log(p_clim / (1 - p_clim)) + rng.gauss(0, 1.2)
                p_true = 1 / (1 + math.exp(-latent))
                y = rng.random() < p_true
                for lead in LEADS[variable]:
                    noise = 0.9 if lead == "day_before_noon" else 0.6
                    # Shrink the noisy signal toward climatology, as a calibrated forecast must:
                    # the latent state has SD 1.2 around it, the signal adds SD ``noise``.
                    prior, error = math.log(p_clim / (1 - p_clim)), rng.gauss(0, noise)
                    f = 1 / (1 + math.exp(-(prior + 1.44 / (1.44 + noise ** 2) * (latent + error - prior))))
                    f_r = round(f * 20) / 20  # forecast published on a coarse grid
                    if behavior == "informed":
                        p = 1 / (1 + math.exp(-(prior + 1.44 / (1.44 + (0.5 * noise) ** 2) * (latent + 0.5 * error - prior))))
                    elif behavior == "overconfident":
                        p = 1 / (1 + math.exp(-2.2 * math.log(f / (1 - f))))
                    elif behavior == "ignores_model":
                        p = 1 / (1 + math.exp(-(0.3 * math.log(f / (1 - f)) + 0.7 * math.log(p_clim / (1 - p_clim)) + rng.gauss(0, 0.3))))
                    else:
                        p = 1 / (1 + math.exp(-(math.log(f / (1 - f)) + rng.gauss(0, 0.05))))
                    bid, ask = _quote(p, spread_range, rng)
                    decision = datetime.combine(day + timedelta(days=-1 if lead == "day_before_noon" else 0),
                                                datetime.min.time(), tzinfo=tz).replace(hour=12 if lead == "day_before_noon" else 8)
                    rows.append(_row(series, variable, station, event, day, f"{event}-RAIN", "Rain", "greater", 0.0, None,
                                     lead, decision, bid, ask, volume, rng, y, None,
                                     f_r, max(0.0, f_r - 0.05), min(1.0, f_r + 0.05)))
    return rows


def _row(series, variable, station, event, day, ticker, label, strike, floor, cap, lead, decision, bid, ask,
         volume, rng, y, settled, f, f_lo, f_hi) -> dict:
    return {
        "venue": "kalshi", "series": series, "variable": variable, "station": station, "event_ticker": event,
        "event_date": day.isoformat(), "ticker": ticker, "label": label, "strike_type": strike,
        "floor_strike": "" if floor is None else floor, "cap_strike": "" if cap is None else cap, "lead": lead,
        "decision_time_utc": decision.astimezone(timezone.utc).isoformat(), "yes_bid": bid, "yes_ask": ask,
        "volume": int(volume * rng.uniform(0.3, 1.7)), "open_interest": "", "result": "yes" if y else "no",
        "settled_value": "" if settled is None else settled, "rules_excerpt": "SYNTHETIC",
        "model_prob": round(f, 5), "model_low": round(f_lo, 5), "model_high": round(f_hi, 5),
        "model_issued_utc": "", "model_age_h": "",
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=Path("weather/data/synthetic_panel.csv"))
    parser.add_argument("--days", type=int, default=240)
    parser.add_argument("--national", action="store_true", help="All U.S. daily markets over one full year")
    args = parser.parse_args(argv)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    rows = generate(365, date(2025, 12, 1), 5, national_markets()) if args.national else generate(args.days)
    with args.out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS + MODEL_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} synthetic rows -> {args.out}")


if __name__ == "__main__":
    main()
