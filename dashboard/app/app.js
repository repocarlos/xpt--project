const studies = {
  weather: {
    label: "Weather",
    title: "Weather markets",
    status: "Research tab · data not connected",
    summary: "Explore how selected weather-market prices compare with forecast probabilities, with station and settlement rules made clear.",
    detail: "The weather pilot focuses on selected daily temperature buckets. It will show forecast and market observations separately, with their source, time, and calibration limitations.",
  },
  "cross-venue": {
    label: "Polymarket vs Kalshi",
    title: "Cross-venue comparison",
    status: "Research tab · matched set in progress",
    summary: "Compare prices only for contracts with aligned outcomes, settlement rules, and observation times.",
    detail: "The cross-venue study will distinguish descriptive midpoint gaps from executable prices and validated findings. No matched quote series is connected to this prototype.",
  },
  options: {
    label: "Options",
    title: "SPY daily threshold study",
    status: "Exploratory historical analysis",
    summary: "See how daily SPY close-above prediction-market prices change across strikes, and how smoothing choices affect model-derived volatility diagnostics.",
    detail: "Each view is one date and one near-expiry slice. These curves are exploratory transformations of historical prediction-market prices, not listed-option quotes or a validated volatility surface.",
  },
};

const app = document.querySelector("#main");
const optionData = window.OptionsStudyData || null;
const optionTermDefinitions = {
  "raw-upward-steps": { label: "Raw upward steps", definition: "The count of adjacent strike pairs where the unadjusted PM price rises as the strike rises. A close-above curve is expected to stay flat or fall." },
  "median-point-age": { label: "Median point age", definition: "The middle time gap between the requested snapshot target and each archived price point in this session. It describes archive timing, not current quote freshness." },
  "largest-smoothing-move": { label: "Largest smoothing move", definition: "The largest absolute difference between a smoothed price and its raw price across strikes, expressed in percentage points." },
  "saturated-prices": { label: "Saturated prices", definition: "Raw prices at or near 0% or 100%. Values at these probability boundaries can make volatility calculations unstable or unavailable." },
  "smoothing-lambda": { label: "Smoothing strength (λ)", definition: "A setting that controls how strongly the fit is penalized for bending. Higher values generally make a smoother curve; the values here are sensitivity cases, not a chosen optimum." },
  "tail-assumption": { label: "Call-tail assumption", definition: "How the analysis estimates the call value beyond the highest observed strike. Different assumptions can change derived IV values." },
  "session-date": { label: "Session date", definition: "The trading session and expiry date for this one-day threshold-contract slice. Different dates are separate expiries." },
  "yes-price": { label: "YES price", definition: "The observed price of a contract that pays $1 if YES resolves and $0 if NO. It is shown as a percentage of payout, and is not automatically an unbiased event probability." },
  "strike": { label: "Strike", definition: "The SPY price threshold in the contract. This study's contract resolves YES only if the referenced close is strictly above the strike; equality resolves NO." },
  "historical-pm-price": { label: "Historical PM price", definition: "An archived Polymarket point price. The sample has no historical bid, ask, or order-book depth, so this is not an executable midpoint." },
  "monotone-smoothed-curve": { label: "Monotone smoothed curve", definition: "A fitted price curve constrained not to rise as strike increases, with a penalty on sharp bends. It is a model estimate based on historical PM prices." },
  "one-lognormal-fit": { label: "One-lognormal fit", definition: "A single lognormal price-distribution model fitted to the daily strike curve to estimate one volatility. It is not a separate volatility for each strike or a volatility smile." },
  "candidate-iv": { label: "Candidate IV", definition: "A Black–Scholes-equivalent volatility derived from the smoothed PM curve under stated assumptions. It is exploratory, not a listed-options quote or validated forecast." },
  "iv": { label: "Implied volatility (IV)", definition: "The volatility input that makes an option-pricing model reproduce an option price. Here, candidate values are derived from prediction-market prices and model assumptions, not traded option quotes." },
  "black-scholes-equivalent": { label: "Black–Scholes-equivalent", definition: "A value produced by using the Black–Scholes model to invert a derived synthetic call price. The result depends on the model and its inputs." },
  "rmse": { label: "Root mean squared error (RMSE)", definition: "A summary of price-fit error: differences between fitted and raw prices are squared, averaged, and square-rooted. Larger errors count more heavily; this is not a forecast score." },
  "successful-strike-cells": { label: "Successful strike cells", definition: "The count of strike-level volatility inversions that returned a numeric result. It counts model outputs, not correct predictions or validated results." },
  "expiry": { label: "Expiry", definition: "The contract's final date or time. Each plotted daily slice uses one expiry; unlike expiry dates are not combined into a multi-maturity surface." },
  "daily-slice": { label: "Daily slice", definition: "One session's set of threshold prices across strikes for a single expiry." },
  "snapshot-age": { label: "Snapshot age", definition: "The elapsed time from the requested archive time to the selected historical price point. It is not a live quote-age or staleness measure." },
  "call-tail": { label: "Upper-tail assumption", definition: "The rule used for strikes above the observed range when integrating threshold prices into synthetic call values." },
  "synthetic-call": { label: "Synthetic call", definition: "A calculated call value assembled from threshold-price estimates. It is not a listed option quote or a tradeable instrument." },
  "forward": { label: "Forward price", definition: "A model-implied underlying price for the expiry date, accounting for financing and distributions. In this sample it is inferred from the PM curve, not independently observed." },
  "spot": { label: "Spot price", definition: "The underlying's current market price. An independent spot input is not available in this sample." },
  "carry": { label: "Carry", definition: "Financing, dividends, and related costs that affect the relationship between today's spot price and a forward price." },
  "intrinsic-value": { label: "Intrinsic value", definition: "The value a call option would have if it expired immediately: the greater of spot price minus strike and zero. A price below this floor cannot be inverted to a valid call volatility." },
  "inversion-status": { label: "Inversion status", definition: "Whether the numerical step that solves for a model volatility succeeded or why it returned unavailable. A successful inversion is not evidence that the estimate is accurate." },
  "full-sample-sensitivity": { label: "Full-sample sensitivity", definition: "A comparison of results across all sessions and several smoothing settings. It shows how assumptions affect outputs; it does not select a validated setting." },
  "median": { label: "Median", definition: "The middle value after observations are sorted from smallest to largest." },
  "atm-iv": { label: "At-the-money IV (ATM IV)", definition: "Implied volatility for an option whose strike is near the underlying price, as defined by the source dataset. It is a summary and not a full strike-by-expiry quote surface." },
  "front-expiry": { label: "Front-expiry", definition: "The nearest listed option expiration included by the source dataset. This sample excludes same-day expiry for that measure." },
  "maturity": { label: "Maturity", definition: "The time remaining until an option expires. Different maturities represent different horizons and should not be treated as one slice." },
  "delta-iv": { label: "ΔIV", definition: "A difference in implied volatility between two matched sources. This page does not calculate one because the displayed listed-options summaries are not matched to the PM snapshot and expiry." },
  "pyth-reference": { label: "Pyth reference", definition: "The Pyth SPY/USD close is the price source named by the contract for resolution; the archived market price is a separate observation." },
  "lognormal": { label: "Lognormal model", definition: "A model that assumes the underlying price has a lognormal distribution at expiry. This is a modeling assumption, not a claim about observed future outcomes." },
  "exploratory-diagnostic": { label: "Exploratory diagnostic", definition: "An early-stage calculation used to inspect patterns and assumptions. It has not been established as a calibrated forecast or tradeable signal." },
  "polymarket": { label: "Polymarket (PM)", definition: "The prediction-market venue that supplies the historical point prices used in this study." },
  "strictly-above": { label: "Strictly above", definition: "The referenced close must be greater than the strike. If it equals the strike, the contract resolves NO." },
  "bid-ask": { label: "Bid and ask", definition: "The best displayed buy and sell prices at a particular time. This historical dataset contains point prices, not archived bid/ask quotes." },
  "depth": { label: "Order-book depth", definition: "The quantity available at different bid and ask prices. This dataset does not include historical depth." },
  "midpoint": { label: "Midpoint", definition: "The average of a bid and ask. The historical point prices shown here are not bid/ask midpoints." },
  "second-differences": { label: "Second differences", definition: "A measure of how quickly a curve's slope changes between neighboring strikes; penalizing it discourages sharp bends." },
  "probability-price-error": { label: "Probability-price error", definition: "The difference between a model's price and the observed PM point price. These fit errors do not measure forecast accuracy." },
  "strike-smile": { label: "Volatility smile", definition: "A curve of implied volatility across strikes for the same expiry. The one-volatility fit is not a strike-by-strike smile." },
  "one-vol-fit": { label: "One-vol fit", definition: "One fitted volatility for a daily expiry slice, rather than a separate volatility estimate for each strike." },
  "boundary-case": { label: "Boundary case", definition: "An input at a mathematical limit, such as a price near 0 or 100%, where an implied-volatility solution may fail or become unstable." },
  "log-moneyness": { label: "Log-moneyness", definition: "A log-scale comparison between strike and underlying or forward price. This page labels the horizontal axis in strike dollars instead." },
  "iv-surface": { label: "IV surface", definition: "A grid of implied-volatility estimates across multiple strikes and expiry dates. This page shows one daily expiry slice and exploratory candidate values, not a validated surface." },
  "model-estimate": { label: "Model estimate", definition: "A value calculated from data using a model and assumptions. It is distinct from a directly observed market price." },
  "probability-forecast": { label: "Probability forecast", definition: "An estimate of how likely an event is, evaluated against resolved outcomes. The price fits on this page have not been calibrated as forecasts." },
  "close-above": { label: "Close-above contract", definition: "A binary contract that resolves YES when the named underlying's closing price is greater than a chosen strike, and NO otherwise." },
  "digital-curve": { label: "Digital curve", definition: "A curve of prices for binary contracts paying on whether the underlying finishes above each strike. This study uses it as an input to derive call values." },
};
let optionTooltipSequence = 0;
const evidenceLabels = {
  descriptive: "Descriptive",
  model_estimate: "Model estimate",
  validated_forecast: "Validated forecast",
  validated_finding: "Validated finding",
  candidate_discrepancy: "Candidate discrepancy",
  executable_opportunity: "Executable opportunity",
};

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function optionInfo(key) {
  const term = optionTermDefinitions[key];
  if (!term) return "";
  const id = `options-tooltip-${++optionTooltipSequence}`;
  return `<span class="info-tip-wrap"><button class="info-tip" type="button" aria-label="Definition of ${escapeHtml(term.label)}" aria-describedby="${id}">i</button><span class="info-tooltip" role="tooltip" id="${id}">${escapeHtml(term.definition)}</span></span>`;
}

