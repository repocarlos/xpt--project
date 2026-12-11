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

## Weather event explorer

The Weather tab includes a compressed static bundle for the generated 2024–2025 fixture: 29,240 events, 116,960 decision snapshots, and all three fixture-model records at each snapshot. It provides family, city, year, and text filters; a paginated event register; and a date-windowed family timeline. The selected event's synthetic market-implied YES probability is the first chart, with one point per UTC decision date. If multiple eligible quote snapshots fall on one date, the chart uses that date's latest quote and the model probabilities recorded at the same decision time. Presets cover 30 days, 90 days, 6 months, 1 year, or all dates; the two-month calendar view selects an exact custom range and the slider pans it. Calendar days outside the filtered event coverage are disabled. Touchpad scrolling moves the page normally.

The chart uses the latest eligible quote snapshot on each UTC decision date and does not invent hourly prices between observations. Model values appear only when the fixture's alignment checks pass; values are not carried forward from earlier snapshots. The shaded model-disagreement band is based on dispersion among the three generated model fixtures with a 2.5 percentage-point display floor. It is an illustrative visualization, not a confidence interval or calibrated uncertainty estimate. The generated market prices, quote spread, model values, observations, and outcomes are simulated; forecast fixture probabilities were generated conditionally on fixture outcomes. Nothing in this preview is observed venue history or evidence of market inefficiency, model skill, or market correlation. The aligned time-series shape is intended to support later pairwise market-correlation analysis once permitted real market histories are available. The app makes no live market-data request.

The committed `weather-data.json.gz` bundle is reproducible from the synthetic fixture with:

```sh
python3 dashboard/app/build_weather_data.py weather/research/fixtures/synthetic_weather_timeseries.parquet dashboard/app/weather-data.json.gz
```

The fixture path is delivered by the Weather research work. The packer checks its SHA-256 before producing the dashboard bundle. The local app uses the browser's gzip decompression support and charts the selected event's daily decision snapshots directly. The Cross-venue tab remains a placeholder until its reviewed study data and findings are integrated. Missing values are shown as unavailable, not zero.
