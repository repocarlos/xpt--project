"""Join venue prices with the NBM run that was public at each decision time.

    python3 -m weather.explainer.panel        # kalshi_panel.csv + nbm/*.json -> panel.csv

For every (contract, decision time) row, pick the most recent NBM cycle whose
bulletin was published (cycle time + ``PUBLICATION_LAG_H``) at or before the
decision time, then compute the model probability of the contract's YES
outcome with lower/upper bounds from the bulletin's whole-number rounding.

Which NBM column answers which contract:

=========  ===============================  =====================================
variable   NBM column                       window caveat
=========  ===============================  =====================================
high       TXN at 00 UTC on event date + 1  NBM: ~7 a.m.–7 p.m.; contract: whole day
low        TXN at 12 UTC on event date      NBM: ~7 p.m.–7 a.m.; contract: whole day
rain_day   Q24 ending 12 UTC on date + 1    NBM: 12–12 UTC; contract: local calendar day
=========  ===============================  =====================================

Monthly totals have no direct NBM equivalent; those rows keep empty model
columns and are scored on calibration only.
"""
from __future__ import annotations

import argparse
import csv
import json
from bisect import bisect_right
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from .ladder import bin_from_kalshi
from .nbm import PUBLICATION_LAG_H, precipitation_exceedance, temperature_bin

MODEL_FIELDS = ["model_prob", "model_low", "model_high", "model_issued_utc", "model_age_h"]


class NBMArchive:
    def __init__(self, folder: Path):
        self.files = []
        for path in sorted(folder.glob("*_*.json")):
            stem = path.stem
            cycle = datetime.strptime(stem, "%Y%m%d_%H").replace(tzinfo=timezone.utc)
            self.files.append((cycle + timedelta(hours=PUBLICATION_LAG_H), cycle, path))
        self.available = [f[0] for f in self.files]
        self._cache: dict[Path, dict] = {}

    def _load(self, path: Path) -> dict:
        if path not in self._cache:
            if len(self._cache) > 64:
                self._cache.clear()
            self._cache[path] = json.loads(path.read_text(encoding="utf-8"))
        return self._cache[path]

    def latest(self, station: str, decision: datetime, needs: datetime, lookback: int = 6) -> Optional[tuple[datetime, dict]]:
        """Most recent published cycle that covers ``station`` and valid time ``needs``."""
        index = bisect_right(self.available, decision) - 1
        for i in range(index, max(-1, index - lookback), -1):
            _, cycle, path = self.files[i]
            block = self._load(path)["stations"].get(station)
            if block and needs.isoformat() in block["columns"]:
                return cycle, block
        return None


def _num(value) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def model_for_row(row: dict, archive: NBMArchive) -> dict:
    empty = {k: "" for k in MODEL_FIELDS}
    station, variable = row.get("station"), row.get("variable")
    if not station or variable not in {"high", "low", "rain_day", "snow_day"}:
        return empty
    day = date.fromisoformat(row["event_date"])
    decision = datetime.fromisoformat(row["decision_time_utc"])
    if variable == "high":
        valid = datetime(day.year, day.month, day.day, tzinfo=timezone.utc) + timedelta(days=1)
    elif variable == "low":
        valid = datetime(day.year, day.month, day.day, 12, tzinfo=timezone.utc)
    else:
        valid = datetime(day.year, day.month, day.day, 12, tzinfo=timezone.utc) + timedelta(days=1)
    found = archive.latest(station, decision, valid)
    if not found:
        return empty
    cycle, block = found
    if variable in {"high", "low"}:
        b = bin_from_kalshi({"ticker": row.get("ticker"), "strike_type": row.get("strike_type"),
                             "floor_strike": row.get("floor_strike"), "cap_strike": row.get("cap_strike")})
        probs = temperature_bin(block, valid, b.low, b.high)
    else:
        floor = _num(row.get("floor_strike")) or 0.0
        threshold = max(0.01, floor + (0.01 if row.get("strike_type") == "greater" else 0.0))
        probs = precipitation_exceedance(block, valid, threshold, snow=(variable == "snow_day"))
        if probs and row.get("strike_type") == "less":
            probs = (1 - probs[0], 1 - probs[2], 1 - probs[1])
    if not probs:
        return empty
    return {"model_prob": round(probs[0], 5), "model_low": round(probs[1], 5), "model_high": round(probs[2], 5),
            "model_issued_utc": cycle.isoformat(), "model_age_h": round((decision - cycle).total_seconds() / 3600, 2)}


def build_panel(market_csv: Path, nbm_folder: Path, out_csv: Path) -> tuple[int, int]:
    archive = NBMArchive(nbm_folder)
    rows_out = matched = 0
    with market_csv.open(newline="", encoding="utf-8") as src, out_csv.open("w", newline="", encoding="utf-8") as dst:
        reader = csv.DictReader(src)
        writer = csv.DictWriter(dst, fieldnames=list(reader.fieldnames) + MODEL_FIELDS)
        writer.writeheader()
        for row in reader:
            model = model_for_row(row, archive)
            matched += bool(model["model_prob"] != "")
            writer.writerow({**row, **model})
            rows_out += 1
    return rows_out, matched


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--markets", type=Path, default=Path("weather/data/kalshi_panel.csv"))
    parser.add_argument("--nbm", type=Path, default=Path("weather/data/nbm"))
    parser.add_argument("--out", type=Path, default=Path("weather/data/panel.csv"))
    args = parser.parse_args(argv)
    total, matched = build_panel(args.markets, args.nbm, args.out)
    print(f"{total} rows, {matched} with an NBM probability ({matched / max(total, 1):.0%}) -> {args.out}")


if __name__ == "__main__":
    main()