function optionTerm(label, key) {
  return `<span class="term-with-info">${escapeHtml(label)}${optionInfo(key)}</span>`;
}

function fmtPercent(value, digits = 1) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "Unavailable";
  return `${(Number(value) * 100).toFixed(digits)}%`;
}

function fmtPrice(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
  return `${(Number(value) * 100).toFixed(1)}¢`;
}

function fmtNumber(value, digits = 2) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
  return Number(value).toFixed(digits);
}

function homePage() {
  const cards = Object.entries(studies).map(([id, study]) => `
    <article class="study-card ${id === "options" ? "study-card-featured" : ""}">
      <span class="scope-tag">${escapeHtml(id === "options" && !optionData ? "Research view · local bundle not included" : study.status)}</span>
      <h2>${escapeHtml(study.label)}</h2>
      <p>${escapeHtml(study.summary)}</p>
      <a class="button-link" href="#/studies/${id}">Open ${escapeHtml(study.label)}</a>
    </article>`).join("");

  return `
    <section class="hero home-hero" aria-labelledby="page-title">
      <p class="eyebrow">Research dashboard · educational prototype</p>
      <h1 id="page-title">Make prediction markets easier to interpret</h1>
      <p class="lede">Choose a study to see what its markets price, what the analysis suggests, and where the evidence stops.</p>
      <p class="status-line"><strong>Evidence is study-specific.</strong> Observed prices, model estimates, and validated findings are labeled separately.</p>
    </section>
    <section class="catalog-section" aria-labelledby="studies-title">
      <div class="section-heading">
        <div><p class="eyebrow">Three research tabs</p><h2 id="studies-title">Explore a study</h2></div>
        <p>Each tab covers a defined pilot, not every market in its sector.</p>
      </div>
      <div class="card-grid study-grid">${cards}</div>
    </section>
    <section class="panel interpretation-panel" aria-labelledby="reading-title">
      <h2 id="reading-title">How to read this dashboard</h2>
      <p>Prediction-market prices are observations about what a contract trades for. They are not automatically unbiased event probabilities. Model outputs depend on assumptions, and a difference from another market is not by itself a trading edge.</p>
    </section>`;
}

