"""Invented snow, hurricane and ski-opening results for the dashboard's seasonal views.

    python3 -m weather.explainer.synthetic_seasonal      # -> weather/data/synthetic_seasonal.json

Everything here is made up, including the "usual" values, which are only rough
magnitudes. The families show what can be said when results are scarce: a city has
five snow months a year and a resort opens once, so nothing is tested per market.

Planted: Northeast snow is overpriced (hype), the rest is unbiased; hurricane
landfall is overpriced in every place; ski markets know more than the usual date.
"""
from __future__ import annotations

import argparse
import json
import random
from datetime import date, timedelta
from pathlib import Path

# city: lon, lat, usual inches in Nov, Dec, Jan, Feb, Mar, planted bias
SNOW = {
    "Boston": (-71.0, 42.4, 1, 9, 14, 14, 8, 1.4), "New York": (-74.0, 40.8, 1, 5, 9, 10, 5, 1.4),
    "Philadelphia": (-75.2, 39.9, 1, 4, 7, 8, 3, 1.4), "Washington DC": (-77.0, 38.9, 1, 3, 5, 5, 2, 1.4),
    "Baltimore": (-76.7, 39.2, 1, 3, 6, 7, 2, 1.0), "Providence": (-71.4, 41.7, 1, 7, 10, 11, 6, 1.4),
    "Portland, ME": (-70.3, 43.6, 3, 14, 17, 16, 12, 1.0), "Pittsburgh": (-80.2, 40.5, 2, 8, 12, 11, 7, 1.0),
    "Cleveland": (-81.9, 41.4, 4, 13, 18, 15, 10, 1.0), "Columbus": (-82.9, 40.0, 1, 5, 10, 8, 4, 1.0),
    "Detroit": (-83.4, 42.2, 2, 9, 14, 13, 6, 1.0), "Indianapolis": (-86.3, 39.7, 1, 6, 9, 7, 3, 1.0),
    "Chicago": (-87.9, 42.0, 2, 8, 11, 11, 5, 1.0), "Milwaukee": (-87.9, 43.0, 2, 10, 14, 11, 7, 1.0),
    "Madison": (-89.3, 43.1, 3, 12, 13, 12, 7, 1.0), "Minneapolis": (-93.2, 44.9, 7, 11, 11, 10, 8, 1.0),
    "Denver": (-104.7, 39.9, 7, 8, 6, 8, 10, 1.0), "Salt Lake City": (-112.0, 40.8, 6, 12, 12, 10, 6, 1.0),
    "Seattle": (-122.3, 47.4, 1, 2, 2, 2, 1, 1.0),
}
MONTHS = [("Nov", 0), ("Dec", 0), ("Jan", 1), ("Feb", 1), ("Mar", 1)]
SNOW_LEADS = [("1st", 0.0), ("15th", 0.5), ("Last week", 0.8)]
# place: usual yearly chance of a hurricane landfall, planted price multiple
LANDFALL = {"Florida": 0.54, "Louisiana": 0.36, "Texas": 0.35, "North Carolina": 0.32, "South Carolina": 0.18,
            "Mississippi": 0.16, "Alabama": 0.14, "Georgia": 0.10, "New Jersey": 0.02, "Hawaii": 0.02}
# resort: state, usual opening as days after Oct 1
SKI = {
    "Killington": ("VT", 38), "Stratton": ("VT", 53), "Stowe": ("VT", 50), "Sugarbush": ("VT", 52),
    "Keystone": ("CO", 26), "Winter Park": ("CO", 32), "Copper Mountain": ("CO", 39), "Breckenridge": ("CO", 40),
    "Beaver Creek": ("CO", 53), "Aspen Mountain": ("CO", 52), "Steamboat": ("CO", 53),
    "Park City": ("UT", 51), "Snowbird": ("UT", 59), "Alta": ("UT", 52), "Snowbasin": ("UT", 57), "Deer Valley": ("UT", 65),
    "Bald Mountain": ("ID", 57), "Jackson Hole": ("WY", 59), "Big Sky": ("MT", 57), "Alyeska": ("AK", 57),
    "Mammoth": ("CA", 42), "Big Bear": ("CA", 50), "Heavenly": ("CA", 51), "Northstar": ("CA", 51),
    "Sierra-at-Tahoe": ("CA", 63), "Mt. Bachelor": ("OR", 58),
}


