(function attachWeatherStudy(global) {
  // Weather tab: one "reading card" per event. It answers, in order:
  // what do the market and NOAA expect, is anything left after costs, is it a
  // fair comparison, and has this market been right before.
  const MARKET = "#d868d8";
  const FORECAST = "#3d9be9";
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
      <h1 id="weather-title" class="wx-title">Which weather markets can you trust?</h1>
      <div class="weather-views" role="group" aria-label="Weather views">
        ${[["temperature", "Temperature", "25 cities, every day"], ["rain", "Rain", "18 cities, every day"], ["snow", "Snow", "19 cities, by month"], ["hurricanes", "Hurricanes", "One season"], ["ski", "Ski openings", "26 resorts"], ["card", "One real market", "New York, Oct 28"]].map(([id, name, note], i) => `<button type="button" data-weather-view="${id}" aria-pressed="${!i}"><strong>${name}</strong><small>${note}</small></button>`).join("")}
      </div>
      <div id="weather-body"><section class="state-panel" role="status"><p>Loading…</p></section></div>`;
  }

  function distributionChart(rows) {
    const width = 1000; const height = 330; const left = 20; const right = 20; const top = 34; const bottom = 40;
    const plotH = height - top - bottom; const slot = (width - left - right) / rows.length; const bar = 24;
    const max = Math.max(0.25, ...rows.map((r) => Math.max(r.market_probability, r.forecast_high))) * 1.05;
    const y = (v) => top + (1 - v / max) * plotH;
    const column = (x, v, color) => { const h = Math.max(0, y(0) - y(v)); const r = Math.min(4, h); return `<path d="M${x},${y(0)}v${-(h - r)}q0,${-r} ${r},${-r}h${bar - 2 * r}q${r},0 ${r},${r}v${h - r}z" fill="${color}"/>`; };
    const bars = rows.map((r, i) => {
      const cx = left + slot * (i + 0.5); const fx = cx + 3; const mid = fx + bar / 2;
      const whisk = `<path d="M${mid},${y(r.forecast_high)}V${y(r.forecast_low)}M${mid - 6},${y(r.forecast_high)}h12M${mid - 6},${y(r.forecast_low)}h12" stroke="#d9f1ff" stroke-width="1.5" fill="none" opacity=".8"/>`;
      return `<g data-tip="${esc(r.label)}|Market ${pct(r.market_probability)}|NOAA ${pct(r.forecast_probability)} (could be ${pct(r.forecast_low)}–${pct(r.forecast_high)})"><rect x="${cx - slot / 2}" y="${top - 20}" width="${slot}" height="${plotH + 20}" fill="transparent"/>
        ${column(cx - bar - 3, r.market_probability, MARKET)}${column(fx, r.forecast_probability, FORECAST)}${whisk}
        <text class="wx-value" x="${cx - bar / 2 - 3}" y="${y(r.market_probability) - 7}" text-anchor="middle">${pct(r.market_probability)}</text>
        <text class="wx-city" x="${cx}" y="${height - 12}" text-anchor="middle">${esc(r.label)}</text></g>`;
    }).join("");
    return `<p class="wx-key"><span><i style="background:${MARKET}"></i>Market</span><span><i style="background:${FORECAST}"></i>NOAA</span><span><i class="wx-key-whisk"></i>What NOAA's rounding allows</span></p>
      <div class="wx-map-scroll"><svg class="wx-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="Chance of each temperature range, market versus NOAA"><line x1="${left}" x2="${width - right}" y1="${y(0)}" y2="${y(0)}" class="wx-axisline"/>${bars}</svg></div>`;
  }

  // For each range: NOAA's probability minus the break-even of the cheaper side,
  // with the span that NOAA's rounding allows. Right of zero = a gap after costs.
  function edgeChart(rows) {
    const items = rows.map((r) => {
      const sides = [];
      if (num(r.yes_breakeven) !== null) sides.push({ side: "for", mid: r.forecast_probability - r.yes_breakeven, lo: r.forecast_low - r.yes_breakeven, hi: r.forecast_high - r.yes_breakeven });
      if (num(r.no_breakeven) !== null) sides.push({ side: "against", mid: 1 - r.forecast_probability - r.no_breakeven, lo: 1 - r.forecast_high - r.no_breakeven, hi: 1 - r.forecast_low - r.no_breakeven });
      return { r, best: sides.sort((a, b) => b.mid - a.mid)[0] };
    }).filter((i) => i.best);
    const span = Math.max(0.1, ...items.flatMap(({ best }) => [Math.abs(best.lo), Math.abs(best.hi)])) * 1.05;
    const width = 1000; const rowH = 40; const left = 270; const top = 30; const height = top + items.length * rowH + 6;
    const x = (v) => left + ((v + span) / (2 * span)) * (width - left - 20);
    const body = items.map(({ r, best }, i) => {
      const yy = top + i * rowH + rowH / 2;
      const color = best.lo > 0 ? "#5de0ca" : "#8fa3bb";
      return `<g data-tip="Bet ${best.side} ${esc(r.label)}|After costs: ${signedPts(best.mid)}|NOAA's rounding allows ${signedPts(best.lo)} to ${signedPts(best.hi)}"><rect x="0" y="${yy - rowH / 2}" width="${width}" height="${rowH}" fill="transparent"/><text class="wx-value" x="0" y="${yy + 5}">Bet ${best.side} ${esc(r.label)}</text><line x1="${x(best.lo)}" x2="${x(best.hi)}" y1="${yy}" y2="${yy}" stroke="${color}" stroke-width="4" stroke-linecap="round" opacity=".55"/><circle cx="${x(best.mid)}" cy="${yy}" r="7" fill="${color}" stroke="#10223c" stroke-width="2"/></g>`;
    }).join("");
    return `<div class="wx-map-scroll"><svg class="wx-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="Gap left after trading costs for the better side of each range"><line x1="${x(0)}" x2="${x(0)}" y1="${top - 6}" y2="${height}" class="wx-ideal"/><text class="wx-tick" x="${x(0)}" y="14" text-anchor="middle">Break-even</text><text class="wx-tick" x="${left}" y="14">◀ Loses after costs</text><text class="wx-tick" x="${width - 20}" y="14" text-anchor="end">Gains after costs ▶</text>${body}</svg></div>`;
  }

  function checkList(checks) {
    const icon = { ok: "✓", check: "!", unknown: "?" };
    const word = { ok: "Fine", check: "Look closer", unknown: "Not known" };
    return `<div class="wx-checks">${checks.map((c) => `<details class="wx-check"><summary><span class="wx-mark wx-mark-${{ ok: "ok", check: "warn", unknown: "none" }[c.status] || "none"}"><b aria-hidden="true">${icon[c.status] || "?"}</b></span>${esc(c.title)}<span class="wx-sr"> ${word[c.status] || ""}</span></summary><p>${esc(c.detail)}</p></details>`).join("")}</div>`;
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
      return `<section class="panel wx-empty"><h2>Has this market been right before?</h2><p>No past results collected yet.</p></section>`;
    }
    const leadName = { day_before_noon: "Noon the day before", morning_of: "8 a.m. on the day" };
    return `<section class="panel" aria-labelledby="track-title"><h2 id="track-title">Track record · ${track.n_events} resolved events</h2>
      <p>Points on the dashed line mean prices came true as often as they claimed. Bars are 95% intervals: with few events, wide bars mean “not enough evidence yet”.</p>
      <div class="weather-track-grid">${track.leads.map((lead) => `<figure><figcaption><strong>${esc(leadName[lead.lead] || lead.lead)}</strong> · ${lead.n} prices · Brier ${lead.brier_market.toFixed(3)}${lead.brier_forecast !== null ? ` (NOAA ${lead.brier_forecast.toFixed(3)} on ${lead.n_forecast})` : ""}</figcaption>${reliabilityChart(lead)}${lead.longshot_n ? `<p class="table-note">Ranges priced under 10¢: average price ${pct(lead.longshot_mean_price, 1)}, came true ${pct(lead.longshot_frequency, 1)} of the time (n=${lead.longshot_n}).</p>` : ""}</figure>`).join("")}</div></section>`;
  }

  function cardHtml(card) {
    const h = card.headline;
    const level = { consistent: "ok", mostly_consistent: "warn", different: "bad" }[h.verdict] || "none";
    const words = { consistent: "The market agrees with NOAA", mostly_consistent: "Small differences from NOAA", different: "The market disagrees with NOAA" }[h.verdict] || h.verdict;
    const topNoaa = card.rows.reduce((a, r) => (r.forecast_probability > a.forecast_probability ? r : a));
    const day = new Date(`${card.event.date}T12:00:00Z`).toLocaleDateString("en-US", { month: "long", day: "numeric", timeZone: "UTC" });
    const answer = (who, color, range, p) => `<div class="wx-answer" style="--c:${color}"><span>${who}</span><strong>${esc(range)}</strong><em>${pct(p)} chance</em></div>`;
    const more = (title, html) => `<details class="panel wx-more"><summary>${title}</summary>${html}</details>`;
    return `
      <p class="wx-banner" role="note"><strong>Real prices, internal review only.</strong> Do not publish until Kalshi permission is recorded (GRO-73).</p>
      <section class="panel" aria-labelledby="reading-title">
        <h2 id="reading-title">How hot will ${esc(card.contract.city)} get on ${esc(day)}?</h2>
        <p class="wx-hint">Kalshi · measured at ${esc(card.contract.station_name)} · prices from ${esc(when(card.event.prices_at_utc))}</p>
        <div class="wx-answers">${answer("Market says", MARKET, card.market.most_likely, card.market.most_likely_probability)}${answer("NOAA says", FORECAST, topNoaa.label, topNoaa.forecast_probability)}
          <div class="wx-answer wx-answer-verdict"><span class="wx-mark wx-mark-${level}"><b aria-hidden="true">${{ ok: "✓", warn: "!", bad: "✕", none: "–" }[level]}</b></span><strong>${esc(words)}</strong></div></div>
        ${distributionChart(card.rows)}
      </section>
      <section class="panel" aria-labelledby="cost-title"><h2 id="cost-title">Is there money left after costs?</h2>
        <p class="wx-hint">Dot = NOAA's best guess for the cheaper side. Line = what NOAA's rounding allows. Only a line fully to the right of break-even would count.</p>${edgeChart(card.rows)}</section>
      <section class="panel" aria-labelledby="checks-title"><h2 id="checks-title">Is it a fair comparison?</h2>${checkList(card.checks)}</section>
      ${trackRecord(card)}
      ${more("What exactly is the bet?", `<p><q>${esc(card.event.rules_example)}</q></p><p>${esc(card.contract.day_definition)}.</p><p><strong>Same headline, different bet:</strong> ${esc(card.other_venue.comparison_note)}</p>`)}
      ${more("All the numbers", costTable(card.rows))}
      ${more("How this is calculated", `<p>Market distribution: each range's (bid + ask) / 2, divided by the sum over the ladder. Forecast: reported whole degrees under a normal distribution with NOAA's mean and standard deviation, P(a ≤ round(X) ≤ b) = Φ((b + ½ − μ)/σ) − Φ((a − ½ − μ)/σ). The rounding span scans μ over [mean − ½, mean + ½) and σ over [SD − ½, SD + ½), with σ ≥ 0.5. A market value is “outside rounding” only if it is outside that span widened by half the bid–ask spread. Distance between the two distributions: ½ Σ |market − forecast| = ${pct(h.distance)}.</p>
        <p>Sources: <a href="${esc(card.event.source_url)}" rel="noreferrer">Kalshi market data API</a> · <a href="${esc(card.forecast.source_url)}" rel="noreferrer">NOAA NBM text bulletin</a>. Generated ${esc(card.generated_at_utc)}.</p>`)}`;
  }

  function showCard(root) {
    loadCard().then((card) => { root.innerHTML = cardHtml(card); global.WeatherLeague?.tooltips(root); }).catch((error) => {
      root.innerHTML = `<section class="state-panel" role="alert"><h2>Reading card unavailable</h2><p>${esc(error.message)}</p><p>Build it with <code>python3 -m weather.explainer.build_card</code> from the repository root.</p></section>`;
    });
  }

  function mountWeatherControls() {
    const root = document.querySelector("#weather-body");
    const switcher = document.querySelector(".weather-views");
    if (!root || !switcher) return;
    const show = (view) => {
      switcher.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.weatherView === view)));
      root.onclick = null; root.onkeydown = null;
      if (view === "card") showCard(root);
      else if (view === "temperature" || view === "rain") global.WeatherLeague.render(root, view);
      else global.WeatherDeep.render(root, view);
    };
    switcher.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-weather-view]");
      if (button) show(button.dataset.weatherView);
    });
    show("temperature");
  }

  global.weatherPage = weatherPage;
  global.mountWeatherControls = mountWeatherControls;
})(window);