function placeholderPage(id) {
  const study = studies[id];
  return `
    <p class="eyebrow"><a href="#/">Dashboard</a> / ${escapeHtml(study.label)}</p>
    <section class="hero study-hero" aria-labelledby="page-title">
      <span class="scope-tag">${escapeHtml(study.status)}</span>
      <h1 id="page-title">${escapeHtml(study.title)}</h1>
      <p class="lede">${escapeHtml(study.summary)}</p>
    </section>
    <section class="state-panel" role="status">
      <h2>Study view is not connected yet</h2>
      <p>${escapeHtml(study.detail)}</p>
      <p>There are no market observations on this tab. Missing data is unavailable, not zero.</p>
    </section>
    <a class="text-link" href="#/">← Back to all three studies</a>`;
}

function axisLine(x1, y1, x2, y2, className = "chart-axis") {
  return `<line class="${className}" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"/>`;
}

function curveSvg(points) {
  const width = 920; const height = 370;
  const left = 76; const right = 26; const top = 25; const bottom = 62;
  const plotW = width - left - right; const plotH = height - top - bottom;
  const strikes = points.map((point) => Number(point.strike));
  const minStrike = Math.min(...strikes); const maxStrike = Math.max(...strikes);
  const x = (strike) => left + ((Number(strike) - minStrike) / (maxStrike - minStrike || 1)) * plotW;
  const y = (price) => top + (1 - Math.max(0, Math.min(1, Number(price)))) * plotH;
  const yTicks = [0, .2, .4, .6, .8, 1];
  const xIndices = [...new Set([0, Math.floor((points.length - 1) / 4), Math.floor((points.length - 1) / 2), Math.floor((3 * (points.length - 1)) / 4), points.length - 1])];
  const grid = yTicks.map((tick) => `
    ${axisLine(left, y(tick), width - right, y(tick), "chart-grid")}
    <text class="chart-tick" x="${left - 12}" y="${y(tick) + 4}" text-anchor="end">${Math.round(tick * 100)}%</text>`).join("");
  const xLabels = xIndices.map((index) => `<text class="chart-tick" x="${x(points[index].strike)}" y="${height - 30}" text-anchor="middle">$${Number(points[index].strike).toFixed(0)}</text>`).join("");
  const path = (key) => points.map((point, index) => `${index ? "L" : "M"}${x(point.strike).toFixed(1)},${y(point[key]).toFixed(1)}`).join(" ");
  const dots = points.map((point) => `<circle class="raw-dot" cx="${x(point.strike).toFixed(1)}" cy="${y(point.raw).toFixed(1)}" r="4"><title>Strike $${Number(point.strike).toFixed(0)}: raw historical price ${fmtPrice(point.raw)}</title></circle>`).join("");
  const lognormal = points.every((point) => Number.isFinite(Number(point.lognormal)))
    ? `<path class="curve-lognormal" d="${path("lognormal")}"/>` : "";

  return `<svg class="data-chart" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="curve-title curve-desc">
    <title id="curve-title">SPY daily close-above prices by strike</title>
    <desc id="curve-desc">Raw historical prediction-market prices, a monotone smoothed curve, and a fitted one-lognormal curve. The vertical axis is YES price in percent and the horizontal axis is strike dollars.</desc>
    ${grid}${axisLine(left, top, left, top + plotH)}${axisLine(left, top + plotH, width - right, top + plotH)}
    <path class="curve-smooth" d="${path("smoothed")}"/>${lognormal}${dots}${xLabels}
    <text class="chart-axis-label" x="${left + plotW / 2}" y="${height - 5}" text-anchor="middle">SPY strike ($)</text>
    <text class="chart-axis-label" transform="translate(18 ${top + plotH / 2}) rotate(-90)" text-anchor="middle">YES price</text>
  </svg>`;
}

