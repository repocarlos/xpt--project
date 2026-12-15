"""What each venue's NYC daily-high contract actually settles on.

Two contracts with the same headline ("Highest temperature in NYC") can be
different bets. Kalshi's KXHIGHNY settles on the New York Central Park
climate report; Polymarket's daily NYC market resolves on the LaGuardia
Airport station via Wunderground. The two stations routinely differ by a
degree or more, so a price gap between venues is not by itself a mispricing.

Always prefer the rule text attached to the market itself (``rules_primary``)
over these defaults: venues revise their rules and sources.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class ContractSpec:
    venue: str
    series: str
    city: str
    variable: str
    station_code: str
    station_name: str
    resolution_source: str
    day_definition: str
    bin_width_f: int
    note: str

    def to_dict(self) -> dict:
        return asdict(self)


KALSHI_NYC_HIGH = ContractSpec(
    venue="Kalshi",
    series="KXHIGHNY",
    city="New York City",
    variable="daily maximum temperature (°F)",
    station_code="CLINYC / KNYC",
    station_name="Central Park",
    resolution_source="Daily climate report for Central Park, as named in each market's rules",
    day_definition="Climate-report day. NWS climate reports use local standard time, i.e. 1 a.m.–1 a.m. during daylight saving; confirm against the market rules",
    bin_width_f=2,
    note="Two-degree bins plus open-ended tails; whole-degree reported values.",
)

POLYMARKET_NYC_HIGH = ContractSpec(
    venue="Polymarket",
    series="highest-temperature-in-nyc",
    city="New York City",
    variable="daily maximum temperature (°F)",
    station_code="KLGA",
    station_name="LaGuardia Airport",
    resolution_source="Wunderground history for the LaGuardia Airport station, as named in each market's rules",
    day_definition="Calendar day as shown by the resolution source",
    bin_width_f=2,
    note="Different station from Kalshi: Central Park and LaGuardia often differ by 1–3°F.",
)

SPECS = {spec.series: spec for spec in (KALSHI_NYC_HIGH, POLYMARKET_NYC_HIGH)}


def same_underlying(a: ContractSpec, b: ContractSpec) -> tuple[bool, str]:
    """Return whether two specs settle on the same measurement, and why not."""
    if a.station_code != b.station_code:
        return False, (f"{a.venue} settles on {a.station_name}; {b.venue} settles on "
                       f"{b.station_name}. A price gap can be a real weather difference.")
    if a.resolution_source != b.resolution_source:
        return False, "Same station, different publishing source: values can differ by rounding or revisions."
    return True, "Same station and source."
