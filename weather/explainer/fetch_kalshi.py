"""Collect resolved Kalshi NYC daily-high history for the track-record panel.

Run on a machine with internet access, from the repository root:

    python3 -m weather.explainer.fetch_kalshi --days 120 --out weather/data/kalshi_history.csv

For each settled KXHIGHNY market it records the YES bid/ask at fixed decision
times taken from hourly candlesticks, plus the settled result:

* ``day_before_noon``: 12:00 New York time on the day before the event
  (the decision time proposed in ``pilot-universe.md``);
* ``morning_of``: 08:00 New York time on the event day.

Older markets are served from the historical endpoint; the script tries the
live endpoint first and falls back. Output goes to ``weather/data/``, which is
git-ignored: **do not commit venue data until source-use permission is
recorded (GRO-73).** Uses the public, unauthenticated market-data API.
"""
from __future__ import annotations

import argparse
import csv
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://api.elections.kalshi.com/trade-api/v2"
NY = ZoneInfo("America/New_York")
LEADS = {"day_before_noon": (-1, 12), "morning_of": (0, 8)}
FIELDS = ["event_ticker", "event_date", "ticker", "label", "strike_type", "floor_strike", "cap_strike",
          "lead", "decision_time_utc", "yes_bid", "yes_ask", "volume", "result"]


def get(path: str, params: dict | None = None, retries: int = 4) -> dict:
    url = f"{BASE}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "xpt-weather-explainer/1.0"})
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 429 and attempt + 1 < retries:
                time.sleep(2 ** attempt)
                continue
            raise
    raise RuntimeError(f"Gave up on {url}")


def settled_markets(series: str, since: date) -> list[dict]:
    markets, cursor = [], None
    min_close = int(datetime.combine(since, datetime.min.time(), tzinfo=timezone.utc).timestamp())
    while True:
        params = {"series_ticker": series, "status": "settled", "limit": 1000, "min_close_ts": min_close}
        if cursor:
            params["cursor"] = cursor
        page = get("/markets", params)
        markets.extend(page.get("markets", []))
        cursor = page.get("cursor")
        if not cursor:
            return markets


def event_date(market: dict) -> date:
    # Event ticker like KXHIGHNY-26OCT28
    code = market["event_ticker"].split("-")[-1]
    return datetime.strptime(code, "%y%b%d").date()


def candles(series: str, ticker: str, start: int, end: int) -> list[dict]:
    params = {"start_ts": start, "end_ts": end, "period_interval": 60}
    try:
        return get(f"/series/{series}/markets/{ticker}/candlesticks", params).get("candlesticks", [])
    except urllib.error.HTTPError as error:
        if error.code not in (400, 404):
            raise
    return get(f"/historical/markets/{ticker}/candlesticks", params).get("candlesticks", [])


def _dollars(block: dict | None) -> float | None:
    if not block:
        return None
    if block.get("close_dollars") is not None:
        return float(block["close_dollars"])
    if block.get("close") is not None:  # older payloads: integer cents
        return float(block["close"]) / 100
    return None


def quote_at(rows: list[dict], when: int) -> tuple[float | None, float | None, float | None]:
    """Last hourly candle ending at or before ``when`` (no look-ahead)."""
    eligible = [r for r in rows if r.get("end_period_ts", 0) <= when]
    if not eligible:
        return None, None, None
    last = max(eligible, key=lambda r: r["end_period_ts"])
    return _dollars(last.get("yes_bid")), _dollars(last.get("yes_ask")), last.get("volume")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--series", default="KXHIGHNY")
    parser.add_argument("--days", type=int, default=120, help="How many days of settled events to collect")
    parser.add_argument("--out", type=Path, default=Path("weather/data/kalshi_history.csv"))
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)

    since = date.today() - timedelta(days=args.days)
    markets = settled_markets(args.series, since)
    print(f"{len(markets)} settled markets since {since}")
    with args.out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for index, market in enumerate(markets, 1):
            day = event_date(market)
            times = {lead: int(datetime.combine(day + timedelta(days=offset), datetime.min.time(), tzinfo=NY)
                               .replace(hour=hour).timestamp()) for lead, (offset, hour) in LEADS.items()}
            rows = candles(args.series, market["ticker"], min(times.values()) - 6 * 3600, max(times.values()) + 3600)
            for lead, when in times.items():
                bid, ask, volume = quote_at(rows, when)
                writer.writerow({
                    "event_ticker": market["event_ticker"], "event_date": day.isoformat(),
                    "ticker": market["ticker"], "label": market.get("yes_sub_title", ""),
                    "strike_type": market.get("strike_type"), "floor_strike": market.get("floor_strike"),
                    "cap_strike": market.get("cap_strike"), "lead": lead,
                    "decision_time_utc": datetime.fromtimestamp(when, timezone.utc).isoformat(),
                    "yes_bid": bid, "yes_ask": ask, "volume": volume, "result": market.get("result", ""),
                })
            if index % 50 == 0:
                print(f"  {index}/{len(markets)}")
            time.sleep(0.12)  # stay well under public rate limits
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