function ivSvg(rows) {
  const width = 920; const height = 330;
  const left = 76; const right = 26; const top = 24; const bottom = 60;
  const plotW = width - left - right; const plotH = height - top - bottom;
  const strikes = rows.map((row) => Number(row.strike));
  const minStrike = Math.min(...strikes); const maxStrike = Math.max(...strikes);
  const maxIV = 5;
  const x = (strike) => left + ((Number(strike) - minStrike) / (maxStrike - minStrike || 1)) * plotW;
  const y = (iv) => top + (1 - Math.max(0, Math.min(maxIV, Number(iv))) / maxIV) * plotH;
  const ticks = [0, 1, 2, 3, 4, 5];
  const grid = ticks.map((tick) => `
    ${axisLine(left, y(tick), width - right, y(tick), "chart-grid")}
    <text class="chart-tick" x="${left - 12}" y="${y(tick) + 4}" text-anchor="end">${tick === 5 ? "500%+" : `${tick * 100}%`}</text>`).join("");
  const xIndices = [...new Set([0, Math.floor((rows.length - 1) / 2), rows.length - 1])];
  const xLabels = xIndices.map((index) => `<text class="chart-tick" x="${x(rows[index].strike)}" y="${height - 28}" text-anchor="middle">$${Number(rows[index].strike).toFixed(0)}</text>`).join("");
  const marks = rows.map((row) => {
    const iv = row.iv;
    if (iv === null || iv === undefined || iv === "" || !Number.isFinite(Number(iv))) return "";
    const clipped = Number(iv) > maxIV;
    const cx = x(row.strike); const cy = y(iv);
    const shape = clipped
      ? `<path class="iv-point iv-clipped" d="M ${cx} ${cy - 7} l 7 12 h -14 z"><title>Strike $${Number(row.strike).toFixed(0)}: above 500%, clipped for display</title></path>`
      : `<circle class="iv-point" cx="${cx}" cy="${cy}" r="5"><title>Strike $${Number(row.strike).toFixed(0)}: exploratory candidate IV ${fmtPercent(iv)}</title></circle>`;
    return shape;
  }).join("");
  const unavailable = rows.filter((row) => row.iv === null || row.iv === undefined || row.iv === "" || !Number.isFinite(Number(row.iv))).length;
  return `<svg class="data-chart iv-chart" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="iv-title iv-desc">
    <title id="iv-title">Exploratory candidate strike volatility</title>
    <desc id="iv-desc">Black–Scholes-equivalent candidate volatility from integrated smoothed prediction-market prices. ${unavailable} strike values are unavailable for the selected settings. The vertical axis is clipped at 500 percent.</desc>
    ${grid}${axisLine(left, top, left, top + plotH)}${axisLine(left, top + plotH, width - right, top + plotH)}${marks}${xLabels}
    <text class="chart-axis-label" x="${left + plotW / 2}" y="${height - 5}" text-anchor="middle">SPY strike ($)</text>
    <text class="chart-axis-label" transform="translate(18 ${top + plotH / 2}) rotate(-90)" text-anchor="middle">Candidate IV · clipped at 500%</text>
  </svg>`;
}

