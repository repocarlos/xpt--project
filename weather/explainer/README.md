# Weather market trust league

**Question:** for each weather market (city × contract type), can a retail reader trust the price? Does it beat NOAA's free forecast, does it ignore it, and do its errors move with other cities?

Everything here is standard-library Python 3.10+. Tests: `python3 -m unittest weather.explainer.test_explainer`.

## Run it on real data

Run this on a machine with internet access, from the repository root:

```sh
python3 -m weather.explainer.pipeline --days 180
python3 -m http.server 8000 --directory dashboard/app    # open http://127.0.0.1:8000/#/studies/weather
```

| Step | Module | Output |
|---|---|---|
| 1. Resolved Kalshi weather markets for every series it finds (daily high, low, rain; monthly rain and snow), with prices at fixed decision times taken from hourly candles | `fetch_kalshi` | `weather/data/kalshi_panel.csv` |
| 2. NOAA NBM station bulletins for every station in `registry.STATIONS` | `nbm` | `weather/data/nbm/*.json` |
| 3. Join each price to the NBM run already published at that time | `panel` | `weather/data/panel.csv` |
| 4. Score every market | `trust` | `dashboard/app/weather-league.json` |
| 5. When and where daily markets fail: by month, price level and surprise | `deep` | `dashboard/app/weather-deep.json` |

Steps 1–2 resume where they stopped. `weather/data/` is git-ignored. **Do not commit venue data until source-use permission is recorded (GRO-73).** NOAA data is public.

If the NBM archive no longer holds older cycles, step 2 lists the missing ones. Keep running `python3 -m weather.explainer.nbm` daily (or as a scheduled job) so the paired history grows from now on. Calibration of the market alone does not need NBM.

## What is measured

For contract $i$: $p_i$ is the market's YES midpoint, $f_i$ the NOAA probability and $y_i \in \{0,1\}$ the outcome. All of these are computed per market and per decision time.

- **Calibration:** Brier score $\frac1N\sum(p_i-y_i)^2$ with Murphy's decomposition (reliability − resolution + uncertainty), the expected calibration error, and the slope $b$ in $\operatorname{logit}P(y=1)=a+b\,\operatorname{logit}p$. $b<1$ means prices are too extreme; $b>1$ means they are too timid.
- **Skill vs NOAA:** $BSS=1-BS_{\text{market}}/BS_{\text{NOAA}}$ on the same contracts. The 95% interval comes from resampling whole *dates*, because contracts on the same date share the weather.
- **Does the market use NOAA?** The encompassing regression $\operatorname{logit}P(y=1)=\alpha+\beta_1\operatorname{logit}p+\beta_2\operatorname{logit}f$ with date-clustered errors. A significantly positive $\beta_2$ means the free forecast still predicts outcomes once you know the price: the market leaves public information on the table. Flags are controlled at a 10% Benjamini–Hochberg false-discovery rate across all markets.
- **Information value:** the log-likelihood gain per contract from adding the price to NOAA, and the reverse.
- **Paper rule after fees:** buy when NOAA exceeds the ask plus the Kalshi taker fee by 5 points. The P&L comes with a date-bootstrap interval. It checks whether a gap survives costs; it is not a strategy (no size or slippage is modeled).
- **Correlation:** for each event, the market-implied mean minus the settled value (temperature) or $p-y$ (rain), and the market's disagreement with NOAA. *Disagreement* correlations strip out shared weather, so they show shared trader habits.
- **Verdict:** the first rule that matches. *Can't tell yet*: under 60 dates, or no NOAA comparison. *Use NOAA instead*: the whole 95% skill interval is below zero and the gap is at least 2%. *Be careful*: a test found a fault (ignores NOAA, too extreme, wide spread), or the data cannot rule out being 5% worse than NOAA. *Trust the price*: none of these. The slope test is also corrected at a 10% false-discovery rate.
- **Trust score** (full table only; the verdict does not use it): $100\times(0.35\,\text{calibration}+0.35\,\text{skill}+0.15\,\text{liquidity}+0.15\,\text{evidence})$, with each component shown in the dashboard. It is a reading aid; the components are the evidence.

## Traps the code handles

- **Settlement station comes from each contract's rules**, not the city name. Chicago temperature settles at Midway, while Chicago rain settles at O'Hare. Unreadable stations are excluded from NOAA comparisons rather than guessed.
- **No look-ahead.** Prices come from the last hourly candle that closed before the decision time. NBM runs count only from cycle time + 1.5 h.
- **Rounding.** NBM text guidance is in whole degrees and percentiles. Temperature probabilities carry the span that rounding allows. Rain probabilities use exact percentile bounds.
- **Window mismatch.** The NBM daytime maximum (~7 a.m.–7 p.m.) and 12–12 UTC precipitation do not match the contract's whole day exactly. This biases NOAA slightly against itself, and the dashboard says so.

## Method check

`synthetic_panel.py` generates labeled synthetic panels with **planted** behaviors: informed markets, groups that share a mistake, markets that ignore the forecast, overconfident ones, thin ones, ones that fail in winter, and many that simply copy the forecast. The tests use the 12-market panel. The dashboard shows the national one (`--national`): 68 markets over a year, 25 of them with planted faults. All 25 are flagged; 4 of the 43 healthy ones are marked "Be careful".

`synthetic_seasonal.py` invents the snow, hurricane and ski results. Its "usual" values are rough magnitudes, not records.

## Next steps

- **Lead–lag:** does a market move before or after each NBM run? This needs the intraday candles that `fetch_kalshi` already reads.
- **Monthly rain and snow:** add a benchmark built from the amount observed so far, NBM for days 1–7, and climatology after that.
- **Gridded NBM:** the GRIB2 files carry decimals and would remove the rounding span. They are larger; stream only the needed points.
