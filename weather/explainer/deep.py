"""When and where do daily weather markets fail? Pooled cuts of the scored panel.

    python3 -m weather.explainer.deep --panel weather/data/panel.csv --out dashboard/app/weather-deep.json

For temperature (daily high and low) and daily rain, at the day-before price:

* ``months``    skill vs NOAA per market and calendar month
* ``prices``    average price against how often it happened, by price level,
                with a 95% interval from resampling whole dates
* ``surprise``  error of market and NOAA on ordinary, unusual and extreme days;
                a day's surprise is |settled value - 31-day centered mean| for that
                market, cut at the 50th and 90th percentile
* ``misses``    the days when the market's expected temperature was furthest off

``--extra`` adds the seasonal families (snow, hurricanes, ski openings), which have
too few results for per-market tests; see ``synthetic_seasonal``.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from .trust import _date_bootstrap, _label, event_errors, load_observations, rounded

FAMILIES = {"temperature": ("high", "low"), "rain": ("rain_day",)}
PRICE_EDGES = [0, 0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9, 1.0001]
LEAD = "day_before_noon"


def by_month(obs: list[dict]) -> list[dict]:
    cells: dict[tuple, list] = defaultdict(lambda: [0.0, 0.0, set()])
    for o in obs:
        if o["f"] is not None:
            c = cells[(o["key"], int(o["date"][5:7]))]
            c[0] += (o["p"] - o["y"]) ** 2
            c[1] += (o["f"] - o["y"]) ** 2
            c[2].add(o["date"])
    return [{"key": k, "month": m, "skill": 1 - a / b, "days": len(d)}
            for (k, m), (a, b, d) in sorted(cells.items()) if b > 0 and len(d) >= 15]


def by_price(obs: list[dict]) -> list[dict]:
    out = []
    for lo, hi in zip(PRICE_EDGES, PRICE_EDGES[1:]):
        members = [o for o in obs if lo <= o["p"] < hi]
        if len(members) < 50:
            continue
        per: dict[str, list] = defaultdict(lambda: [0.0, 0])
        for o in members:
            per[o["date"]][0] += o["y"] - o["p"]
            per[o["date"]][1] += 1
        ci = _date_bootstrap({d: tuple(v) for d, v in per.items()}, lambda s: sum(a for a, _ in s) / sum(n for _, n in s))
        out.append({"low": lo, "high": min(hi, 1.0), "n": len(members),
                    "price": sum(o["p"] for o in members) / len(members),
                    "frequency": sum(o["y"] for o in members) / len(members), "gap_ci": ci})
    return out


def surprises(obs: list[dict]) -> list[dict]:
    settled: dict[str, dict[date, float]] = defaultdict(dict)
    for o in obs:
        if o["settled"] is not None:
            settled[o["key"]][date.fromisoformat(o["date"])] = o["settled"]
    group: dict[tuple[str, str], int] = {}
    for key, days in settled.items():
        anomaly = {}
        for d, v in days.items():
            near = [days[d + timedelta(days=k)] for k in range(-15, 16) if d + timedelta(days=k) in days]
            anomaly[d] = abs(v - sum(near) / len(near))
        ranked = sorted(anomaly.values())
        if len(ranked) < 40:
            continue
        mid, top = ranked[len(ranked) // 2], ranked[int(0.9 * len(ranked))]
        for d, a in anomaly.items():
            group[(key, d.isoformat())] = 0 if a < mid else 1 if a < top else 2
    sums = [[0.0, 0.0, 0] for _ in range(3)]
    for o in obs:
        g = group.get((o["key"], o["date"]))
        if g is not None and o["f"] is not None:
            sums[g][0] += (o["p"] - o["y"]) ** 2
            sums[g][1] += (o["f"] - o["y"]) ** 2
            sums[g][2] += 1
    return [{"day": name, "market": a / n, "noaa": b / n, "n": n}
            for name, (a, b, n) in zip(("ordinary", "unusual", "extreme"), sums) if n]


def misses(obs: list[dict], top: int = 10) -> list[dict]:
    actual = {(o["key"], o["date"]): o["settled"] for o in obs}
    rows = [{"key": k, "date": d, "city": _label(k)["city"], "variable": _label(k)["variable"],
             "actual": actual[(k, d)], "market": actual[(k, d)] + e["market_error"]}
            for k, days in event_errors(obs).items() for d, e in days.items() if actual.get((k, d)) is not None]
    return sorted(rows, key=lambda r: -abs(r["market"] - r["actual"]))[:top]


def deep(obs: list[dict]) -> dict:
    out = {}
    for family, variables in FAMILIES.items():
        members = [o for o in obs if o["variable"] in variables and o["lead"] == LEAD]
        if not members:
            continue
        out[family] = {"months": by_month(members), "prices": by_price(members)}
        if family == "temperature":
            out[family]["surprise"] = surprises(members)
            out[family]["misses"] = misses(members)
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--panel", type=Path, default=Path("weather/data/panel.csv"))
    parser.add_argument("--extra", type=Path, help="JSON with snow, hurricanes and ski families")
    parser.add_argument("--status", default="real_internal")
    parser.add_argument("--out", type=Path, default=Path("dashboard/app/weather-deep.json"))
    args = parser.parse_args(argv)
    result = {"schema": "weather-deep/1", "data_status": args.status, "lead": LEAD, **deep(load_observations(args.panel))}
    if args.extra:
        result.update(json.loads(args.extra.read_text(encoding="utf-8")))
    args.out.write_text(json.dumps(rounded(result, 4), separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"{', '.join(k for k in result if isinstance(result[k], dict))} -> {args.out}")


if __name__ == "__main__":
    main()