function selectedSession(date) {
  return optionData && optionData.sessions.find((session) => session.date === date);
}

function metricCard(label, value, caption, className = "", termKey = "") {
  return `<article class="metric-card ${className}"><p class="metric-label">${escapeHtml(label)}${termKey ? optionInfo(termKey) : ""}</p><strong>${escapeHtml(value)}</strong><span>${escapeHtml(caption)}</span></article>`;
}

function sensitivityTable() {
  const rows = optionData.lambdaSummary.map((item) => `
    <tr>
      <th scope="row">${escapeHtml(item.lambda)}</th>
      <td>${fmtPercent(item.singleVolMedian)}</td>
      <td>${fmtPercent(item.candidateIvMedian)}</td>
      <td>${(Number(item.rmseMedian) * 100).toFixed(1)} pp</td>
      <td>${Number(item.successCells).toLocaleString()}</td>
    </tr>`).join("");
  return `<div class="table-scroll"><table class="sensitivity-table">
    <caption>Full-sample sensitivity by smoothing strength · medians across dates</caption>
    <thead><tr><th scope="col">λ</th><th scope="col">One-vol fit</th><th scope="col">Candidate strike IV*</th><th scope="col">Price RMSE</th><th scope="col">Successful strike cells</th></tr></thead>
    <tbody>${rows}</tbody>
  </table></div><p class="table-note">*Candidate strike-IV medians use the fitted-lognormal upper-tail assumption. They are not listed IVs. “Successful” counts are inversion outputs, not validation. Definitions: ${optionTerm("λ", "smoothing-lambda")}, ${optionTerm("One-vol fit", "one-vol-fit")}, ${optionTerm("Candidate strike IV", "candidate-iv")}, ${optionTerm("RMSE", "rmse")}, ${optionTerm("Successful strike cells", "successful-strike-cells")}, and ${optionTerm("median", "median")}.</p>`;
}

