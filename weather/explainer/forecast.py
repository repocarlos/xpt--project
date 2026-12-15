"""NOAA National Blend of Models (NBM) guidance as contract-bin probabilities.

The NBM station text bulletin (NBP) reports, for the daily maximum, a mean
(TXNMN), a standard deviation (TXNSD) and percentiles (TXNP1/2/5/7/9 = 10th,
25th, 50th, 75th, 90th), all rounded to whole degrees. Rounding matters for
two-degree bins: a published "mean 61, SD 1" is consistent with any true mean
in [60.5, 61.5) and any SD in [0.5, 1.5). We therefore report

* a central estimate from the published values, and
* a low/high bound per bin over that rounding box.

A market price inside the bound cannot be called different from the forecast
on the strength of this bulletin alone.

Bin probability for reported whole degrees [a, b] under X ~ N(mu, sigma^2):

    P(a <= round(X) <= b) = Phi((b + 0.5 - mu) / sigma) - Phi((a - 0.5 - mu) / sigma)
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Optional

from .ladder import Bin

NBM_FIELDS = ("TXNMN", "TXNSD", "TXNP1", "TXNP2", "TXNP5", "TXNP7", "TXNP9")
MIN_SIGMA = 0.5


def phi(z: float) -> float:
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def bin_probability(low: Optional[int], high: Optional[int], mu: float, sigma: float) -> float:
    upper = 1.0 if high is None else phi((high + 0.5 - mu) / sigma)
    lower = 0.0 if low is None else phi((low - 0.5 - mu) / sigma)
    return max(0.0, upper - lower)


@dataclass
class ForecastBin:
    probability: float
    low_bound: float
    high_bound: float


@dataclass
class NBMForecast:
    station: str
    cycle_utc: str
    valid_time_utc: str
    mean: int
    sd: int
    percentiles: dict  # {"p10": .., "p25": .., "p50": .., "p75": .., "p90": ..}
    source_url: str = ""
    window_note: str = ""

    def sigma_central(self) -> float:
        return max(MIN_SIGMA, float(self.sd))

    def bins(self, bins: list[Bin]) -> list[ForecastBin]:
        mus = [self.mean - 0.5, self.mean, self.mean + 0.4999]
        sigmas = sorted({max(MIN_SIGMA, self.sd - 0.5), self.sigma_central(), max(MIN_SIGMA, self.sd + 0.4999)})
        out = []
        for b in bins:
            central = bin_probability(b.low, b.high, self.mean, self.sigma_central())
            # Bin mass is unimodal in mu and monotone pieces in sigma, so a
            # modest grid over the rounding box finds the extremes reliably.
            grid = [bin_probability(b.low, b.high, mu, s)
                    for mu in [mus[0] + k * (mus[2] - mus[0]) / 10 for k in range(11)]
                    for s in [sigmas[0] + k * (sigmas[-1] - sigmas[0]) / 10 for k in range(11)]]
            out.append(ForecastBin(central, min(grid), max(grid)))
        return out

    def summary_text(self) -> str:
        p = self.percentiles
        return (f"Its central estimate for {self.station} is {self.mean}°F, with half of outcomes "
                f"between {p['p25']}° and {p['p75']}° and 80% between {p['p10']}° and {p['p90']}°.")


def from_summary_json(data: dict) -> NBMForecast:
    """Read the ``nbm_knyc_nbp_summary.json`` written by ``analyze_market.py``."""
    f = data["fields_first_valid_column_f"]
    return NBMForecast(
        station=data.get("station", ""),
        cycle_utc=data.get("cycle_utc", ""),
        valid_time_utc=data.get("target_valid_time_utc", ""),
        mean=int(f["TXNMN"]), sd=int(f["TXNSD"]),
        percentiles={"p10": f["TXNP1"], "p25": f["TXNP2"], "p50": f["TXNP5"], "p75": f["TXNP7"], "p90": f["TXNP9"]},
        source_url=data.get("url", ""),
        window_note=data.get("forecast_window_note", ""),
    )


def parse_bulletin(text: str, station: str = "KNYC", column: int = 0) -> dict:
    """Pull the daily-max fields for one station from an NBP text bulletin.

    ``column`` picks the forecast column within the TXN rows (0 = first valid
    time). Columns alternate max (00Z) and min (12Z); callers choose the max.
    """
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if re.match(rf"\s*{station}\s+NBM", line)), None)
    if start is None:
        raise ValueError(f"{station} not found in bulletin")
    fields = {}
    header = lines[start].strip()
    for line in lines[start + 1:]:
        if not line.strip():
            break
        parts = line.split(maxsplit=1)
        if parts and parts[0] in NBM_FIELDS and len(parts) > 1:
            values = re.findall(r"-?\d+", parts[1])
            if len(values) > column:
                fields[parts[0]] = int(values[column])
    missing = set(NBM_FIELDS) - set(fields)
    if missing:
        raise ValueError(f"Bulletin is missing {sorted(missing)}")
    return {"header": header, "fields": fields}
