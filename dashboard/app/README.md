# Prediction Markets Research Dashboard

This is a portable static prototype built with HTML, CSS, and JavaScript. It has no package manager, build step, backend, credential, or external API request. The landing page links to three study tabs: Weather, Polymarket vs Kalshi, and Options. The refreshed interface uses a midnight-blue canvas, higher-contrast panels, and a clear active-tab state.

## Run the repository version

From the repository root:

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory dashboard/app
```

Open `http://127.0.0.1:8000/`. The repository intentionally does not include the historical options source dataset. Without the separate local educational bundle, the Options tab shows a clear unavailable state instead of substituting values or requesting live data.

## Local options showcase

The separate `options-research-dashboard-local.zip` archive contains the app plus the project-approved temporary historical SPY sample in `app/options-data.js`. Keep that archive local and temporary; do not deploy, publish, redistribute, or use it commercially. The archive includes its own usage and attribution note. Extract it, enter the `options-dashboard-bundle` directory, and run:

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory app
```

The local bundle works without internet access. Remove the local copy when the educational showcase is taken down.

## Options view

The Options tab presents one daily expiry slice at a time. Readers can select a session with a calendar picker, smoothing strength (`λ`), and call-tail assumption. The calendar shows the sample's date range; dates without archived observations show an unavailable message. The tab shows historical PM YES prices, the monotone smoothed curve, a one-lognormal fit, candidate strike IV diagnostics, per-session quality measures, and the full-sample sensitivity summary.

The results are exploratory model diagnostics. Raw curves are non-monotone in 82 of 83 sessions; inferred volatility changes substantially across smoothing choices. The curves do not use historical bid/ask or depth, and the fitted forward comes from the same PM prices. The tab does not show a PM-versus-listed IV gap, claim executable prices, or recommend a trade. A separate text card describes the limitations of post-close listed-IV context; it is not a matched benchmark.

## Weather reading card

The Weather tab explains one NYC daily-high event from a stored snapshot, in five steps:

1. **What is the bet?** Settlement station, official source, which hours count, and the rule text. It also warns that Polymarket's NYC market settles at LaGuardia, not Central Park, so the two venues are not the same bet.
2. **What the market and NOAA expect.** The ladder of range prices, rescaled to 100%, is shown as the market's forecast next to NOAA's National Blend of Models (NBM) station guidance. NOAA publishes whole degrees, so each forecast bar carries the span that its rounding allows. A one-sentence verdict says whether any gap exceeds that span.
3. **Ordinary reasons for a gap.** Station, hours counted, forecast freshness, weather already observed, spreads, prices summing above 100%, trading volume, rounding.
4. **What acting would cost.** Bid/ask, Kalshi taker fee, and the break-even probability for buying YES or NO. A range is marked a *paper candidate* only if the forecast's whole rounding span clears that hurdle. That is a research flag, not advice.
5. **Track record.** Reliability diagrams and Brier scores from resolved history, once collected.

The card is `weather-card.json`, built by `weather/explainer` (standard-library Python):

```sh
python3 -m weather.explainer.build_card            # from the repository root
python3 -m unittest weather.explainer.test_explainer
```

To fill the track record, run the history collector on a machine with internet access. Its output stays in the git-ignored `weather/data/` until source-use permission is recorded (GRO-73):

```sh
python3 -m weather.explainer.fetch_kalshi --days 120
python3 -m weather.explainer.build_card --history weather/data/kalshi_history.csv
```

The earlier synthetic 2025 explorer (7,300 generated contracts) was removed from the app; it remains in git history. Synthetic fixtures are still the right tool for testing calculations, but they cannot support conclusions about real markets.

The Cross-venue tab remains a placeholder until its reviewed study data and findings are integrated. Missing values are shown as unavailable, not zero.