function optionsPage() {
  if (!optionData || !Array.isArray(optionData.sessions) || optionData.sessions.length === 0) {
    return `
      <p class="eyebrow"><a href="#/">Dashboard</a> / Options</p>
      <section class="hero study-hero" aria-labelledby="page-title"><span class="scope-tag">Options research</span><h1 id="page-title">SPY daily threshold study</h1><p class="lede">The repository-only app contains no source dataset. Open the separate local educational bundle to view the approved historical sample.</p></section>
      <section class="state-panel" role="status"><h2>Local study data unavailable</h2><p>No market observations or model estimates are loaded in this build. The tab will not substitute zeros or make a live API request.</p></section>
      <a class="text-link" href="#/">← Back to all three studies</a>`;
  }
  const dates = optionData.sessions.map((session) => session.date);
  const firstDate = dates[0];
  const latest = dates[dates.length - 1];
  return `
    <p class="eyebrow"><a href="#/">Dashboard</a> / Options</p>
    <section class="hero options-hero" aria-labelledby="page-title">
      <span class="scope-tag">${optionTerm("Exploratory diagnostic", "exploratory-diagnostic")} · historical price-only inputs</span>
      <h1 id="page-title">SPY daily threshold study</h1>
      <p class="lede">A ${optionTerm("close-above prediction-market price curve", "close-above")}, its smoothing sensitivity, and the candidate volatility outputs produced from that curve.</p>
      <div class="hero-facts"><span>83 sessions</span><span>11 ${optionTerm("strikes", "strike")} per session</span><span>One ${optionTerm("expiry", "expiry")} at a time</span></div>
    </section>
    <section class="state-panel exploratory-notice" role="note">
      <strong>Exploratory, not a validated ${optionTerm("IV surface", "iv-surface")}.</strong>
      Smoothing strength materially changes candidate volatility. ${optionTerm("PM", "polymarket")} history contains point prices, not archived ${optionTerm("bid/ask", "bid-ask")} quotes or ${optionTerm("depth", "depth")}. No PM-versus-${optionTerm("listed IV", "iv")} gap or trade signal is shown.
    </section>
    <section class="panel options-controls" aria-labelledby="controls-title">
      <div><p class="eyebrow">Choose a slice</p><h2 id="controls-title">Daily view</h2></div>
      <div class="options-control">
        <div class="control-label-row"><label for="session-select">Session date</label>${optionInfo("session-date")}</div>
        <input id="session-select" type="date" min="${escapeHtml(firstDate)}" max="${escapeHtml(latest)}" value="${escapeHtml(latest)}" aria-label="Choose SPY session date" aria-describedby="session-date-help">
        <small class="control-help" id="session-date-help">Saved sessions: ${escapeHtml(firstDate)} to ${escapeHtml(latest)}. Dates without an archived session will be marked unavailable.</small>
      </div>
      <div class="options-control">
        <div class="control-label-row"><label for="lambda-select">Smoothing λ</label>${optionInfo("smoothing-lambda")}</div>
        <select id="lambda-select" aria-label="Choose smoothing strength">
          ${optionData.lambdas.map((value) => `<option value="${escapeHtml(value)}" ${String(value) === "1.0" ? "selected" : ""}>${escapeHtml(value)}</option>`).join("")}
        </select>
      </div>
      <div class="options-control">
        <div class="control-label-row"><label for="tail-select">Call-tail assumption</label>${optionInfo("tail-assumption")}</div>
        <select id="tail-select" aria-label="Choose upper-tail assumption">
          <option value="fitted_lognormal" selected>Fitted lognormal</option>
          <option value="zero">Zero beyond observed strikes</option>
        </select>
        <small class="control-help">Fitted ${optionTerm("lognormal", "lognormal")} or zero beyond the observed strike range.</small>
      </div>
    </section>
    <div id="options-dashboard" aria-live="polite"></div>
    <section class="panel rules-panel" aria-labelledby="contract-title">
      <h2 id="contract-title">What these contracts resolve on</h2>
      <p>Each selected ${optionTerm("Polymarket", "polymarket")} contract pays ${optionTerm("YES", "yes-price")} if the ${optionTerm("Pyth", "pyth-reference")} SPY close for that session is ${optionTerm("strictly above", "strictly-above")} its ${optionTerm("strike", "strike")}; exact equality resolves NO. The archived points target approximately 15:45 ET. November 27, 2026 is excluded because the exchange closed early, before that target.</p>
      <p class="status-line">The plotted values are ${optionTerm("historical PM prices", "historical-pm-price")}, not bid/ask ${optionTerm("midpoints", "midpoint")}. ${optionTerm("Point age", "snapshot-age")} is the distance from the requested snapshot time to the selected archived point.</p>
    </section>
    <section class="panel listed-context" aria-labelledby="listed-title">
      <p class="eyebrow">Separate reference · not a matched benchmark</p>
      <h2 id="listed-title">Listed-options context</h2>
      <p>A free SPY dataset provides post-close 30-day ${optionTerm("ATM IV", "atm-iv")} for 73 of 74 overlapping sessions and ${optionTerm("front-expiry ATM IV", "front-expiry")} for 72. Those summaries are not strike-by-expiry quotes, do not align to the PM snapshot, and the front-expiry measure excludes ${optionTerm("same-day expiry", "expiry")}. They are context only; no ${optionTerm("ΔIV", "delta-iv")} is calculated.</p>
      <p class="source-credit">SpyForecast sample: <a href="https://github.com/spyforecast/History-of-options-positioning" rel="noreferrer">dataset</a> · <a href="https://creativecommons.org/licenses/by-nc-sa/4.0/" rel="noreferrer">CC BY-NC-SA 4.0</a> · <a href="https://spyforecast.com/terms.html" rel="noreferrer">terms</a>. This local prototype is temporary and non-public.</p>
    </section>
    <details class="panel methods-panel"><summary>Method, source, and limits</summary>
      <p>The ${optionTerm("monotone", "monotone-smoothed-curve")} curve minimizes equal-weight ${optionTerm("probability-price error", "probability-price-error")} plus ${optionTerm("λ", "smoothing-lambda")} times squared ${optionTerm("second differences", "second-differences")}, constrained to be non-increasing in ${optionTerm("strike", "strike")} and between zero and one. λ values are sensitivity cases, not a selected optimum. The ${optionTerm("one-lognormal fit", "one-lognormal-fit")} estimates one volatility per daily ${optionTerm("expiry", "expiry")}; it is not a ${optionTerm("volatility smile", "strike-smile")}.</p>
      <p>${optionTerm("Candidate strike IVs", "candidate-iv")} are produced by integrating the smoothed digital curve into ${optionTerm("synthetic calls", "synthetic-call")} and inverting ${optionTerm("Black–Scholes", "black-scholes-equivalent")}. The ${optionTerm("upper-tail assumption", "call-tail")} affects results. The PM price curve itself estimates the ${optionTerm("forward", "forward")}; independent ${optionTerm("spot", "spot")} and ${optionTerm("carry", "carry")} inputs are unavailable in this sample. Failed, ${optionTerm("boundary", "boundary-case")}, and below-${optionTerm("intrinsic value", "intrinsic-value")} cases remain unavailable.</p>
      <p>Sources: <a href="https://docs.polymarket.com/market-data/prices-order-books" rel="noreferrer">Polymarket historical price points</a>; <a href="https://pythdata.app/explore/Equity.US.SPY%2FUSD" rel="noreferrer">Pyth SPY close</a> for the contract resolution reference. This local educational sample is for temporary, non-public use only. Do not republish or use the figures as executable quotes, validated volatility, or evidence of mispricing.</p>
    </details>`;
}

