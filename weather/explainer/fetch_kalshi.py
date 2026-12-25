"""Collect resolved Kalshi weather markets (every city, every contract type) into one panel.

Run on a machine with internet access, from the repository root:

    python3 -m weather.explainer.fetch_kalshi --days 180
    python3 -m weather.explainer.fetch_kalshi --days 30 --series KXHIGHNY KXHIGHCHI   # quick test

What it does
------------
1. Discovers weather series (daily high, daily low, daily rain, monthly rain and
   snow) from the public market-data API. ``--series`` restricts the list.
2. For every settled event in the window it reads hourly candlesticks and
   records each contract's YES bid/ask at fixed *decision times* in the
   settlement station's local time zone (see ``LEADS``). Only candles that
   closed at or before the decision time are used: no look-ahead.
3. Reads the settlement station from each contract's own rules (see
   ``registry.station_from_rules``) and stores the settled result and value.

Output is appended to ``weather/data/kalshi_panel.csv`` (git-ignored), and
already-collected events are skipped, so an interrupted run can be resumed.
**Do not commit venue data until source-use permission is recorded (GRO-73).**
"""
from __future__ import annotations

import argparse
import calendar
import csv
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .registry import classify_series, station_from_rules, timezone_for

BASE = "https://api.elections.kalshi.com/trade-api/v2"
SCOPE = {"high", "low", "rain_day", "rain_month", "snow_month"}

# Decision times per variable: (label, day offset from the event date, local hour).
# Monthly contracts use the day of month instead (offset counted from the 1st).
LEADS = {
    "high": [("day_before_noon", -1, 12), ("morning_of", 0, 8)],
    "low": [("day_before_noon", -1, 12), ("evening_before", -1, 20)],
    "rain_day": [("day_before_noon", -1, 12), ("morning_of", 0, 8)],
    "rain_month": [("month_day_1", 0, 12), ("month_day_15", 14, 12), ("month_last_week", -7, 12)],
    "snow_month": [("month_day_1", 0, 12), ("month_day_15", 14, 12), ("month_last_week", -7, 12)],
}

FIELDS = ["venue", "series", "variable", "station", "event_ticker", "event_date", "ticker", "label",
          "strike_type", "floor_strike", "cap_strike", "lead", "decision_time_utc", "yes_bid", "yes_ask",
          "volume", "open_interest", "result", "settled_value", "rules_excerpt"]


def get(path: str, params: dict | None = None, retries: int = 5) -> dict:
    url = f"{BASE}{path}" + (f"?{urllib.parse.urlencode(params, doseq=True)}" if params else "")
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "xpt-weather-research/1.0"})
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code in (429, 500, 502, 503) and attempt + 1 < retries:
                time.sleep(2 ** attempt)
                continue
            raise
        except urllib.error.URLError:
            if attempt + 1 < retries:
                time.sleep(2 ** attempt)
                continue
            raise
    raise RuntimeError(f"Gave up on {url}")


def discover_series(only: list[str] | None) -> list[tuple[str, str, str]]:
    """(ticker, title, variable) for in-scope weather series."""
    found = []
    payloads = []
    for params in ({"category": "Climate and Weather"}, {}):
        try:
            payloads.append(get("/series", params))
        except urllib.error.HTTPError:
            continue
        if payloads[-1].get("series"):
            break
    for payload in payloads:
        for series in payload.get("series", []) or []:
            ticker, title = series.get("ticker", ""), series.get("title", "")
            if only and ticker not in only:
                continue
            variable = classify_series(ticker, title)
            if variable in SCOPE:
                found.append((ticker, title, variable))
    if only:
        known = {t for t, _, _ in found}
        for ticker in only:  # allow explicit series even if discovery missed them
            if ticker not in known:
                found.append((ticker, ticker, classify_series(ticker, "") or "high"))
    return sorted(set(found))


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
        if not cursor or not page.get("markets"):
            return markets


def event_period(event_ticker: str) -> tuple[date, bool]:
    """(date, is_monthly) from an event ticker suffix such as 26OCT28 or 26NOV."""
    code = event_ticker.split("-")[-1]
    try:
        return datetime.strptime(code, "%y%b%d").date(), False
    except ValueError:
        return datetime.strptime(code, "%y%b").date(), True


def decision_times(variable: str, day: date, monthly: bool, tz_name: str) -> dict[str, int]:
    tz = ZoneInfo(tz_name)
    out = {}
    for label, offset, hour in LEADS[variable]:
        if monthly:
            last = calendar.monthrange(day.year, day.month)[1]
            target = day.replace(day=last) + timedelta(days=offset + 1) if offset < 0 else day + timedelta(days=offset)
        else:
            target = day + timedelta(days=offset)
        local = datetime(target.year, target.month, target.day, hour, tzinfo=tz)
        out[label] = int(local.timestamp())
    return out


