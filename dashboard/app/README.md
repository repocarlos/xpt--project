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

## Weather

The Weather tab has two views:

- **League table · all markets** (`weather-league.js`, data in `weather-league.json`). Every city's temperature and rain market is scored against outcomes and against NOAA's National Blend of Models. The view shows calibration, skill vs NOAA with date-bootstrap intervals, an encompassing test for markets that ignore NOAA, information value, after-fee paper P&L, a by-station comparison, and correlation heatmaps of market errors and of disagreement with NOAA. Until real history is collected it shows a clearly labeled **synthetic method check** with planted behaviors.
- **Reading card · one event** (`weather-view.js`, data in `weather-card.json`). One NYC event explained in five steps from the stored October 28 snapshot.

Build both from the repository root (details in `weather/explainer/README.md`):

```sh
python3 -m weather.explainer.pipeline --days 180   # real data; needs internet; writes git-ignored weather/data/
python3 -m weather.explainer.build_card            # reading card
python3 -m unittest weather.explainer.test_explainer
```

The earlier synthetic 2025 explorer (7,300 generated contracts) was removed from the app; it remains in git history. Synthetic fixtures are still the right tool for testing calculations, but they cannot support conclusions about real markets.

The Cross-venue tab remains a placeholder until its reviewed study data and findings are integrated. Missing values are shown as unavailable, not zero.