function sessionResultsHtml(session, lambda) {
  const points = session.pointsByLambda[lambda] || [];
  const callRows = (session.callsByLambda[lambda] || {})[session.selectedTail] || [];
  const daily = session.metricsByLambda[lambda] || {};
  const statuses = callRows.reduce((counts, row) => {
    const status = row.status || "unknown";
    counts[status] = (counts[status] || 0) + 1;
    return counts;
  }, {});
  const statusLabels = Object.entries(statuses).map(([status, count]) => `${status.replaceAll("_", " ")}: ${count}`).join(" · ") || "No inversion statuses supplied";
  const ageValues = session.pointDetails.map((point) => Number(point.ageSeconds)).filter(Number.isFinite);
  const ageMedian = ageValues.length ? [...ageValues].sort((a, b) => a - b)[Math.floor(ageValues.length / 2)] : null;
  const saturated = session.pointDetails.filter((point) => point.saturated).length;
  const upward = points.slice(1).reduce((count, point, index) => count + (Number(point.raw) > Number(points[index].raw) ? 1 : 0), 0);
  const maxAdjustment = points.reduce((max, point) => Math.max(max, Math.abs(Number(point.smoothed) - Number(point.raw))), 0);
  const ivRows = callRows.map((row) => ({...row, iv: row.candidateIv}));
  const ivTable = callRows.map((row) => `
    <tr><th scope="row">$${Number(row.strike).toFixed(0)}</th><td>${fmtPrice(row.raw)}</td><td>${fmtPercent(row.candidateIv)}</td><td><span class="result-status ${row.status === "ok" ? "status-ok" : "status-unavailable"}">${escapeHtml((row.status || "unknown").replaceAll("_", " "))}</span></td></tr>`).join("");
  return `
    <section class="metric-grid" aria-label="Selected session diagnostics">
      ${metricCard("Raw upward steps", String(upward), "A close-above curve should not rise with strike.", upward ? "metric-warning" : "", "raw-upward-steps")}
      ${metricCard("Median point age", ageMedian === null ? "Unavailable" : `${Math.round(ageMedian)} sec`, "Price point age from the snapshot target.", "", "median-point-age")}
      ${metricCard("Largest smoothing move", `${(maxAdjustment * 100).toFixed(1)} pp`, `λ = ${lambda}; no optimum is selected.`, "", "largest-smoothing-move")}
      ${metricCard("Saturated prices", `${saturated} / ${session.pointDetails.length}`, "Raw values at or near a probability boundary.", "", "saturated-prices")}
    </section>
    <section class="panel chart-panel" aria-labelledby="price-curve-title">
      <div class="section-heading"><div><p class="eyebrow">Observed price + fitted curves</p><h2 id="price-curve-title">${optionTerm("YES price", "yes-price")} by SPY ${optionTerm("strike", "strike")}</h2></div><span class="evidence-tag">${optionTerm("Model estimate", "model-estimate")}</span></div>
      <div class="chart-legend"><span><i class="legend-dot"></i>${optionTerm("Historical PM price", "historical-pm-price")}</span><span><i class="legend-line legend-smooth"></i>${optionTerm("Monotone smoothed", "monotone-smoothed-curve")}</span><span><i class="legend-line legend-fit"></i>${optionTerm("One-lognormal fit", "one-lognormal-fit")}</span></div>
      ${curveSvg(points)}
      <p class="chart-caption">Observed historical price points and two fits for ${escapeHtml(session.date)}. One-lognormal fit: ${fmtPercent(daily.singleVol)}; ${optionTerm("median", "median")} curve ${optionTerm("RMSE", "rmse")}: ${((Number(daily.rmse) || 0) * 100).toFixed(1)} pp. Neither curve is a calibrated ${optionTerm("probability forecast", "probability-forecast")}.</p>
    </section>
    <section class="panel chart-panel" aria-labelledby="iv-curve-title">
      <div class="section-heading"><div><p class="eyebrow">Derived diagnostic</p><h2 id="iv-curve-title">${optionTerm("Candidate", "candidate-iv")} ${optionTerm("strike", "strike")} ${optionTerm("IV", "iv")}</h2></div><span class="evidence-tag">Exploratory</span></div>
      <p>Candidate ${optionTerm("Black–Scholes-equivalent IV", "black-scholes-equivalent")} from ${optionTerm("synthetic calls", "synthetic-call")}. Values above 500% are clipped in the chart; unavailable ${optionTerm("volatility inversions", "inversion-status")} are omitted from the plot and shown with their status in the table.</p>
      ${ivSvg(ivRows)}
      <p class="chart-caption">${optionTerm("Tail assumption", "tail-assumption")}: ${session.selectedTail === "zero" ? "zero beyond observed strikes" : "fitted lognormal"}. ${escapeHtml(statusLabels)}.</p>
      <div class="table-scroll"><table>
        <caption>Selected-date strike diagnostics</caption>
        <thead><tr><th scope="col">Strike</th><th scope="col">Raw PM YES</th><th scope="col">Candidate IV</th><th scope="col">Inversion status</th></tr></thead>
        <tbody>${ivTable}</tbody>
      </table></div>
      <p class="table-note">Definitions: ${optionTerm("strike", "strike")}, ${optionTerm("raw PM YES price", "historical-pm-price")}, ${optionTerm("candidate IV", "candidate-iv")}, and ${optionTerm("inversion status", "inversion-status")}.</p>
    </section>
    <section class="panel sensitivity-panel" aria-labelledby="sensitivity-title">
      <p class="eyebrow">Do not select a curve by appearance</p>
      <h2 id="sensitivity-title">${optionTerm("Full-sample smoothing sensitivity", "full-sample-sensitivity")}</h2>
      <p>As ${optionTerm("λ", "smoothing-lambda")} increases the curve is smoother, but fit error rises and ${optionTerm("implied volatility", "iv")} shifts substantially. The selected λ above is one scenario, not a validated setting.</p>
      ${sensitivityTable()}
    </section>
    <section class="panel session-data-panel" aria-labelledby="coverage-title">
      <h2 id="coverage-title">Selected slice coverage</h2>
      <dl class="data-list">
        <dt>Session date</dt><dd>${escapeHtml(session.date)}</dd>
        <dt>${optionTerm("Threshold count", "strike")}</dt><dd>${points.length}</dd>
        <dt>${optionTerm("Strike range", "strike")}</dt><dd>$${Number(points[0].strike).toFixed(0)}–$${Number(points[points.length - 1].strike).toFixed(0)}</dd>
        <dt>${optionTerm("Successful IV cells", "successful-strike-cells")}</dt><dd>${callRows.filter((row) => row.status === "ok").length} of ${callRows.length}</dd>
        <dt>${optionTerm("Snapshot basis", "snapshot-age")}</dt><dd>Archived historical price points; no bid, ask, or depth</dd>
        <dt>Official pipeline</dt><dd>33,264 PM-IV scenarios remain withheld</dd>
      </dl>
    </section>`;
}

