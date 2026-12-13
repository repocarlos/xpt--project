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

The Weather tab includes a compressed, deterministic 2025-only synthetic bundle: 7,300 daily contracts across four weather families and five U.S. cities. Each daily contract has 24 hourly market quote snapshots and three synthetic forecast systems, each with four distinct runs at 00, 06, 12, and 18 UTC. Every quote is paired with the latest run at or before its decision time, so model probability and weather-value lines step at the cycle boundaries and remain unchanged between runs. Runs are assumed to be available at their nominal cycle time; actual operational publication delays are not modeled. The family charts summarize one latest quote and the latest in-day cycle per daily contract across 2025. Filters include family, city, and search; the paginated register covers the full filtered contract set. Presets cover 30 days, 90 days, 6 months, 1 year, or all dates; the two-month calendar view selects an exact custom range and the slider pans it. Calendar days outside the filtered event coverage are disabled. Touchpad scrolling moves the page normally.

The shaded model range uses the mean and sample standard deviation across three generated forecast series, with a 2.5 percentage-point display floor. It illustrates disagreement only; it is not a calibrated confidence interval, a fair-value estimate, or a real bid–ask estimate. Quotes, spread, forecast runs, observations, and outcomes are synthetic and do not represent Polymarket or operational forecast models. The four-cycle schedule resembles common operational ensemble run cadence but does not reproduce real model data, forecast skill, update latency, or forecast errors. Nothing in this preview is evidence of market inefficiency, forecast skill, or market correlation. No live market-data request is made.

The committed 2025 `weather-data.json.gz` bundle is reproducible with:

```sh
python3 dashboard/app/generate_synthetic_2025_weather.py dashboard/app/weather-data.json.gz
```

The generator uses a fixed seed derived from each event key, so the same inputs reproduce the same data. The local app uses browser gzip decompression. The Cross-venue tab remains a placeholder until its reviewed study data and findings are integrated. Missing values are shown as unavailable, not zero.
