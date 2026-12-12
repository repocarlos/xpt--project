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
    status: "Conditional CPI pair · synthetic demo",
    summary: "Compare prices only for contracts with aligned outcomes, settlement rules, and observation times.",
    detail: "A conditional Core CPI pair is shown with synthetic fixture quotes. No observed quote series is connected to this prototype.",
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
const crossVenueData = window.CrossVenueStudyData || null;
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

function fmtPercent(value, digits = 1) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "Unavailable";
  return `${(Number(value) * 100).toFixed(digits)}%`;
}

function fmtPercentagePoints(value, digits = 1) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "Unavailable";
  return `${(Number(value) * 100).toFixed(digits)} pp`;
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

function deriveCrossVenueSnapshot(snapshot) {
  const polymarketBid = snapshot.polymarket.reduce((sum, quote) => sum + Number(quote.bid), 0);
  const polymarketAsk = snapshot.polymarket.reduce((sum, quote) => sum + Number(quote.ask), 0);
  const polymarketMid = (polymarketBid + polymarketAsk) / 2;
  const kalshiBid = Number(snapshot.kalshi.bid);
  const kalshiAsk = Number(snapshot.kalshi.ask);
  const kalshiMid = (kalshiBid + kalshiAsk) / 2;
  return {
    ...snapshot,
    polymarketBid,
    polymarketAsk,
    polymarketMid,
    polymarketSpread: polymarketAsk - polymarketBid,
    kalshiBid,
    kalshiAsk,
    kalshiMid,
    kalshiSpread: kalshiAsk - kalshiBid,
    signedGap: polymarketMid - kalshiMid,
    absoluteGap: Math.abs(polymarketMid - kalshiMid),
    skewSeconds: Math.abs((Date.parse(snapshot.kalshiAt) - Date.parse(snapshot.observedAt)) / 1000),
  };
}

function crossVenueSvg(rows) {
  const width = 920; const height = 360;
  const left = 78; const right = 28; const top = 25; const bottom = 62;
  const plotW = width - left - right; const plotH = height - top - bottom;
  const x = (index) => left + (rows.length < 2 ? plotW / 2 : (index / (rows.length - 1)) * plotW);
  const y = (value) => top + (1 - Math.max(0, Math.min(1, Number(value)))) * plotH;
  const ticks = [0, .25, .5, .75, 1];
  const grid = ticks.map((tick) => `
    ${axisLine(left, y(tick), width - right, y(tick), "chart-grid")}
    <text class="chart-tick" x="${left - 12}" y="${y(tick) + 4}" text-anchor="end">${Math.round(tick * 100)}%</text>`).join("");
  const path = (key) => rows.map((row, index) => `${index ? "L" : "M"}${x(index).toFixed(1)},${y(row[key]).toFixed(1)}`).join(" ");
  const range = (low, high, className) => {
    const upper = rows.map((row, index) => `${index ? "L" : "M"}${x(index).toFixed(1)},${y(row[high]).toFixed(1)}`).join(" ");
    const lower = [...rows].reverse().map((row, reverseIndex) => {
      const index = rows.length - reverseIndex - 1;
      return `L${x(index).toFixed(1)},${y(row[low]).toFixed(1)}`;
    }).join(" ");
    return `<path class="${className}" d="${upper} ${lower} Z"/>`;
  };
  const xLabels = rows.map((row, index) => {
    const time = new Date(row.observedAt).toISOString().slice(11, 16);
    return `<text class="chart-tick" x="${x(index)}" y="${height - 30}" text-anchor="middle">${time} UTC</text>`;
  }).join("");
  const dots = (key, className, name) => rows.map((row, index) => `<circle class="${className}" cx="${x(index)}" cy="${y(row[key])}" r="5"><title>${name} ${fmtPercent(row[key])} at ${new Date(row.observedAt).toISOString().slice(11, 19)} UTC · synthetic fixture</title></circle>`).join("");
  const descriptions = rows.map((row, index) => `Snapshot ${index + 1}: Polymarket midpoint ${fmtPercent(row.polymarketMid)}, Kalshi midpoint ${fmtPercent(row.kalshiMid)}, signed gap ${row.signedGap >= 0 ? "+" : ""}${(row.signedGap * 100).toFixed(1)} percentage points`).join(". ");
  return `<svg class="data-chart cross-venue-chart" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="cross-chart-title cross-chart-desc">
    <title id="cross-chart-title">Synthetic midpoint comparison with bid and ask ranges</title>
    <desc id="cross-chart-desc">Hand-authored synthetic demonstration only; no venue observations. Vertical axis is YES quote price as percent of payout. Polymarket price is the sum of five mapped YES outcome quotes. ${escapeHtml(descriptions)}.</desc>
    ${grid}
    ${range("polymarketBid", "polymarketAsk", "quote-range quote-range-poly")}
    ${range("kalshiBid", "kalshiAsk", "quote-range quote-range-kalshi")}
    ${axisLine(left, top, left, top + plotH)}${axisLine(left, top + plotH, width - right, top + plotH)}
    <path class="cross-line cross-line-poly" d="${path("polymarketMid")}"/>
    <path class="cross-line cross-line-kalshi" d="${path("kalshiMid")}"/>
    ${dots("polymarketMid", "cross-dot cross-dot-poly", "Polymarket mapped-union midpoint")}
    ${dots("kalshiMid", "cross-dot cross-dot-kalshi", "Kalshi midpoint")}
    ${xLabels}
    <text class="chart-axis-label" x="${left + plotW / 2}" y="${height - 5}" text-anchor="middle">Synthetic snapshot time · UTC</text>
    <text class="chart-axis-label" transform="translate(18 ${top + plotH / 2}) rotate(-90)" text-anchor="middle">YES quote price</text>
  </svg>`;
}