function mountOptionsControls() {
  if (!optionData) return;
  const dateControl = document.querySelector("#session-select");
  const lambdaControl = document.querySelector("#lambda-select");
  const tailControl = document.querySelector("#tail-select");
  const output = document.querySelector("#options-dashboard");
  if (!dateControl || !lambdaControl || !tailControl || !output) return;
  const firstDate = optionData.sessions[0].date;
  const lastDate = optionData.sessions[optionData.sessions.length - 1].date;
  const update = () => {
    const session = selectedSession(dateControl.value);
    if (!session) {
      output.innerHTML = `<section class="state-panel"><h2>No data for that date</h2><p>This sample contains saved sessions from ${escapeHtml(firstDate)} through ${escapeHtml(lastDate)}. It only includes dates with archived market observations; choose another date in the calendar.</p></section>`;
      return;
    }
    session.selectedTail = tailControl.value;
    output.innerHTML = sessionResultsHtml(session, lambdaControl.value);
  };
  [dateControl, lambdaControl, tailControl].forEach((control) => control.addEventListener("change", update));
  update();
}

function render() {
  const route = window.location.hash || "#/";
  if (route === "#/") app.innerHTML = homePage();
  else if (route === "#/studies/options") app.innerHTML = optionsPage();
  else if (route === "#/studies/weather") app.innerHTML = placeholderPage("weather");
  else if (route === "#/studies/cross-venue") app.innerHTML = placeholderPage("cross-venue");
  else app.innerHTML = `<section class="state-panel"><h1>Page not found</h1><p>That page is not part of this prototype.</p><a href="#/">Return to the dashboard</a></section>`;

  for (const link of document.querySelectorAll(".study-tabs a")) {
    if (link.getAttribute("href") === route) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (route === "#/studies/options") mountOptionsControls();
}

function positionInfoTooltip(button) {
  const tooltip = document.getElementById(button.getAttribute("aria-describedby"));
  if (!tooltip) return;
  const bounds = button.getBoundingClientRect();
  const margin = 12;
  const width = Math.min(288, window.innerWidth - margin * 2);
  tooltip.style.width = `${width}px`;
  const left = Math.min(window.innerWidth - width - margin, Math.max(margin, bounds.left + (bounds.width - width) / 2));
  const tipHeight = tooltip.getBoundingClientRect().height || 88;
  const below = bounds.bottom + 8;
  const top = below + tipHeight <= window.innerHeight - margin
    ? below
    : Math.max(margin, bounds.top - tipHeight - 8);
  tooltip.style.left = `${left}px`;
  tooltip.style.top = `${top}px`;
}

document.addEventListener("focusin", (event) => {
  const button = event.target.closest?.(".info-tip");
  if (button) requestAnimationFrame(() => positionInfoTooltip(button));
});
document.addEventListener("mouseover", (event) => {
  const button = event.target.closest?.(".info-tip");
  if (button) requestAnimationFrame(() => positionInfoTooltip(button));
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && document.activeElement.matches(".info-tip")) {
    document.activeElement.blur();
  }
});
window.addEventListener("resize", () => {
  if (document.activeElement.matches(".info-tip")) positionInfoTooltip(document.activeElement);
});
window.addEventListener("scroll", () => {
  if (document.activeElement.matches(".info-tip")) positionInfoTooltip(document.activeElement);
}, true);

window.addEventListener("hashchange", render);
render();
