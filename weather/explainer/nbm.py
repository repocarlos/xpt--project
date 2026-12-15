"""NOAA National Blend of Models (NBM) station guidance: download, parse, and turn into probabilities.

The NBP text bulletin is published every six hours (01, 07, 13, 19 UTC) for
thousands of U.S. stations at
``https://noaa-nbm-grib2-pds.s3.amazonaws.com/blend.YYYYMMDD/HH/text/blend_nbptx.tHHz``.
Rows used here (all values whole numbers):

* ``TXNMN/TXNSD/TXNP1..9``: mean, SD and 10/25/50/75/90th percentiles of the
  daytime maximum (columns valid 00 UTC) and night-time minimum (12 UTC), °F.
* ``Q24P1..9``: 24-hour precipitation percentiles, hundredths of an inch.
* ``S24P1..9``: 24-hour snowfall percentiles, tenths of an inch.

Values sit under a two-row header (days, then UTC hours) and some rows fill only
one column per day, so values are assigned to columns by *character position*,
not by order.

Run on a machine with internet access to record or backfill bulletins:

    python3 -m weather.explainer.nbm --start 2026-06-01 --end 2026-12-14

Parsed files go to ``weather/data/nbm/`` (git-ignored). NOAA data is public.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Optional

from .forecast import bin_probability, MIN_SIGMA
from .registry import STATIONS

URL = "https://noaa-nbm-grib2-pds.s3.amazonaws.com/blend.{d}/{h:02d}/text/blend_nbptx.t{h:02d}z"
CYCLES = (1, 7, 13, 19)
PUBLICATION_LAG_H = 1.5  # bulletins appear roughly 1–1.5 h after cycle time
HEADER = re.compile(r"^\s*([A-Z0-9]{3,5})\s+NBM V[\d.]+ NBP GUIDANCE\s+(\d\d/\d\d/\d{4})\s+(\d{4}) UTC")
PERCENTILES = (0.10, 0.25, 0.50, 0.75, 0.90)


def parse_block(lines: list[str]) -> dict:
    """Parse one station block into {station, issued_utc, columns[], fields{name: [..]}}."""
    match = HEADER.match(lines[0])
    if not match:
        raise ValueError("Not an NBP station block")
    station, mdy, hhmm = match.groups()
    issued = datetime.strptime(f"{mdy} {hhmm}", "%m/%d/%Y %H%M").replace(tzinfo=timezone.utc)
    day_line = lines[1]
    utc_line = next(line for line in lines[1:4] if line.strip().startswith("UTC"))
    # Column anchors: right edge of each hour token in the UTC row.
    anchors = [(m.end(), int(m.group())) for m in re.finditer(r"\d\d", utc_line)]
    days = [int(m.group(1)) for m in re.finditer(r"[A-Z]{3}\s+(\d{1,2})", day_line)]
    # Assign a calendar date to each anchor: days advance at each hour-00 token.
    columns, current, day_index = [], issued.date(), -1
    for _, hour in anchors:
        if hour == 0 or day_index == -1:
            day_index += 1
            dom = days[min(day_index, len(days) - 1)] if days else current.day
            candidate = current
            while candidate.day != dom:
                candidate += timedelta(days=1)
            current = candidate
        columns.append(datetime(current.year, current.month, current.day, hour, tzinfo=timezone.utc))
    fields: dict[str, list[Optional[int]]] = {}
    for line in lines[2:]:
        name = line[:7].strip()
        if not re.fullmatch(r"[A-Z0-9]{4,6}", name or "") or name in {"UTC", "FHR"}:
            continue
        values: list[Optional[int]] = [None] * len(anchors)
        for m in re.finditer(r"-?\d+", line[6:]):
            end = m.end() + 6
            nearest = min(range(len(anchors)), key=lambda i: abs(anchors[i][0] - end))
            if abs(anchors[nearest][0] - end) <= 3:
                values[nearest] = int(m.group())
        fields[name] = values
    return {"station": station, "issued_utc": issued.isoformat(),
            "columns": [c.isoformat() for c in columns], "fields": fields}


def iter_blocks(lines: Iterable[str], wanted: Optional[set[str]] = None) -> Iterable[dict]:
    block: list[str] = []
    for raw in lines:
        line = raw.rstrip("\n")
        if HEADER.match(line):
            block = [line]
            continue
        if block:
            if line.strip():
                block.append(line)
            else:
                if wanted is None or block[0].split()[0] in wanted:
                    yield parse_block(block)
                block = []
    if block and (wanted is None or block[0].split()[0] in wanted):
        yield parse_block(block)


def value_at(parsed: dict, field: str, valid: datetime) -> Optional[int]:
    iso = valid.isoformat()
    if iso not in parsed["columns"]:
        return None
    return parsed["fields"].get(field, [None] * len(parsed["columns"]))[parsed["columns"].index(iso)]


# ---------------------------------------------------------------- probabilities

def temperature_bin(parsed: dict, valid: datetime, low: Optional[int], high: Optional[int]) -> Optional[tuple[float, float, float]]:
    """(central, lower, upper) probability that the reported whole-degree value is in [low, high]."""
    mean, sd = value_at(parsed, "TXNMN", valid), value_at(parsed, "TXNSD", valid)
    if mean is None or sd is None:
        return None
    central = bin_probability(low, high, mean, max(MIN_SIGMA, sd))
    grid = [bin_probability(low, high, mu, max(MIN_SIGMA, s))
            for mu in [mean - 0.5 + k / 10 for k in range(11)]
            for s in [sd - 0.5 + k / 10 for k in range(11)]]
    return central, min(grid), max(grid)


def exceedance_from_percentiles(knots: list[Optional[float]], threshold: float) -> Optional[tuple[float, float, float]]:
    """P(X >= threshold) from 10/25/50/75/90th percentiles, with rigorous bounds.

    With q_k the published percentile at level p_k:
        P(X < t) >= max{p_k : q_k < t}  and  P(X < t) <= min{p_k : q_k >= t}.
    The central value interpolates linearly between the bracketing knots.
    """
    if any(k is None for k in knots):
        return None
    pairs = list(zip(PERCENTILES, knots))
    below = [p for p, q in pairs if q < threshold]
    above = [p for p, q in pairs if q >= threshold]
    f_low = max(below) if below else 0.0
    f_high = min(above) if above else 1.0
    if below and above:
        p0, q0 = max((p, q) for p, q in pairs if q < threshold)
        p1, q1 = min((p, q) for p, q in pairs if q >= threshold)
        central_f = p0 + (p1 - p0) * ((threshold - q0) / (q1 - q0) if q1 > q0 else 0.5)
    elif below:   # threshold above the 90th percentile: weakly identified tail inside [0, 10%]
        q75, q90 = knots[3], knots[4]
        central_f = 1 - 0.10 * math.exp(-(threshold - q90) / max(q90 - q75, 0.01))
    else:         # threshold at or below the 10th percentile
        central_f = f_high / 2
    central_f = min(max(central_f, f_low), f_high)
    return 1 - central_f, 1 - f_high, 1 - f_low


def precipitation_exceedance(parsed: dict, valid: datetime, inches: float, snow: bool = False) -> Optional[tuple[float, float, float]]:
    prefix, scale = ("S24P", 10.0) if snow else ("Q24P", 100.0)
    knots = [value_at(parsed, f"{prefix}{k}", valid) for k in (1, 2, 5, 7, 9)]
    if any(k is None for k in knots):
        return None
    return exceedance_from_percentiles([k / scale for k in knots], inches)


# ---------------------------------------------------------------- download

def fetch_cycle(day: date, cycle: int, wanted: set[str]) -> Optional[dict]:
    url = URL.format(d=day.strftime("%Y%m%d"), h=cycle)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "xpt-weather-research/1.0"}), timeout=180) as response:
            lines = (raw.decode("utf-8", "replace") for raw in response)
            stations = {b["station"]: b for b in iter_blocks(lines, wanted)}
    except urllib.error.HTTPError as error:
        if error.code in (403, 404):
            return None
        raise
    return {"url": url, "cycle_utc": datetime(day.year, day.month, day.day, cycle, tzinfo=timezone.utc).isoformat(),
            "stations": stations}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--start", type=date.fromisoformat, default=date.today() - timedelta(days=2))
    parser.add_argument("--end", type=date.fromisoformat, default=date.today())
    parser.add_argument("--cycles", type=int, nargs="*", default=list(CYCLES))
    parser.add_argument("--stations", nargs="*", default=sorted(STATIONS))
    parser.add_argument("--out", type=Path, default=Path("weather/data/nbm"))
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    wanted = set(args.stations)
    day, missing = args.start, []
    while day <= args.end:
        for cycle in args.cycles:
            target = args.out / f"{day:%Y%m%d}_{cycle:02d}.json"
            if target.exists():
                continue
            parsed = fetch_cycle(day, cycle, wanted)
            if parsed is None:
                missing.append(f"{day} {cycle:02d}Z")
                continue
            target.write_text(json.dumps(parsed), encoding="utf-8")
            print(f"{target.name}: {len(parsed['stations'])} stations")
            time.sleep(0.2)
        day += timedelta(days=1)
    if missing:
        print(f"Not available ({len(missing)}): {', '.join(missing[:10])}{' …' if len(missing) > 10 else ''}")
        print("Cycles missing from the archive cannot be backfilled; record them going forward instead.")


if __name__ == "__main__":
    main()
