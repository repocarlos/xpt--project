(function attachWeatherStudy(global) {
  // Weather tab: one "reading card" per event. It answers, in order:
  // what is the bet, what does the market expect, what does NOAA expect,
  // do they disagree beyond rounding, what ordinary reasons could explain a
  // gap, what would acting cost, and how reliable has this market been.
  const MARKET = "#ff9652";
  const FORECAST = "#4bbcff";
  let cardPromise;

  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
  const num = (value) => (value === null || value === undefined || value === "" || !Number.isFinite(Number(value)) ? null : Number(value));
  const pct = (value, digits = 0) => (num(value) === null ? "—" : `${(num(value) * 100).toFixed(digits)}%`);
  const cents = (value) => {
    if (num(value) === null) return "—";
    const tenths = Math.round(num(value) * 1000);
    return `${(tenths / 10).toFixed(tenths % 10 ? 1 : 0)}¢`;
  };
  const signedPts = (value) => {
    if (num(value) === null) return "—";
    const points = Math.round(value * 100);
    return points === 0 ? "0 pts" : `${points > 0 ? "+" : "−"}${Math.abs(points)} pts`;
  };

  function when(iso) {
    if (!iso) return "unknown time";
    const date = new Date(iso);
    return `${date.toLocaleString("en-US", { timeZone: "America/New_York", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })} New York time`;
  }

  function loadCard() {
    if (!cardPromise) {
      cardPromise = fetch("./weather-card.json").then((response) => {
        if (!response.ok) throw new Error(`Reading card request failed (${response.status}).`);
        return response.json();
      }).then((card) => {
        if (card.schema !== "weather-reading-card/1" || !Array.isArray(card.rows)) throw new Error("Reading card has an unexpected format.");
        return card;
      });
    }
    return cardPromise;
  }

  function weatherPage() {
    return `
      <p class="eyebrow"><a href="#/">Dashboard</a> / Weather</p>
      <section class="hero study-hero weather-hero" aria-labelledby="weather-title">
        <span class="scope-tag">Weather markets · every city, every contract type</span>
        <h1 id="weather-title">Which weather markets can you trust?</h1>
        <p class="lede">Each temperature and rain market is scored against what actually happened and against NOAA's free forecast: is it calibrated, does it beat NOAA, does it ignore NOAA, and do its errors move with other cities?</p>
      </section>
      <div class="weather-views" role="group" aria-label="Weather views">
        <button type="button" data-weather-view="league" aria-pressed="true">League table · all markets</button>
        <button type="button" data-weather-view="card" aria-pressed="false">Reading card · one event</button>
      </div>
      <div id="weather-body" aria-live="polite"><section class="state-panel" role="status"><h2>Loading…</h2><p>No live market request is made.</p></section></div>`;
  }

  function distributionChart(rows) {
    const width = 1000; const height = 380;
    const left = 64; const right = 20; const top = 24; const bottom = 70;
    const plotW = width - left - right; const plotH = height - top - bottom;
    const max = Math.min(1, Math.max(0.25, ...rows.map((r) => Math.max(r.market_probability, r.forecast_high))) * 1.08);
    const y = (v) => top + (1 - v / max) * plotH;
    const slot = plotW / rows.length; const bar = Math.min(54, slot * 0.3);
    const ticks = [0, 0.25, 0.5, 0.75, 1].filter((t) => t <= max + 1e-9);
    const grid = ticks.map((t) => `<line class="chart-grid" x1="${left}" x2="${width - right}" y1="${y(t)}" y2="${y(t)}"/><text class="chart-tick" x="${left - 10}" y="${y(t) + 4}" text-anchor="end">${Math.round(t * 100)}%</text>`).join("");
    const bars = rows.map((r, i) => {
      const cx = left + slot * (i + 0.5);
      const mx = cx - bar - 3; const fx = cx + 3;
      const whisker = `<line x1="${fx + bar / 2}" x2="${fx + bar / 2}" y1="${y(r.forecast_high)}" y2="${y(r.forecast_low)}" stroke="#d9f1ff" stroke-width="2"/><line x1="${fx + bar / 2 - 7}" x2="${fx + bar / 2 + 7}" y1="${y(r.forecast_high)}" y2="${y(r.forecast_high)}" stroke="#d9f1ff" stroke-width="2"/><line x1="${fx + bar / 2 - 7}" x2="${fx + bar / 2 + 7}" y1="${y(r.forecast_low)}" y2="${y(r.forecast_low)}" stroke="#d9f1ff" stroke-width="2"/>`;
      const flag = r.status === "within" ? "" : `<text x="${cx}" y="${top + 12}" text-anchor="middle" fill="var(--warning)" font-size="13">outside rounding</text>`;
      return `<g><title>${esc(r.label)} · market ${pct(r.market_probability, 1)} (YES ${cents(r.yes_bid)} bid / ${cents(r.yes_ask)} ask) · forecast ${pct(r.forecast_probability, 1)}, rounding allows ${pct(r.forecast_low)}–${pct(r.forecast_high)}</title>
        <rect x="${mx}" y="${y(r.market_probability)}" width="${bar}" height="${y(0) - y(r.market_probability)}" fill="${MARKET}" rx="2"/>
        <rect x="${fx}" y="${y(r.forecast_probability)}" width="${bar}" height="${y(0) - y(r.forecast_probability)}" fill="${FORECAST}" rx="2"/>
        ${whisker}${flag}
        <text class="chart-tick" x="${cx}" y="${height - bottom + 22}" text-anchor="middle">${esc(r.label)}</text></g>`;
    }).join("");
    return `<svg class="data-chart weather-chart" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="dist-title dist-desc">
      <title id="dist-title">Market-implied versus forecast probability by temperature range</title>
      <desc id="dist-desc">For each range: the market's rescaled midpoint probability, NOAA's central forecast probability, and the span the forecast's whole-degree rounding allows. The table below lists every value.</desc>
      ${grid}<line class="chart-axis" x1="${left}" x2="${width - right}" y1="${y(0)}" y2="${y(0)}"/>${bars}
      <text class="chart-axis-label" x="${left + plotW / 2}" y="${height - 12}" text-anchor="middle">Reported daily high (whole °F)</text>
      <text class="chart-axis-label" transform="translate(16 ${top + plotH / 2}) rotate(-90)" text-anchor="middle">Probability</text>
    </svg>
    <div class="weather-legend"><span class="weather-legend-item"><i style="--series-color:${MARKET}"></i>Market (YES midpoints rescaled to 100%)</span><span class="weather-legend-item"><i style="--series-color:${FORECAST}"></i>NOAA blend, central estimate</span><span class="weather-legend-item"><i style="--series-color:#d9f1ff"></i>Range the forecast's rounding allows</span></div>`;
  }

  function checkList(checks) {
    const icon = { ok: "✓", check: "!", unknown: "?" };
    const word = { ok: "Fine", check: "Look closer", unknown: "Not known" };
    return `<ul class="weather-checks">${checks.map((c) => `<li class="weather-check weather-check-${esc(c.status)}"><span class="weather-check-icon" aria-hidden="true">${icon[c.status] || "?"}</span><div><strong>${esc(c.title)}</strong> <span class="weather-check-word">${word[c.status] || ""}</span><p>${esc(c.detail)}</p></div></li>`).join("")}</ul>`;
  }

  function costTable(rows) {
    const body = rows.map((r) => {
      const yesGap = num(r.forecast_probability) === null || num(r.yes_breakeven) === null ? null : r.forecast_probability - r.yes_breakeven;
      const noGap = num(r.forecast_probability) === null || num(r.no_breakeven) === null ? null : (1 - r.forecast_probability) - r.no_breakeven;
      const centralClears = (yesGap ?? -1) > 0 || (noGap ?? -1) > 0;
      const read = r.paper_candidate
        ? `<span class="result-status status-unavailable">Paper candidate (${esc(r.paper_candidate.toUpperCase())}) · not advice</span>`
        : centralClears ? "Central forecast clears costs, but rounding could erase it" : "No gap left after costs";
      return `<tr><th scope="row">${esc(r.label)}</th><td>${cents(r.yes_bid)} / ${cents(r.yes_ask)}</td><td>${pct(r.market_probability)}</td><td>${pct(r.forecast_probability)} <small>(${pct(r.forecast_low)}–${pct(r.forecast_high)})</small></td><td>${cents(r.fee_yes_per_contract)}</td><td>${cents(r.yes_breakeven)} <small>${signedPts(yesGap)}</small></td><td>${cents(r.no_breakeven)} <small>${signedPts(noGap)}</small></td><td>${read}</td></tr>`;
    }).join("");
    return `<div class="table-scroll"><table class="weather-cost-table">
      <caption>Prices, forecast and the full cost of crossing the spread with a taker order</caption>
      <thead><tr><th scope="col">Range</th><th scope="col">YES bid / ask</th><th scope="col">Market</th><th scope="col">Forecast (rounding span)</th><th scope="col">Fee / contract</th><th scope="col">Buy YES needs</th><th scope="col">Buy NO needs</th><th scope="col">Reading</th></tr></thead>
      <tbody>${body}</tbody></table></div>
      <p class="table-note">“Needs” is the probability at which buying at the ask plus Kalshi's general taker fee (0.07 × P × (1 − P) per contract, 100-lot) breaks even; the number beside it is the central forecast minus that hurdle. A range is a paper candidate only if the forecast's <em>whole rounding span</em> clears the hurdle. That is a research flag, not a recommendation.</p>`;
  }

  function reliabilityChart(lead) {
    const size = 360; const pad = 56; const inner = size - pad * 2;
    const x = (v) => pad + v * inner; const y = (v) => size - pad - v * inner;
    const points = lead.bins.map((b) => `<g><title>Price ${pct(b.mean_price)} → happened ${pct(b.frequency)} (95% CI ${pct(b.ci_low)}–${pct(b.ci_high)}, n=${b.n})</title><line x1="${x(b.mean_price)}" x2="${x(b.mean_price)}" y1="${y(b.ci_low)}" y2="${y(b.ci_high)}" stroke="${MARKET}" stroke-width="2"/><circle cx="${x(b.mean_price)}" cy="${y(b.frequency)}" r="${Math.min(9, 3 + Math.sqrt(b.n) / 3)}" fill="${MARKET}"/></g>`).join("");
    const ticks = [0, 0.5, 1].map((t) => `<text class="chart-tick" x="${x(t)}" y="${size - pad + 18}" text-anchor="middle">${t * 100}%</text><text class="chart-tick" x="${pad - 8}" y="${y(t) + 4}" text-anchor="end">${t * 100}%</text>`).join("");
    return `<svg class="data-chart" viewBox="0 0 ${size} ${size}" role="img" aria-label="Reliability for ${esc(lead.lead)}: market price against how often the range happened"><rect x="${pad}" y="${pad}" width="${inner}" height="${inner}" fill="none" stroke="var(--line)"/><line x1="${x(0)}" y1="${y(0)}" x2="${x(1)}" y2="${y(1)}" stroke="var(--muted)" stroke-dasharray="5 5"/>${points}${ticks}<text class="chart-axis-label" x="${size / 2}" y="${size - 6}" text-anchor="middle">Market price</text><text class="chart-axis-label" transform="translate(10 ${size / 2}) rotate(-90)" text-anchor="middle">How often it happened</text></svg>`;
  }

  function trackRecord(card) {
    const track = card.track_record;
    if (!track || !track.leads?.length) {
      return `<section class="panel" aria-labelledby="track-title"><p class="eyebrow">Step 5 · Can I trust the price?</p><h2 id="track-title">Track record</h2>
        <p>The most useful number for a retail reader is how often a price came true: when this market said 70%, did it happen about 70% of the time? That needs resolved history, which is not loaded yet.</p>
        <p class="status-line">Run on a machine with internet access (data stays local in <code>weather/data/</code> until source permission is recorded):</p>
        <pre class="weather-command"><code>${esc(card.track_record_howto)}</code></pre></section>`;
    }
    const leadName = { day_before_noon: "Noon the day before", morning_of: "8 a.m. on the day" };
    return `<section class="panel" aria-labelledby="track-title"><p class="eyebrow">Step 5 · Can I trust the price?</p><h2 id="track-title">Track record · ${track.n_events} resolved events</h2>
      <p>Points on the dashed line mean prices came true as often as they claimed. Bars are 95% intervals: with few events, wide bars mean “not enough evidence yet”.</p>
      <div class="weather-track-grid">${track.leads.map((lead) => `<figure><figcaption><strong>${esc(leadName[lead.lead] || lead.lead)}</strong> · ${lead.n} prices · Brier ${lead.brier_market.toFixed(3)}${lead.brier_forecast !== null ? ` (NOAA ${lead.brier_forecast.toFixed(3)} on ${lead.n_forecast})` : ""}</figcaption>${reliabilityChart(lead)}${lead.longshot_n ? `<p class="table-note">Ranges priced under 10¢: average price ${pct(lead.longshot_mean_price, 1)}, came true ${pct(lead.longshot_frequency, 1)} of the time (n=${lead.longshot_n}).</p>` : ""}</figure>`).join("")}</div></section>`;
  }

  function cardHtml(card) {
    const h = card.headline;
    const verdictClass = h.verdict === "consistent" ? "weather-verdict-ok" : h.verdict === "different" ? "weather-verdict-diff" : "weather-verdict-mid";
    const verdictWord = { consistent: "In line with the forecast", mostly_consistent: "Mostly in line", different: "Different story" }[h.verdict] || h.verdict;
    return `
      <section class="state-panel" role="note"><strong>Data status.</strong> ${esc(card.data_notice)}</section>

      <section class="panel weather-bet" aria-labelledby="bet-title">
        <p class="eyebrow">Step 1 · What is the bet?</p>
        <h2 id="bet-title">${esc(card.contract.city)} daily high · ${esc(card.event.date)} · ${esc(card.contract.venue)} ${esc(card.event.event_ticker)}</h2>
        <p>Each range pays $1 if the official high lands in it, and $0 otherwise. The price is roughly the market's probability.</p>
        <dl class="data-list">
          <dt>Measured at</dt><dd>${esc(card.contract.station_name)} (${esc(card.contract.station_code)})</dd>
          <dt>Official source</dt><dd>${esc(card.contract.resolution_source)}</dd>
          <dt>Which hours count</dt><dd>${esc(card.contract.day_definition)}</dd>
          <dt>Prices taken</dt><dd>${esc(when(card.event.prices_at_utc))}</dd>
          <dt>Rule text (one range)</dt><dd><q>${esc(card.event.rules_example)}</q></dd>
        </dl>
        <p class="weather-venue-note"><strong>Same headline, different bet:</strong> ${esc(card.other_venue.comparison_note)}</p>
      </section>

      <section class="panel weather-reading" aria-labelledby="reading-title">
        <div class="section-heading"><div><p class="eyebrow">Step 2 · What the market and NOAA expect</p><h2 id="reading-title">The reading</h2></div><span class="scope-tag ${verdictClass}">${esc(verdictWord)}</span></div>
        <ul class="weather-reading-lines"><li><span class="weather-dot" style="--dot:${MARKET}"></span>${esc(h.market)}</li><li><span class="weather-dot" style="--dot:${FORECAST}"></span>${esc(h.forecast)} ${esc(card.forecast.summary)}</li><li>${esc(h.gap)}</li></ul>
        <p class="weather-verdict-text"><strong>${esc(h.verdict_text)}</strong></p>
        ${distributionChart(card.rows)}
        <p class="chart-caption">YES midpoints add up to ${pct(1 + card.market.overround, 1)}, so they are rescaled to 100%. Bids add up to ${pct(card.market.sum_bids)} and asks to ${pct(card.market.sum_asks)}. Forecast: ${esc(card.forecast.name)}, ${esc(card.forecast.station)}, run ${esc(card.forecast.cycle_utc)} UTC, mean ${card.forecast.mean_f}°F, SD ${card.forecast.sd_f}°F. NOAA publishes these as whole degrees, so each forecast bar carries the span its rounding allows.</p>
      </section>

      <section class="panel" aria-labelledby="checks-title">
        <p class="eyebrow">Step 3 · Before reading anything into a gap</p>
        <h2 id="checks-title">Ordinary reasons the market and forecast differ</h2>
        ${checkList(card.checks)}
      </section>

      <section class="panel" aria-labelledby="cost-title">
        <p class="eyebrow">Step 4 · What acting would cost</p>
        <h2 id="cost-title">Prices, fees and break-even</h2>
        ${costTable(card.rows)}
      </section>

      ${trackRecord(card)}

      <details class="panel methods-panel"><summary>Method and sources</summary>
        <p>Market distribution: each range's (bid + ask) / 2, divided by the sum over the ladder. Forecast: reported whole degrees under a normal distribution with NOAA's mean and standard deviation, P(a ≤ round(X) ≤ b) = Φ((b + ½ − μ)/σ) − Φ((a − ½ − μ)/σ). The rounding span scans μ over [mean − ½, mean + ½) and σ over [SD − ½, SD + ½), with σ ≥ 0.5. A market value is “outside rounding” only if it is outside that span widened by half the bid–ask spread. Distance between the two distributions: ½ Σ |market − forecast| = ${pct(h.distance)}.</p>
        <p>Sources: <a href="${esc(card.event.source_url)}" rel="noreferrer">Kalshi market data API</a> · <a href="${esc(card.forecast.source_url)}" rel="noreferrer">NOAA NBM text bulletin</a>. Generated ${esc(card.generated_at_utc)}.</p>
      </details>`;
  }

  function showCard(root) {
    loadCard().then((card) => { root.innerHTML = cardHtml(card); }).catch((error) => {
      root.innerHTML = `<section class="state-panel" role="alert"><h2>Reading card unavailable</h2><p>${esc(error.message)}</p><p>Build it with <code>python3 -m weather.explainer.build_card</code> from the repository root.</p></section>`;
    });
  }

  function mountWeatherControls() {
    const root = document.querySelector("#weather-body");
    const switcher = document.querySelector(".weather-views");
    if (!root || !switcher) return;
    const show = (view) => {
      switcher.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.weatherView === view)));
      root.onclick = null; root.onchange = null;
      if (view === "card") showCard(root);
      else if (global.WeatherLeague) global.WeatherLeague.render(root);
    };
    switcher.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-weather-view]");
      if (button) show(button.dataset.weatherView);
    });
    show("league");
  }

  global.weatherPage = weatherPage;
  global.mountWeatherControls = mountWeatherControls;
})(window);
