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
const optionHelpSections = {
  controls: { title: "Control terms", items: [
    "Smoothing strength (λ) controls how much the fitted curve is penalized for bending; the settings are sensitivity cases, not an optimized choice.",
    "The call-tail assumption describes how prices beyond the highest observed strike are estimated before deriving call values.",
    "A lognormal fit assumes the underlying's expiry price follows a lognormal distribution; it is a model assumption.",
  ] },
  diagnostics: { title: "Diagnostic terms", items: [
    "Raw upward steps count adjacent strike pairs where the unadjusted YES price rises as strike rises. A close-above curve should stay flat or decline.",
    "Median point age is the middle gap between the requested snapshot time and archived point times. It is not live quote freshness.",
    "Largest smoothing move is the greatest absolute difference between a raw price and its smoothed value, in percentage points.",
    "Saturated prices are near 0% or 100%, where volatility calculations can become unstable or unavailable.",
  ] },
  priceCurve: { title: "Price-curve terms", items: [
    "A monotone-smoothed curve is fitted to historical prices and constrained not to rise as strike increases.",
    "A one-lognormal fit estimates one volatility for the expiry slice under a lognormal price-distribution model.",
    "RMSE (root mean squared error) summarizes differences between fitted and observed point prices; it is not forecast accuracy.",
  ] },
  candidateIv: { title: "Candidate IV terms", items: [
    "Candidate IV is a model-equivalent volatility derived from prediction-market prices and assumptions, not a listed-options quote.",
    "A synthetic call is a calculated call value built from binary threshold prices; it is not a traded option.",
    "Inversion status says whether the pricing equation returned a numeric volatility. Success alone does not establish accuracy.",
    "The upper-tail assumption estimates prices beyond the observed strike range when calculating call values.",
  ] },
  sensitivity: { title: "Sensitivity-table terms", items: [
    "λ is the smoothing-strength setting varied in this sensitivity table.",
    "A one-vol fit uses one volatility for the expiry slice rather than a separate estimate at every strike.",
    "Candidate strike IV is a model-derived volatility from prediction-market prices, not a listed-options quote.",
    "RMSE summarizes fitted-versus-observed price differences and does not measure forecast accuracy.",
    "Successful strike cells count per-strike IV calculations that returned a number, not validated results.",
  ] },
  contract: { title: "Contract and timing terms", items: [
    "Pyth is the price feed named by this contract's settlement rule for the SPY closing value.",
    "The snapshot target is the approximate archive time used to select each daily Polymarket price point; it is not a matched listed-options quote time.",
  ] },
  listedOptions: { title: "Listed-options terms", items: [
    "ATM IV is implied volatility for an option whose strike is near the underlying price.",
    "Front expiry is the nearest listed option expiration in this dataset; the reported measure excludes same-day expiry.",
    "ΔIV means the difference between two implied-volatility measures. It is not calculated here because the datasets are not time- and expiry-matched.",
  ] },
  methods: { title: "Method terms", items: [
    "Probability-price error is the difference between a fitted model price and an observed prediction-market point price.",
    "Second differences measure how quickly the curve's slope changes across neighboring strikes; penalizing them discourages sharp bends.",
    "A digital curve is made from prices of binary contracts paying according to whether the underlying finishes above each strike.",
    "A one-lognormal fit applies one lognormal distribution to the expiry's strike prices and estimates one volatility for the whole slice.",
    "A forward is a model-based underlying price for expiry; it is estimated here rather than independently observed.",
    "Carry represents financing and distribution effects between spot and forward.",
    "Intrinsic value is a call's immediate exercise value: the greater of spot minus strike and zero. A price below it has no valid call-volatility solution.",
    "A synthetic call is a calculated option value assembled from binary threshold prices, not a traded option.",
  ] },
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

function optionInfo(sectionKey) {
  const section = optionHelpSections[sectionKey];
  if (!section) return "";
  const id = `options-help-${++optionTooltipSequence}`;
  const definitions = section.items.map((item) => `<li>${escapeHtml(item)}</li>`).join("");
  return `<div class="section-help-wrap"><button class="section-help-button" type="button" aria-label="Definitions for ${escapeHtml(section.title)}" aria-describedby="${id}">i</button><div class="section-help-popover" role="tooltip" id="${id}"><strong>${escapeHtml(section.title)}</strong><ol>${definitions}</ol></div></div>`;
}

function optionTerm(label, key = "", reference = 0) {
  const marker = reference ? `<sup class="term-reference" aria-hidden="true">${reference}</sup>` : "";
  return `${escapeHtml(label)}${marker}`;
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

function metricCard(label, value, caption, className = "", reference = 0) {
  return `<article class="metric-card ${className}"><p class="metric-label">${optionTerm(label, "", reference)}</p><strong>${escapeHtml(value)}</strong><span>${escapeHtml(caption)}</span></article>`;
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
    <thead><tr><th scope="col">λ<sup class="term-reference" aria-hidden="true">1</sup></th><th scope="col">One-vol fit<sup class="term-reference" aria-hidden="true">2</sup></th><th scope="col">Candidate strike IV*<sup class="term-reference" aria-hidden="true">3</sup></th><th scope="col">Price RMSE<sup class="term-reference" aria-hidden="true">4</sup></th><th scope="col">Successful strike cells<sup class="term-reference" aria-hidden="true">5</sup></th></tr></thead>
    <tbody>${rows}</tbody>
  </table></div><p class="table-note">*Candidate strike-IV medians use the fitted-lognormal upper-tail assumption. They are not listed IVs. Successful counts are inversion outputs, not validation.</p>`;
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
      <div class="options-controls-heading"><div><p class="eyebrow">Choose a slice</p><h2 id="controls-title">Daily view</h2></div>${optionInfo("controls")}</div>
      <div class="options-control">
        <div class="control-label-row"><label for="session-select">Session date</label></div>
        <input id="session-select" type="date" min="${escapeHtml(firstDate)}" max="${escapeHtml(latest)}" value="${escapeHtml(latest)}" aria-label="Choose SPY session date" aria-describedby="session-date-help">
        <small class="control-help" id="session-date-help">Saved sessions: ${escapeHtml(firstDate)} to ${escapeHtml(latest)}. Dates without an archived session will be marked unavailable.</small>
      </div>
      <div class="options-control">
        <div class="control-label-row"><label for="lambda-select">Smoothing ${optionTerm("λ", "smoothing-lambda", 1)}</label></div>
        <select id="lambda-select" aria-label="Choose smoothing strength">
          ${optionData.lambdas.map((value) => `<option value="${escapeHtml(value)}" ${String(value) === "1.0" ? "selected" : ""}>${escapeHtml(value)}</option>`).join("")}
        </select>
      </div>
      <div class="options-control">
        <div class="control-label-row"><label for="tail-select">${optionTerm("Call-tail assumption", "tail-assumption", 2)}</label></div>
        <select id="tail-select" aria-label="Choose upper-tail assumption">
          <option value="fitted_lognormal" selected>Fitted lognormal</option>
          <option value="zero">Zero beyond observed strikes</option>
        </select>
        <small class="control-help">Fitted ${optionTerm("lognormal", "lognormal", 3)} or zero beyond the observed strike range.</small>
      </div>
    </section>
    <div id="options-dashboard" aria-live="polite"></div>
    <section class="panel rules-panel" aria-labelledby="contract-title">
      <div class="section-heading"><h2 id="contract-title">What these contracts resolve on</h2>${optionInfo("contract")}</div>
      <p>Each selected ${optionTerm("Polymarket", "polymarket")} contract pays ${optionTerm("YES", "yes-price")} if the ${optionTerm("Pyth", "pyth-reference", 1)} SPY close for that session is ${optionTerm("strictly above", "strictly-above")} its ${optionTerm("strike", "strike")}; exact equality resolves NO. The ${optionTerm("snapshot target", "snapshot-age", 2)} is approximately 15:45 ET. November 27, 2026 is excluded because the exchange closed early, before that target.</p>
      <p class="status-line">The plotted values are ${optionTerm("historical PM prices", "historical-pm-price")}, not bid/ask ${optionTerm("midpoints", "midpoint")}. ${optionTerm("Point age", "snapshot-age")} is the distance from the requested snapshot time to the selected archived point.</p>
    </section>
    <section class="panel listed-context" aria-labelledby="listed-title">
      <div class="section-heading"><div><p class="eyebrow">Separate reference · not a matched benchmark</p><h2 id="listed-title">Listed-options context</h2></div>${optionInfo("listedOptions")}</div>
      <p>A free SPY dataset provides post-close 30-day ${optionTerm("ATM IV", "atm-iv", 1)} for 73 of 74 overlapping sessions and ${optionTerm("front-expiry ATM IV", "front-expiry", 2)} for 72. Those summaries are not strike-by-expiry quotes, do not align to the PM snapshot, and the front-expiry measure excludes same-day expiry. They are context only; no ${optionTerm("ΔIV", "delta-iv", 3)} is calculated.</p>
      <p class="source-credit">SpyForecast sample: <a href="https://github.com/spyforecast/History-of-options-positioning" rel="noreferrer">dataset</a> · <a href="https://creativecommons.org/licenses/by-nc-sa/4.0/" rel="noreferrer">CC BY-NC-SA 4.0</a> · <a href="https://spyforecast.com/terms.html" rel="noreferrer">terms</a>. This local prototype is temporary and non-public.</p>
    </section>
    <details class="panel methods-panel"><summary>Method, source, and limits</summary>
      <div class="methods-help-row">${optionInfo("methods")}</div>
      <p>The ${optionTerm("monotone", "monotone-smoothed-curve")} curve minimizes equal-weight ${optionTerm("probability-price error", "probability-price-error", 1)} plus ${optionTerm("λ", "smoothing-lambda")} times squared ${optionTerm("second differences", "second-differences", 2)}, constrained to be non-increasing in ${optionTerm("strike", "strike")} and between zero and one. λ values are sensitivity cases, not a selected optimum. The ${optionTerm("one-lognormal fit", "one-lognormal-fit", 4)} estimates one volatility per daily ${optionTerm("expiry", "expiry")}; it is not a ${optionTerm("volatility smile", "strike-smile")}.</p>
      <p>${optionTerm("Candidate strike IVs", "candidate-iv")} are produced by integrating the smoothed ${optionTerm("digital curve", "digital-curve", 3)} into ${optionTerm("synthetic calls", "synthetic-call", 8)} and inverting ${optionTerm("Black–Scholes", "black-scholes-equivalent")}. The upper-tail assumption affects results. The PM price curve itself estimates the ${optionTerm("forward", "forward", 5)}; independent spot and ${optionTerm("carry", "carry", 6)} inputs are unavailable in this sample. Failed, boundary, and below-${optionTerm("intrinsic value", "intrinsic-value", 7)} cases remain unavailable.</p>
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
    <section class="panel diagnostics-panel" aria-labelledby="diagnostics-title">
      <div class="section-heading"><h2 id="diagnostics-title">Selected session diagnostics</h2>${optionInfo("diagnostics")}</div>
      <div class="metric-grid" aria-label="Selected session diagnostics">
      ${metricCard("Raw upward steps", String(upward), "A close-above curve should not rise with strike.", upward ? "metric-warning" : "", 1)}
      ${metricCard("Median point age", ageMedian === null ? "Unavailable" : `${Math.round(ageMedian)} sec`, "Price point age from the snapshot target.", "", 2)}
      ${metricCard("Largest smoothing move", `${(maxAdjustment * 100).toFixed(1)} pp`, `λ = ${lambda}; no optimum is selected.`, "", 3)}
      ${metricCard("Saturated prices", `${saturated} / ${session.pointDetails.length}`, "Raw values at or near a probability boundary.", "", 4)}
      </div>
    </section>
    <section class="panel chart-panel" aria-labelledby="price-curve-title">
      <div class="section-heading"><div><p class="eyebrow">Observed price + fitted curves</p><h2 id="price-curve-title">${optionTerm("YES price", "yes-price")} by SPY ${optionTerm("strike", "strike")}</h2></div><div class="section-heading-tools"><span class="evidence-tag">Model estimate</span>${optionInfo("priceCurve")}</div></div>
      <div class="chart-legend"><span><i class="legend-dot"></i>Historical PM price</span><span><i class="legend-line legend-smooth"></i>${optionTerm("Monotone smoothed", "monotone-smoothed-curve", 1)}</span><span><i class="legend-line legend-fit"></i>${optionTerm("One-lognormal fit", "one-lognormal-fit", 2)}</span></div>
      ${curveSvg(points)}
      <p class="chart-caption">Observed historical price points and two fits for ${escapeHtml(session.date)}. One-lognormal fit: ${fmtPercent(daily.singleVol)}; median curve ${optionTerm("RMSE", "rmse", 3)}: ${((Number(daily.rmse) || 0) * 100).toFixed(1)} pp. Neither curve is a calibrated probability forecast.</p>
    </section>
    <section class="panel chart-panel" aria-labelledby="iv-curve-title">
      <div class="section-heading"><div><p class="eyebrow">Derived diagnostic</p><h2 id="iv-curve-title">${optionTerm("Candidate strike IV", "candidate-iv", 1)}</h2></div><div class="section-heading-tools"><span class="evidence-tag">Exploratory</span>${optionInfo("candidateIv")}</div></div>
      <p>Candidate Black–Scholes-equivalent IV from ${optionTerm("synthetic calls", "synthetic-call", 2)}. Values above 500% are clipped in the chart; unavailable volatility inversions are omitted from the plot and shown with their ${optionTerm("inversion status", "inversion-status", 3)} in the table.</p>
      ${ivSvg(ivRows)}
      <p class="chart-caption">${optionTerm("Upper-tail assumption", "tail-assumption", 4)}: ${session.selectedTail === "zero" ? "zero beyond observed strikes" : "fitted lognormal"}. ${escapeHtml(statusLabels)}.</p>
      <div class="table-scroll"><table>
        <caption>Selected-date strike diagnostics</caption>
        <thead><tr><th scope="col">Strike</th><th scope="col">Raw PM YES</th><th scope="col">Candidate IV<sup class="term-reference" aria-hidden="true">1</sup></th><th scope="col">Inversion status<sup class="term-reference" aria-hidden="true">3</sup></th></tr></thead>
        <tbody>${ivTable}</tbody>
      </table></div>
      <p class="table-note">Unavailable values are omitted from the chart and shown with their status in the table.</p>
    </section>
    <section class="panel sensitivity-panel" aria-labelledby="sensitivity-title">
      <p class="eyebrow">Do not select a curve by appearance</p>
      <div class="section-heading"><h2 id="sensitivity-title">Full-sample smoothing sensitivity</h2>${optionInfo("sensitivity")}</div>
      <p>As λ increases the curve is smoother, but fit error rises and implied volatility shifts substantially. The selected λ above is one scenario, not a validated setting.</p>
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

function positionSectionHelp(button) {
  const tooltip = document.getElementById(button.getAttribute("aria-describedby"));
  if (!tooltip) return;
  const bounds = button.getBoundingClientRect();
  const margin = 12;
  const width = Math.min(352, window.innerWidth - margin * 2);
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
  const button = event.target.closest?.(".section-help-button");
  if (button) requestAnimationFrame(() => positionSectionHelp(button));
});
document.addEventListener("mouseover", (event) => {
  const button = event.target.closest?.(".section-help-button");
  if (button) requestAnimationFrame(() => positionSectionHelp(button));
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && document.activeElement.matches(".section-help-button")) {
    document.activeElement.blur();
  }
});
window.addEventListener("resize", () => {
  if (document.activeElement.matches(".section-help-button")) positionSectionHelp(document.activeElement);
});
window.addEventListener("scroll", () => {
  if (document.activeElement.matches(".section-help-button")) positionSectionHelp(document.activeElement);
}, true);

window.addEventListener("hashchange", render);
render();
