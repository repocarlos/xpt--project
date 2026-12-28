"""Run the whole weather league pipeline on a machine with internet access.

    python3 -m weather.explainer.pipeline --days 180

1. ``fetch_kalshi``  resolved markets for every weather series -> weather/data/kalshi_panel.csv
2. ``nbm``           NOAA NBM bulletins for the same dates       -> weather/data/nbm/
3. ``panel``         join each price with the NBM run public at that time -> weather/data/panel.csv
4. ``trust``         score every market                           -> dashboard/app/weather-league.json
5. ``deep``          when and where they fail                    -> dashboard/app/weather-deep.json

Steps 1 and 2 resume where they stopped. Venue data stays in git-ignored
``weather/data/`` until source-use permission is recorded (GRO-73); the league
JSON is aggregate statistics, but check the permission before committing it.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta

from . import deep, fetch_kalshi, nbm, panel, trust


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=180)
    parser.add_argument("--series", nargs="*")
    parser.add_argument("--skip-fetch", action="store_true", help="Reuse data already in weather/data/")
    args = parser.parse_args(argv)
    if not args.skip_fetch:
        fetch_kalshi.main(["--days", str(args.days)] + (["--series", *args.series] if args.series else []))
        nbm.main(["--start", (date.today() - timedelta(days=args.days + 2)).isoformat(), "--end", date.today().isoformat()])
    panel.main([])
    trust.main([])
    deep.main([])


if __name__ == "__main__":
    main()