function crossVenuePage() {
  if (!crossVenueData || !Array.isArray(crossVenueData.snapshots) || !crossVenueData.snapshots.length) {
    return placeholderPage("cross-venue");
  }
  const event = crossVenueData.event;
  const rows = crossVenueData.snapshots.map(deriveCrossVenueSnapshot);
  const unionOutcomes = event.polymarketOutcomes.map((outcome) => `<li>${escapeHtml(outcome)}</li>`).join("");
  const snapshotOptions = rows.map((row, index) => `<option value="${escapeHtml(row.id)}" ${index === rows.length - 1 ? "selected" : ""}>${escapeHtml(row.label)} · ${new Date(row.observedAt).toISOString().slice(11, 16)} UTC</option>`).join("");
  const snapshotRows = rows.map((row) => `
    <tr><th scope="row">${escapeHtml(row.label)}</th><td>${fmtPercent(row.polymarketBid)}</td><td>${fmtPercent(row.polymarketAsk)}</td><td>${fmtPercent(row.polymarketMid)}</td><td>${fmtPercent(row.kalshiBid)}</td><td>${fmtPercent(row.kalshiAsk)}</td><td>${fmtPercent(row.kalshiMid)}</td><td>${fmtPercentagePoints(row.signedGap)}</td><td>${fmtPercentagePoints(row.absoluteGap)}</td><td>${fmtPercentagePoints(row.polymarketSpread)}</td><td>${fmtPercentagePoints(row.kalshiSpread)}</td><td>${row.skewSeconds.toFixed(0)} sec</td><td>${new Date(row.observedAt).toISOString().slice(11, 19)} / ${new Date(row.kalshiAt).toISOString().slice(11, 19)} UTC</td></tr>`).join("");
  return `
    <p class="eyebrow"><a href="#/">Dashboard</a> / Polymarket vs Kalshi</p>
    <section class="hero study-hero cross-venue-hero" aria-labelledby="page-title">
      <span class="scope-tag">Conditional pair · synthetic demonstration only</span>
      <h1 id="page-title">Core CPI: cross-venue comparison</h1>
      <p class="lede">Compare the Kalshi “Above 2.8%” contract with the mapped Polymarket YES outcomes for December 2026 Core CPI YoY.</p>
      <div class="hero-facts"><span>Observed synchronized pairs: 0</span><span>Fixture snapshots: ${rows.length}</span><span>Settlement source: BLS</span></div>
    </section>
    <section class="state-panel cross-venue-notice" role="note">
      <strong>Every quote and gap below is invented for interface demonstration.</strong>
      These values are not current or historical market observations, and they do not establish disagreement, mispricing, a forecast, or a trading opportunity.
    </section>
    <section class="panel pair-definition" aria-labelledby="pair-title">
      <div class="section-heading"><div><p class="eyebrow">Pair definition</p><h2 id="pair-title">A conditional, not fully verified, equivalence</h2></div><span class="evidence-tag">Conditional match</span></div>
      <p>For the scheduled BLS release, Kalshi <strong>${escapeHtml(event.kalshiContract)}</strong> is mapped to the union of these Polymarket YES outcomes:</p>
      <ul class="outcome-list">${unionOutcomes}</ul>
      <p class="status-line">Release is scheduled for Jan 13, 2027 at 8:30 a.m. ET; the reviewed note records a Kalshi close at 8:25 a.m. ET. Polymarket metadata displays Jan 12, while its written resolution is at publication. Its fallback can use the prior month; Kalshi can extend settlement during shutdown delays. Equivalence outside the scheduled release is not established.</p>
      <p class="source-credit">Underlying resolution source: ${escapeHtml(event.source)}. Venue contracts: <a href="${escapeHtml(event.polymarketUrl)}" rel="noreferrer">Polymarket event page</a> · <a href="${escapeHtml(event.kalshiUrl)}" rel="noreferrer">Kalshi market page</a>. Exact venue IDs are not recorded in the reviewed pair note.</p>
    </section>
    <section class="panel cross-venue-controls" aria-labelledby="snapshot-title">
      <div><p class="eyebrow">Fixture explorer</p><h2 id="snapshot-title">Selected synthetic snapshot</h2></div>
      <label for="cross-snapshot-select">Snapshot
        <select id="cross-snapshot-select" aria-label="Choose synthetic quote snapshot">${snapshotOptions}</select>
        <small class="control-help">Hand-authored fixture; timestamps are illustrative only.</small>
      </label>
    </section>
    <div id="cross-venue-selected" aria-live="polite"></div>
    <section class="panel chart-panel" aria-labelledby="cross-chart-heading">
      <div class="section-heading"><div><p class="eyebrow">Descriptive view</p><h2 id="cross-chart-heading">Synthetic midpoints and quote ranges</h2></div><span class="evidence-tag">Synthetic fixture</span></div>
      <div class="chart-legend"><span><i class="legend-line cross-legend-poly"></i>Polymarket mapped-union midpoint</span><span><i class="legend-line cross-legend-kalshi"></i>Kalshi midpoint</span><span><i class="legend-range cross-range-poly"></i>Polymarket bid–ask range</span><span><i class="legend-range cross-range-kalshi"></i>Kalshi bid–ask range</span></div>
      ${crossVenueSvg(rows)}
      <p class="chart-caption">For this invented example only, the mapped Polymarket YES bid and ask are the sums across five component outcomes. Midpoint gaps are descriptive arithmetic on fixture values, not observed market disagreement.</p>
    </section>
    <section class="panel session-data-panel" aria-labelledby="quotes-title">
      <h2 id="quotes-title">Paired synthetic snapshot table</h2>
      <div class="table-scroll"><table>
        <caption>All three hand-authored synthetic snapshots · prices as percent of binary payout; gaps and spreads in percentage points</caption>
        <thead><tr><th scope="col">Snapshot</th><th scope="col">PM union bid</th><th scope="col">PM union ask</th><th scope="col">PM midpoint</th><th scope="col">Kalshi bid</th><th scope="col">Kalshi ask</th><th scope="col">Kalshi midpoint</th><th scope="col">Signed gap</th><th scope="col">Absolute gap</th><th scope="col">PM spread</th><th scope="col">Kalshi spread</th><th scope="col">Timestamp skew</th><th scope="col">PM / Kalshi quote time</th></tr></thead>
        <tbody>${snapshotRows}</tbody>
      </table></div>
      <p class="table-note">The signed gap is Polymarket midpoint minus Kalshi midpoint. Size and depth are unavailable in this fixture; freshness/staleness is not assessed. Missing values are not zero.</p>
    </section>
    <section class="panel quote-side-panel" aria-labelledby="quote-side-title">
      <p class="eyebrow">Separate from midpoint comparison</p>
      <h2 id="quote-side-title">Synthetic quote-side arithmetic</h2>
      <p>These crossing-side calculations are shown only to distinguish quote-side math from midpoint gaps. They are pre-fee arithmetic on made-up fixture values, not execution estimates or evidence of an opportunity.</p>
      <div id="cross-venue-quote-side" class="metric-grid quote-side-grid" aria-live="polite"></div>
    </section>
    <section class="panel session-data-panel" aria-labelledby="components-title">
      <h2 id="components-title">Polymarket union components</h2>
      <p>The mapped event is represented by five disjoint YES outcomes; their synthetic quotes are summed for this display. The table exposes the components so the aggregation is inspectable.</p>
      <div class="table-scroll"><table>
        <caption>Five synthetic component YES quotes for selected snapshot</caption>
        <thead><tr><th scope="col">Polymarket outcome</th><th scope="col">YES bid</th><th scope="col">YES ask</th><th scope="col">Included in mapped union</th></tr></thead>
        <tbody id="cross-components-body"></tbody>
        <tfoot id="cross-components-foot"></tfoot>
      </table></div>
    </section>
    <div class="panel-grid cross-availability-grid">
      <section class="panel unavailable-panel" aria-labelledby="outcome-title"><p class="eyebrow">Outcome evaluation</p><h2 id="outcome-title">Unavailable</h2><p>The scheduled release has not occurred in this fixture context, and no approved resolved-event dataset is attached. No accuracy score or calibration result is calculated.</p></section>
      <section class="panel unavailable-panel" aria-labelledby="execution-title"><p class="eyebrow">Execution assessment</p><h2 id="execution-title">Unavailable</h2><p>There are no real quotes, sizes, depth, fee inputs, account access checks, or execution records. Quote-side margins and tradeability are not inferred from these fixture numbers.</p></section>
    </div>
    <details class="panel methods-panel"><summary>Method, data quality, and limits</summary>
      <p><strong>Signed gap:</strong> Polymarket mapped-union midpoint minus Kalshi midpoint. A positive number means only that the synthetic Polymarket midpoint is higher in this example. Absolute gap is its magnitude. Spreads are ask minus bid.</p>
      <p><strong>Aggregation caveat:</strong> component bid/ask sums are illustrative arithmetic; they are not an executable quote for a portfolio of component contracts. This page does not model component liquidity, fees, settlement risk, or order-book depth.</p>
      <p><strong>Timing and resolution:</strong> quote-time skew in the fixture is computed from its illustrative timestamps. It does not establish live synchronization or freshness. The pair is conditional for the scheduled CPI publication; Polymarket end-date metadata and Kalshi close time differ, and exceptional resolution fallbacks are not equivalent.</p>
      <p><strong>Evidence boundary:</strong> no outcome evaluation, validated discrepancy, or executable opportunity is shown. The values cannot support a market claim. Replace only with an approved, reproducible data source and preserve source, timestamp, size, and resolution provenance.</p>
    </details>
    <a class="text-link" href="#/">← Back to all three studies</a>`;
}

