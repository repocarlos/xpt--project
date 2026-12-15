"""Turn a weather prediction-market ladder into a plain-language reading.

The package answers four retail questions for one daily-high temperature event:

1. What exactly does the contract pay on? (``contracts``)
2. What does the market expect, read as a full distribution? (``ladder``)
3. What does NOAA's calibrated blend expect, with honest rounding bounds? (``forecast``)
4. Where they differ, what are the ordinary explanations, and what would it
   cost to act? (``compare``)

``calibration`` scores a market's track record once resolved history exists,
and ``fetch_kalshi`` collects that history on a machine with network access.
Everything is standard-library Python.
"""
