"""Build the Weather tab's reading card from a market snapshot and an NBM bulletin.

    python3 -m weather.explainer.build_card \
        --market weather/kalshi_market_snapshot.json \
        --nbm weather/nbm_knyc_nbp_summary.json \
        [--history weather/data/kalshi_history.csv] \
        --out dashboard/app/weather-card.json
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from . import calibration
from .compare import _parse_time, compare, explanation_checks, headline
from .contracts import KALSHI_NYC_HIGH, POLYMARKET_NYC_HIGH, same_underlying
from .forecast import from_summary_json
from .ladder import bin_from_kalshi, market_view, range_text

DATA_NOTICE = (
    "Single real Kalshi snapshot and NOAA bulletin already stored in the project repository, shown for internal "
    "educational review. Source-use permission for venue data is not yet recorded (GRO-73): do not publish or "
    "redistribute these figures."
)


def build(market_path: Path, nbm_path: Path, history_path: Path | None = None,
          observed_high_so_far: int | None = None) -> dict:
    snapshot = json.loads(market_path.read_text(encoding="utf-8"))
    nbm = from_summary_json(json.loads(nbm_path.read_text(encoding="utf-8")))
    bins = [bin_from_kalshi(m) for m in snapshot["markets"]]
    view = market_view(bins)
    rows = compare(view, nbm)
    snapshot_utc = _parse_time(snapshot.get("fetched_at_utc", ""))
    checks = explanation_checks(view, nbm, KALSHI_NYC_HIGH, snapshot_utc, rows, observed_high_so_far)
    head = headline(view, nbm, rows, checks)
    venues_same, venue_note = same_underlying(KALSHI_NYC_HIGH, POLYMARKET_NYC_HIGH)

    track = None
    if history_path and history_path.exists():
        track = calibration.score(calibration.load_rows(history_path))
        track["source"] = str(history_path)

    lo, hi = view.central_range
    close_times = sorted({m.get("close_time") for m in snapshot["markets"] if m.get("close_time")})
    return {
        "schema": "weather-reading-card/1",
        "generated_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "data_status": "real_snapshot_internal",
        "data_notice": DATA_NOTICE,
        "event": {
            "series": snapshot.get("series_ticker"),
            "event_ticker": snapshot["markets"][0].get("event_ticker"),
            "date": snapshot.get("event_date_local"),
            "prices_at_utc": snapshot.get("fetched_at_utc"),
            "close_time_utc": close_times[-1] if close_times else None,
            "rules_example": view.bins[len(view.bins) // 2].rules,
            "source_url": snapshot.get("url"),
        },
        "contract": KALSHI_NYC_HIGH.to_dict(),
        "other_venue": {**POLYMARKET_NYC_HIGH.to_dict(), "same_underlying": venues_same, "comparison_note": venue_note},
        "market": {
            "most_likely": view.most_likely.short_label(),
            "most_likely_probability": view.most_likely.implied,
            "central_range": range_text(lo, hi),
            "central_range_probability": view.coverage,
            "overround": view.overround, "sum_bids": view.sum_bids, "sum_asks": view.sum_asks,
            "ladder_problems": view.problems,
        },
        "forecast": {
            "name": "NOAA National Blend of Models (NBM) station guidance",
            "station": nbm.station, "cycle_utc": nbm.cycle_utc, "valid_time_utc": nbm.valid_time_utc,
            "mean_f": nbm.mean, "sd_f": nbm.sd, "percentiles_f": nbm.percentiles,
            "summary": nbm.summary_text(), "window_note": nbm.window_note, "source_url": nbm.source_url,
        },
        "headline": head,
        "rows": rows,
        "checks": [c.to_dict() for c in checks],
        "track_record": track,
        "track_record_howto": "python3 -m weather.explainer.fetch_kalshi --days 120 && python3 -m weather.explainer.build_card --history weather/data/kalshi_history.csv",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--market", type=Path, default=Path("weather/kalshi_market_snapshot.json"))
    parser.add_argument("--nbm", type=Path, default=Path("weather/nbm_knyc_nbp_summary.json"))
    parser.add_argument("--history", type=Path, default=Path("weather/data/kalshi_history.csv"))
    parser.add_argument("--observed-high-so-far", type=int, default=None)
    parser.add_argument("--out", type=Path, default=Path("dashboard/app/weather-card.json"))
    args = parser.parse_args()
    card = build(args.market, args.nbm, args.history, args.observed_high_so_far)
    args.out.write_text(json.dumps(card, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(card["headline"], indent=2))
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
