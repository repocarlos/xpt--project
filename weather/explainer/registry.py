"""Which weather markets exist, what they measure, and which station settles them.

Series are discovered from the venue at collection time; this module only
knows how to *classify* a series and how to find its settlement station.

Settlement station is the single most common trap: in the same city the
temperature and rain contracts can settle at different airports (Chicago
temperature at Midway, Chicago rain at O'Hare). We therefore read the station
from each market's own rule text, never from the city name:

1. Kalshi temperature rules name the NWS climate report, e.g. "New York City
   (CLINYC)". The three letters after CLI are the station: CLINYC -> KNYC,
   CLIMDW -> KMDW.
2. Otherwise we match station names in the rule text (``STATION_NAMES``).
3. Anything unmatched is kept but flagged ``station=None`` so it is excluded
   from model comparisons instead of being compared with the wrong place.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Optional

# ICAO -> (display city, IANA time zone). Extend as new cities are listed.
STATIONS: dict[str, tuple[str, str]] = {
    "KNYC": ("New York (Central Park)", "America/New_York"),
    "KLGA": ("New York (LaGuardia)", "America/New_York"),
    "KJFK": ("New York (JFK)", "America/New_York"),
    "KMDW": ("Chicago (Midway)", "America/Chicago"),
    "KORD": ("Chicago (O'Hare)", "America/Chicago"),
    "KMIA": ("Miami", "America/New_York"),
    "KAUS": ("Austin", "America/Chicago"),
    "KDEN": ("Denver", "America/Denver"),
    "KLAX": ("Los Angeles", "America/Los_Angeles"),
    "KPHL": ("Philadelphia", "America/New_York"),
    "KDFW": ("Dallas–Fort Worth", "America/Chicago"),
    "KDAL": ("Dallas (Love Field)", "America/Chicago"),
    "KHOU": ("Houston (Hobby)", "America/Chicago"),
    "KIAH": ("Houston (Intercontinental)", "America/Chicago"),
    "KPHX": ("Phoenix", "America/Phoenix"),
    "KSFO": ("San Francisco", "America/Los_Angeles"),
    "KSEA": ("Seattle", "America/Los_Angeles"),
    "KLAS": ("Las Vegas", "America/Los_Angeles"),
    "KBOS": ("Boston", "America/New_York"),
    "KATL": ("Atlanta", "America/New_York"),
    "KDCA": ("Washington DC", "America/New_York"),
    "KMSP": ("Minneapolis", "America/Chicago"),
    "KMSY": ("New Orleans", "America/Chicago"),
    "KSAT": ("San Antonio", "America/Chicago"),
    "KOKC": ("Oklahoma City", "America/Chicago"),
    "KDTW": ("Detroit", "America/Detroit"),
    "KBNA": ("Nashville", "America/Chicago"),
    "KSLC": ("Salt Lake City", "America/Denver"),
    "KPDX": ("Portland", "America/Los_Angeles"),
    "KSAN": ("San Diego", "America/Los_Angeles"),
    "KEWR": ("Newark", "America/New_York"),
    "KTTN": ("Trenton", "America/New_York"),
    "KSDF": ("Louisville", "America/New_York"),
    "KMCO": ("Orlando", "America/New_York"),
    "KTPA": ("Tampa", "America/New_York"),
    "KMKE": ("Milwaukee", "America/Chicago"),
    "KPIT": ("Pittsburgh", "America/New_York"),
    "KONT": ("Ontario, CA", "America/Los_Angeles"),
}

# ICAO -> (longitude, latitude), for the dashboard map.
COORDINATES: dict[str, tuple[float, float]] = {
    "KNYC": (-73.97, 40.78), "KLGA": (-73.87, 40.78), "KJFK": (-73.78, 40.64), "KMDW": (-87.75, 41.79),
    "KORD": (-87.90, 41.98), "KMIA": (-80.29, 25.79), "KAUS": (-97.67, 30.19), "KDEN": (-104.67, 39.86),
    "KLAX": (-118.41, 33.94), "KPHL": (-75.24, 39.87), "KDFW": (-97.04, 32.90), "KDAL": (-96.85, 32.85),
    "KHOU": (-95.28, 29.65), "KIAH": (-95.34, 29.98), "KPHX": (-112.01, 33.43), "KSFO": (-122.38, 37.62),
    "KSEA": (-122.31, 47.45), "KLAS": (-115.15, 36.08), "KBOS": (-71.01, 42.36), "KATL": (-84.43, 33.64),
    "KDCA": (-77.04, 38.85), "KMSP": (-93.22, 44.88), "KMSY": (-90.26, 29.99), "KSAT": (-98.47, 29.53),
    "KOKC": (-97.60, 35.39), "KDTW": (-83.35, 42.21), "KBNA": (-86.68, 36.12), "KSLC": (-111.98, 40.79),
    "KPDX": (-122.60, 45.59), "KSAN": (-117.19, 32.73),
    "KEWR": (-74.17, 40.69), "KTTN": (-74.81, 40.28), "KSDF": (-85.74, 38.18), "KMCO": (-81.31, 28.43),
    "KTPA": (-82.53, 27.98), "KMKE": (-87.90, 42.95), "KPIT": (-80.23, 40.49), "KONT": (-117.60, 34.06),
}

# Name fragments found in rule text -> ICAO. Order matters: more specific first.
STATION_NAMES: list[tuple[str, str]] = [
    ("central park", "KNYC"), ("laguardia", "KLGA"), ("la guardia", "KLGA"), ("kennedy", "KJFK"),
    ("midway", "KMDW"), ("o'hare", "KORD"), ("ohare", "KORD"),
    ("miami international", "KMIA"), ("austin-bergstrom", "KAUS"), ("austin bergstrom", "KAUS"),
    ("camp mabry", None),  # Austin's other official site: refuse to guess
    ("denver international", "KDEN"), ("los angeles international", "KLAX"), ("lax", "KLAX"),
    ("philadelphia international", "KPHL"), ("dallas/fort worth", "KDFW"), ("dfw", "KDFW"),
    ("love field", "KDAL"), ("hobby", "KHOU"), ("bush intercontinental", "KIAH"),
    ("sky harbor", "KPHX"), ("san francisco international", "KSFO"), ("sfo", "KSFO"),
    ("seattle-tacoma", "KSEA"), ("sea-tac", "KSEA"), ("harry reid", "KLAS"), ("mccarran", "KLAS"),
    ("logan", "KBOS"), ("hartsfield", "KATL"), ("reagan national", "KDCA"),
    ("minneapolis", "KMSP"), ("armstrong", "KMSY"), ("san antonio international", "KSAT"),
    ("will rogers", "KOKC"), ("detroit metro", "KDTW"), ("nashville international", "KBNA"),
]

CLI_PATTERN = re.compile(r"\bCLI([A-Z]{3})\b")


def station_from_rules(rules: str) -> Optional[str]:
    """Settlement station (ICAO) named in a market's rule text, or None."""
    if not rules:
        return None
    match = CLI_PATTERN.search(rules)
    if match:
        return "K" + match.group(1)
    lowered = rules.lower()
    for fragment, icao in STATION_NAMES:
        if fragment in lowered:
            return icao
    return None