def _dollars(block: dict | None) -> float | None:
    if not block:
        return None
    if block.get("close_dollars") is not None:
        return float(block["close_dollars"])
    if block.get("close") is not None:  # older payloads: integer cents
        return float(block["close"]) / 100
    return None


def quote_at(rows: list[dict], when: int) -> tuple[float | None, float | None, float | None, float | None]:
    """Last hourly candle ending at or before ``when`` (no look-ahead)."""
    eligible = [r for r in rows if r.get("end_period_ts", 0) <= when]
    if not eligible:
        return None, None, None, None
    last = max(eligible, key=lambda r: r["end_period_ts"])
    return _dollars(last.get("yes_bid")), _dollars(last.get("yes_ask")), last.get("volume"), last.get("open_interest")


def event_candles(series: str, event: str, markets: list[dict], start: int, end: int) -> dict[str, list[dict]]:
    """Candles for every contract in an event; one call where the API allows it."""
    params = {"start_ts": start, "end_ts": end, "period_interval": 60}
    try:
        payload = get(f"/series/{series}/events/{event}/candlesticks", params)
        tickers = payload.get("market_tickers") or []
        series_list = payload.get("market_candlesticks") or []
        if tickers and len(tickers) == len(series_list):
            return dict(zip(tickers, series_list))
    except urllib.error.HTTPError as error:
        if error.code not in (400, 404):
            raise
    out = {}
    for market in markets:
        ticker = market["ticker"]
        try:
            out[ticker] = get(f"/series/{series}/markets/{ticker}/candlesticks", params).get("candlesticks", [])
        except urllib.error.HTTPError as error:
            if error.code not in (400, 404):
                raise
            out[ticker] = get(f"/historical/markets/{ticker}/candlesticks", params).get("candlesticks", [])
    return out


def collected_events(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with path.open(newline="", encoding="utf-8") as handle:
        return {row["event_ticker"] for row in csv.DictReader(handle)}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=180, help="Settled events closing within this many days")
    parser.add_argument("--series", nargs="*", help="Only these series tickers")
    parser.add_argument("--out", type=Path, default=Path("weather/data/kalshi_panel.csv"))
    parser.add_argument("--pause", type=float, default=0.15, help="Seconds between API calls")
    args = parser.parse_args(argv)
    args.out.parent.mkdir(parents=True, exist_ok=True)

    series_list = discover_series(args.series)
    print(f"{len(series_list)} weather series in scope:", ", ".join(t for t, _, _ in series_list))
    done = collected_events(args.out)
    new_file = not args.out.exists()
    since = date.today() - timedelta(days=args.days)
    unmatched = set()
    with args.out.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        for series, title, variable in series_list:
            markets = settled_markets(series, since)
            by_event: dict[str, list[dict]] = {}
            for market in markets:
                by_event.setdefault(market["event_ticker"], []).append(market)
            todo = [e for e in by_event if e not in done]
            print(f"{series} ({variable}): {len(by_event)} events, {len(todo)} new")
            for index, event in enumerate(sorted(todo), 1):
                members = by_event[event]
                try:
                    day, monthly = event_period(event)
                except ValueError:
                    continue
                stations = {m["ticker"]: station_from_rules(m.get("rules_primary", "")) for m in members}
                tz_name = next((timezone_for(s) for s in stations.values() if s and timezone_for(s)), "America/New_York")
                times = decision_times(variable, day, monthly, tz_name)
                candles = event_candles(series, event, members, min(times.values()) - 6 * 3600, max(times.values()) + 3600)
                for market in members:
                    station = stations[market["ticker"]]
                    if station is None:
                        unmatched.add(series)
                    rows = candles.get(market["ticker"], [])
                    for lead, when in times.items():
                        bid, ask, volume, oi = quote_at(rows, when)
                        writer.writerow({
                            "venue": "kalshi", "series": series, "variable": variable, "station": station or "",
                            "event_ticker": event, "event_date": day.isoformat(), "ticker": market["ticker"],
                            "label": market.get("yes_sub_title", ""), "strike_type": market.get("strike_type", ""),
                            "floor_strike": market.get("floor_strike"), "cap_strike": market.get("cap_strike"),
                            "lead": lead, "decision_time_utc": datetime.fromtimestamp(when, timezone.utc).isoformat(),
                            "yes_bid": bid, "yes_ask": ask, "volume": volume, "open_interest": oi,
                            "result": market.get("result", ""), "settled_value": market.get("expiration_value", ""),
                            "rules_excerpt": (market.get("rules_primary") or "")[:240],
                        })
                handle.flush()
                if index % 25 == 0:
                    print(f"  {index}/{len(todo)}")
                time.sleep(args.pause)
    if unmatched:
        print("Series with contracts whose settlement station could not be read from the rules "
              f"(excluded from model comparisons): {', '.join(sorted(unmatched))}", file=sys.stderr)
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