def snow(rng: random.Random) -> dict:
    cities = []
    for city, (lon, lat, *usual, bias) in SNOW.items():
        events = []
        for winter in (2023, 2024, 2025):
            for (month, add), normal in zip(MONTHS, usual):
                actual = round(rng.gammavariate(1.8, normal / 1.8), 1)
                guess = {}
                for lead, done in SNOW_LEADS:
                    left = actual * (1 - done)
                    noaa = actual * done + 0.45 * left + 0.55 * normal * (1 - done) + rng.gauss(0, 0.12 * normal * (1 - done))
                    market = actual * done + (noaa - actual * done) * bias + rng.gauss(0, 0.10 * normal * (1 - done))
                    guess[lead] = [round(max(market, 0), 1), round(max(noaa, 0), 1)]
                events.append({"month": f"{month} {winter + add}", "usual": normal, "actual": actual, "guess": guess})
        cities.append({"city": city, "lonlat": [lon, lat], "events": events, **_bias(events, rng)})
    leads = []
    for lead, _ in SNOW_LEADS:
        every = [(e["guess"][lead], e["actual"]) for c in cities for e in c["events"]]
        leads.append({"lead": lead, "market": sum(abs(g[0] - a) for g, a in every) / len(every),
                      "noaa": sum(abs(g[1] - a) for g, a in every) / len(every)})
    return {"cities": cities, "leads": leads}


def _bias(events: list[dict], rng: random.Random) -> dict:
    """Average inches the market expected above (+) or below (-) NOAA on the 1st, with a 99% bootstrap
    interval (99% because 19 cities are checked at once)."""
    gaps = [e["guess"]["1st"][0] - e["guess"]["1st"][1] for e in events]
    boots = sorted(sum(rng.choice(gaps) for _ in gaps) / len(gaps) for _ in range(2000))
    return {"bias": sum(gaps) / len(gaps), "bias_ci": [boots[10], boots[1989]]}


def hurricanes(rng: random.Random) -> dict:
    places = []
    for place, usual in LANDFALL.items():
        price = min(0.9, usual * rng.uniform(1.15, 1.45) + 0.02)
        places.append({"place": place, "usual": usual, "market": round(price, 2), "happened": rng.random() < usual})
    start, usual_total = date(2026, 6, 1), 7
    storms = sorted(start + timedelta(days=int(rng.triangular(10, 175, 102))) for _ in range(6))
    season = []
    for week in range(0, 27):
        day = start + timedelta(weeks=week)
        so_far = sum(s <= day for s in storms)
        left = 1 - _season_share((day - start).days)
        season.append({"date": day.isoformat(), "so_far": so_far,
                       "market": round(so_far + left * 8.6 + rng.gauss(0, 0.18) * left, 2),
                       "usual": round(so_far + left * usual_total, 2)})
    return {"places": places, "season": season, "usual_total": usual_total}


def _season_share(day: int) -> float:
    """Share of a usual season finished by ``day`` (0 = 1 June), peaking in mid-September."""
    lo, peak, hi = 10, 102, 175
    if day <= lo:
        return 0.0
    if day >= hi:
        return 1.0
    if day <= peak:
        return (day - lo) ** 2 / ((hi - lo) * (peak - lo))
    return 1 - (hi - day) ** 2 / ((hi - lo) * (hi - peak))


def ski(rng: random.Random) -> dict:
    base = date(2026, 10, 1)
    west = rng.gauss(4, 1)
    rows = []
    for resort, (state, usual) in SKI.items():
        actual = usual + round(rng.gauss(-2 if state == "VT" else west, 5))
        market = round(usual + 0.6 * (actual - usual) + rng.gauss(0, 1.5))
        rows.append({"resort": resort, "state": state, **{k: (base + timedelta(days=v)).isoformat()
                     for k, v in (("usual", usual), ("market", market), ("actual", actual))}})
    return {"resorts": rows}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=Path("weather/data/synthetic_seasonal.json"))
    args = parser.parse_args(argv)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    data = {"snow": snow(random.Random(21)), "hurricanes": hurricanes(random.Random(8)), "ski": ski(random.Random(4))}
    args.out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"{len(data['snow']['cities'])} snow cities, {len(data['hurricanes']['places'])} landfall places, "
          f"{len(data['ski']['resorts'])} resorts -> {args.out}")


if __name__ == "__main__":
    main()