VARIABLES = {
    "high": "Daily high temperature",
    "low": "Daily low temperature",
    "rain_day": "Measurable rain on the day",
    "rain_month": "Monthly rainfall total",
    "snow_month": "Monthly snowfall total",
    "snow_day": "Daily snowfall",
    "hourly_temp": "Temperature at a given hour",
}


def classify_series(ticker: str, title: str) -> Optional[str]:
    """Map a series to a variable key, or None if out of scope."""
    t = (title or "").lower()
    k = (ticker or "").upper()
    if "highest temperature" in t or k.startswith("KXHIGH"):
        return "high"
    if "lowest temperature" in t or k.startswith("KXLOW"):
        return "low"
    if "snow" in t:
        return "snow_month" if ("month" in t or k.endswith("M")) else "snow_day"
    if "rain" in t or k.startswith("KXRAIN"):
        return "rain_month" if ("month" in t or "inches" in t) else "rain_day"
    if k.startswith("KXTEMP") or "temperature in" in t:
        return "hourly_temp"
    return None


@dataclass(frozen=True)
class MarketKey:
    """One row of the league table: a venue, variable and settlement station."""
    venue: str
    variable: str
    station: str

    @property
    def city(self) -> str:
        return STATIONS.get(self.station, (self.station, ""))[0]

    @property
    def label(self) -> str:
        return f"{self.city} · {VARIABLES.get(self.variable, self.variable)}"

    @property
    def id(self) -> str:
        return f"{self.venue}:{self.variable}:{self.station}"


def timezone_for(station: str) -> Optional[str]:
    entry = STATIONS.get(station)
    return entry[1] if entry else None
