# Prediction Markets Research Dashboard

This is a portable static prototype built with HTML, CSS, and JavaScript. It has no package manager, build step, backend, credential, or external API request. The landing page links to three study tabs: Weather, Polymarket vs Kalshi, and Options. The interface uses a midnight-blue canvas, higher-contrast panels, and a clear active-tab state.

## Run the repository version

From the repository root:

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory dashboard/app
```

Open `http://127.0.0.1:8000/`. The repository does not include the historical options source dataset. Without the separate local educational bundle, the Options tab shows a clear unavailable state instead of substituting values or requesting live data. The Polymarket vs Kalshi tab loads only hand-authored synthetic fixtures from `app/cross-venue-data.js`; those values are not venue observations and are not empirical evidence.

## Local options showcase

The separate `options-research-dashboard-local.zip` archive contains the app plus the project-approved temporary historical SPY sample in `app/options-data.js`. Keep that archive local and temporary; do not deploy, publish, redistribute, or use it commercially. The archive includes its own usage and attribution note. Extract it, enter the `options-dashboard-bundle` directory, and run:

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory app
```

The local bundle works without internet access. Remove the local copy when the educational showcase is taken down.

## Options view

The Options tab presents one daily expiry slice at a time. Readers can select a session with a calendar picker, smoothing strength (`λ`), and call-tail assumption. The calendar shows the sample's date range; dates without archived observations show an unavailable message. The tab shows historical PM YES prices, the monotone smoothed curve, a one-lognormal fit, candidate strike IV diagnostics, per-session quality measures, and the full-sample sensitivity summary.

The results are exploratory model diagnostics. Raw curves are non-monotone in 82 of 83 sessions; inferred volatility changes substantially across smoothing choices. The curves do not use historical bid/ask or depth, and the fitted forward comes from the same PM prices. The tab does not show a PM-versus-listed IV gap, claim executable prices, or recommend a trade. A separate text card describes the limitations of post-close listed-IV context; it is not a matched benchmark.

Weather remains a placeholder until its reviewed data and findings are integrated. The app never makes market-data requests. Missing data is shown as unavailable, not zero.

## Polymarket vs Kalshi view

The tab demonstrates the December 2026 US Core CPI YoY conditional pair: Kalshi “Above 2.8%” is mapped to the union of Polymarket YES outcomes 2.9%, 3.0%, 3.1%, 3.2%, and ≥3.3%. It displays the five component quotes, their synthetic bid/ask sums, midpoint comparison, signed and absolute gap, spread, illustrative timestamp skew, and separate pre-fee quote-side arithmetic. A visible conditional-equivalence note describes the release-time and exceptional-fallback differences.

All quote values and timestamps in `cross-venue-data.js` are invented fixtures for demonstrating the interface. The tab explicitly shows zero observed pairs, no outcome evaluation, and no execution assessment. Component bid/ask sums are illustrative arithmetic, not an executable portfolio quote. Do not treat the displayed gap as a real discrepancy or trading signal. The tab makes no API requests.