function mountCrossVenueControls() {
  const select = document.querySelector("#cross-snapshot-select");
  const output = document.querySelector("#cross-venue-selected");
  if (!select || !output || !crossVenueData) return;
  const renderSnapshot = () => {
    const snapshot = crossVenueData.snapshots.find((row) => row.id === select.value);
    if (!snapshot) return;
    const row = deriveCrossVenueSnapshot(snapshot);
    const signed = `${row.signedGap >= 0 ? "+" : "−"}${(Math.abs(row.signedGap) * 100).toFixed(1)} pp`;
    output.innerHTML = `
      <section class="metric-grid cross-metric-grid" aria-label="Selected synthetic quote metrics">
        ${metricCard("Polymarket mapped midpoint", fmtPercent(row.polymarketMid), `Synthetic · ${fmtPercent(row.polymarketBid)} bid / ${fmtPercent(row.polymarketAsk)} ask`)}
        ${metricCard("Kalshi midpoint", fmtPercent(row.kalshiMid), `Synthetic · ${fmtPercent(row.kalshiBid)} bid / ${fmtPercent(row.kalshiAsk)} ask`)}
        ${metricCard("Signed midpoint gap", signed, "Polymarket minus Kalshi · synthetic only", "metric-warning")}
        ${metricCard("Absolute midpoint gap", `${(row.absoluteGap * 100).toFixed(1)} pp`, "Descriptive fixture arithmetic; not an edge")}
      </section>
      <section class="state-panel cross-quality-summary" role="note"><strong>Quality context:</strong> synthetic time skew ${row.skewSeconds.toFixed(0)} sec · quote size/depth unavailable · freshness not assessed · observed data none.</section>`;
    document.querySelector("#cross-venue-quote-side").innerHTML = `
      ${metricCard("Kalshi bid − PM union ask", fmtPercentagePoints(row.kalshiBid - row.polymarketAsk), "Synthetic gross margin · before fees, with no depth")}
      ${metricCard("PM union bid − Kalshi ask", fmtPercentagePoints(row.polymarketBid - row.kalshiAsk), "Synthetic gross margin · before fees, with no depth")}`;
    document.querySelector("#cross-components-body").innerHTML = row.polymarket.map((quote) => `
      <tr><th scope="row">${escapeHtml(quote.outcome)}</th><td>${fmtPercent(quote.bid)}</td><td>${fmtPercent(quote.ask)}</td><td>Yes</td></tr>`).join("");
    document.querySelector("#cross-components-foot").innerHTML = `<tr><th scope="row">Mapped union total</th><td>${fmtPercent(row.polymarketBid)}</td><td>${fmtPercent(row.polymarketAsk)}</td><td>Sum of five fixture rows</td></tr>`;
  };
  select.addEventListener("change", renderSnapshot);
  renderSnapshot();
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

function metricCard(label, value, caption, className = "") {
  return `<article class="metric-card ${className}"><p>${escapeHtml(label)}</p><strong>${escapeHtml(value)}</strong><span>${escapeHtml(caption)}</span></article>`;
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
  </table></div><p class="table-note">*Candidate strike-IV medians use the fitted-lognormal upper-tail assumption. They are not listed IVs. “Successful” counts are inversion outputs, not validation.</p>`;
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
      <span class="scope-tag">Exploratory diagnostic · historical price-only inputs</span>
      <h1 id="page-title">SPY daily threshold study</h1>
      <p class="lede">A close-above prediction-market price curve, its smoothing sensitivity, and the candidate volatility outputs produced from that curve.</p>
      <div class="hero-facts"><span>83 sessions</span><span>11 strikes per session</span><span>One expiry at a time</span></div>
    </section>
    <section class="state-panel exploratory-notice" role="note">
      <strong>Exploratory, not a validated IV surface.</strong>
      Smoothing strength materially changes candidate volatility. PM history contains price points, not archived bid/ask or depth. No PM-versus-listed-IV gap or trade signal is shown.
    </section>
    <section class="panel options-controls" aria-labelledby="controls-title">
      <div><p class="eyebrow">Choose a slice</p><h2 id="controls-title">Daily view</h2></div>
      <label>Session date
        <input id="session-select" type="date" min="${escapeHtml(firstDate)}" max="${escapeHtml(latest)}" value="${escapeHtml(latest)}" aria-label="Choose SPY session date" aria-describedby="session-date-help">
        <small class="control-help" id="session-date-help">Saved sessions: ${escapeHtml(firstDate)} to ${escapeHtml(latest)}. Dates without an archived session will be marked unavailable.</small>
      </label>
      <label>Smoothing λ
        <select id="lambda-select" aria-label="Choose smoothing strength">
          ${optionData.lambdas.map((value) => `<option value="${escapeHtml(value)}" ${String(value) === "1.0" ? "selected" : ""}>${escapeHtml(value)}</option>`).join("")}
        </select>
      </label>
      <label>Call-tail assumption
        <select id="tail-select" aria-label="Choose upper-tail assumption">
          <option value="fitted_lognormal" selected>Fitted lognormal</option>
          <option value="zero">Zero beyond observed strikes</option>
        </select>
      </label>
    </section>
    <div id="options-dashboard" aria-live="polite"></div>
    <section class="panel rules-panel" aria-labelledby="contract-title">
      <h2 id="contract-title">What these contracts resolve on</h2>
      <p>Each selected Polymarket contract pays YES if the Pyth SPY close for that session is strictly above its strike; exact equality resolves NO. The archived points target approximately 15:45 ET. November 27, 2026 is excluded because the exchange closed early, before that target.</p>
      <p class="status-line">The plotted values are historical PM prices, not bid/ask midpoints. Age is the distance from the requested snapshot time to the selected archived point.</p>
    </section>
    <section class="panel listed-context" aria-labelledby="listed-title">
      <p class="eyebrow">Separate reference · not a matched benchmark</p>
      <h2 id="listed-title">Listed-options context</h2>
      <p>A free SPY dataset provides post-close 30-day ATM IV for 73 of 74 overlapping sessions and front-expiry ATM IV for 72. Those summaries are not strike-by-expiry quotes, do not align to the PM snapshot, and the front-expiry measure excludes same-day expiry. They are context only; no ΔIV is calculated.</p>
      <p class="source-credit">SpyForecast sample: <a href="https://github.com/spyforecast/History-of-options-positioning" rel="noreferrer">dataset</a> · <a href="https://creativecommons.org/licenses/by-nc-sa/4.0/" rel="noreferrer">CC BY-NC-SA 4.0</a> · <a href="https://spyforecast.com/terms.html" rel="noreferrer">terms</a>. This local prototype is temporary and non-public.</p>
    </section>
    <details class="panel methods-panel"><summary>Method, source, and limits</summary>
      <p>The monotone curve minimizes equal-weight probability-price error plus λ times squared second differences, constrained to be non-increasing in strike and between zero and one. λ values are sensitivity cases, not a selected optimum. The one-lognormal fit estimates one volatility per daily expiry; it is not a strike smile.</p>
      <p>Candidate strike IVs are produced by integrating the smoothed digital curve into synthetic calls and inverting Black–Scholes. The upper-tail assumption affects results. The PM price curve itself estimates the forward; independent spot and carry inputs are unavailable in this sample. Failed, boundary, and below-intrinsic cases remain unavailable.</p>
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
      ${metricCard("Raw upward steps", String(upward), "A close-above curve should not rise with strike.", upward ? "metric-warning" : "")}
      ${metricCard("Median point age", ageMedian === null ? "Unavailable" : `${Math.round(ageMedian)} sec`, "Price point age from the snapshot target.")}
      ${metricCard("Largest smoothing move", `${(maxAdjustment * 100).toFixed(1)} pp`, `λ = ${lambda}; no optimum is selected.`)}
      ${metricCard("Saturated prices", `${saturated} / ${session.pointDetails.length}`, "Raw values at or near a probability boundary.")}
    </section>
    <section class="panel chart-panel" aria-labelledby="price-curve-title">
      <div class="section-heading"><div><p class="eyebrow">Observed price + fitted curves</p><h2 id="price-curve-title">YES price by SPY strike</h2></div><span class="evidence-tag">Model estimate</span></div>
      <div class="chart-legend"><span><i class="legend-dot"></i>Historical PM price</span><span><i class="legend-line legend-smooth"></i>Monotone smoothed</span><span><i class="legend-line legend-fit"></i>One-lognormal fit</span></div>
      ${curveSvg(points)}
      <p class="chart-caption">Observed historical price points and two fits for ${escapeHtml(session.date)}. One-lognormal fit: ${fmtPercent(daily.singleVol)}; median curve RMSE: ${((Number(daily.rmse) || 0) * 100).toFixed(1)} pp. Neither curve is a calibrated probability forecast.</p>
    </section>
    <section class="panel chart-panel" aria-labelledby="iv-curve-title">
      <div class="section-heading"><div><p class="eyebrow">Derived diagnostic</p><h2 id="iv-curve-title">Candidate strike IV</h2></div><span class="evidence-tag">Exploratory</span></div>
      <p>Candidate BS-equivalent IV from synthetic calls. Values above 500% are clipped in the chart; unavailable inversions are omitted from the plot and shown with their status in the table.</p>
      ${ivSvg(ivRows)}
      <p class="chart-caption">Tail assumption: ${session.selectedTail === "zero" ? "zero beyond observed strikes" : "fitted lognormal"}. ${escapeHtml(statusLabels)}.</p>
      <div class="table-scroll"><table>
        <caption>Selected-date strike diagnostics</caption>
        <thead><tr><th scope="col">Strike</th><th scope="col">Raw PM YES</th><th scope="col">Candidate IV</th><th scope="col">Inversion status</th></tr></thead>
        <tbody>${ivTable}</tbody>
      </table></div>
    </section>
    <section class="panel sensitivity-panel" aria-labelledby="sensitivity-title">
      <p class="eyebrow">Do not select a curve by appearance</p>
      <h2 id="sensitivity-title">Full-sample smoothing sensitivity</h2>
      <p>As λ increases the curve is smoother, but fit error rises and implied volatility shifts substantially. The selected λ above is one scenario, not a validated setting.</p>
      ${sensitivityTable()}
    </section>
    <section class="panel session-data-panel" aria-labelledby="coverage-title">
      <h2 id="coverage-title">Selected slice coverage</h2>
      <dl class="data-list">
        <dt>Session date</dt><dd>${escapeHtml(session.date)}</dd>
        <dt>Threshold count</dt><dd>${points.length}</dd>
        <dt>Strike range</dt><dd>$${Number(points[0].strike).toFixed(0)}–$${Number(points[points.length - 1].strike).toFixed(0)}</dd>
        <dt>Successful IV cells</dt><dd>${callRows.filter((row) => row.status === "ok").length} of ${callRows.length}</dd>
        <dt>Snapshot basis</dt><dd>Archived historical price points; no bid, ask, or depth</dd>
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
  else if (route === "#/studies/cross-venue") app.innerHTML = crossVenuePage();
  else app.innerHTML = `<section class="state-panel"><h1>Page not found</h1><p>That page is not part of this prototype.</p><a href="#/">Return to the dashboard</a></section>`;

  for (const link of document.querySelectorAll(".study-tabs a")) {
    if (link.getAttribute("href") === route) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (route === "#/studies/options") mountOptionsControls();
  if (route === "#/studies/cross-venue") mountCrossVenueControls();
}

window.addEventListener("hashchange", render);
render();
