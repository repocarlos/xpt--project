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

The listed study tabs are placeholders until their reviewed data and findings are integrated. The app never makes market-data requests. Missing data is shown as unavailable, not zero.

## Options terminology help

Small “i” buttons define technical terms in the Options controls, diagnostics, charts, tables, contract description, listed-options context, and methods. Hover a button or focus it with the keyboard; on touch devices, tap to focus. Press Escape to dismiss a focused definition. Definitions explain the displayed metric or assumption and do not change the underlying calculations or make the exploratory outputs validated forecasts or trade signals.
