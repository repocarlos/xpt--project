(function attachWeatherLeague(global) {
  // League table of weather markets: which ones can a retail reader trust,
  // which ones ignore NOAA's free forecast, and whose errors move together.
  const MARKET = "#ff9652";
  const MODEL = "#4bbcff";
  let leaguePromise;
  const state = { lead: null, variable: "all", sort: "trust", desc: true, selected: null, corr: "gap" };

  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const num = (v) => (v === null || v === undefined || v === "" || !Number.isFinite(Number(v)) ? null : Number(v));
  const fx = (v, d = 3) => (num(v) === null ? "—" : Number(v).toFixed(d));
  const pct = (v, d = 0) => (num(v) === null ? "—" : `${(v * 100).toFixed(d)}%`);
  const signed = (v, d = 1, unit = "") => (num(v) === null ? "—" : `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(d)}${unit}`);
  const leadNames = { day_before_noon: "Noon, day before", morning_of: "8 a.m. on the day", evening_before: "8 p.m., evening before", month_day_1: "1st of the month", month_day_15: "15th of the month", month_last_week: "Last week of month" };
  const variableShort = { high: "High", low: "Low", rain_day: "Rain (day)", rain_month: "Rain (month)", snow_month: "Snow (month)" };

  function load() {
    if (!leaguePromise) {
      leaguePromise = fetch("./weather-league.json").then((r) => {
        if (!r.ok) throw new Error(`League file request failed (${r.status}).`);
        return r.json();
      }).then((data) => {
        if (data.schema !== "weather-league/1") throw new Error("League file has an unexpected format.");
        return data;
      });
    }
    return leaguePromise;
  }

  function rowsFor(data) {
    const lead = state.lead || data.primary_lead;
    return data.markets.filter((m) => m.lead === lead && (state.variable === "all" || m.variable === state.variable));
  }

  const sorters = {
    trust: (m) => m.trust.score,
    market: (m) => `${m.city} ${m.variable}`,
    events: (m) => m.events,
    brier: (m) => -m.brier,
    bss: (m) => num(m.bss_vs_model) ?? -9,
    ece: (m) => -m.ece,
    info: (m) => num(m.info_market_over_model) ?? -9,
    pnl: (m) => num(m.paper_pnl) ?? -9,
    spread: (m) => -m.median_spread,
  };

  function ciText(ci, scale = 1, d = 2) {
    if (!ci || num(ci[0]) === null) return "";
    return `<small>[${(ci[0] * scale).toFixed(d)}, ${(ci[1] * scale).toFixed(d)}]</small>`;
  }

  function badge(text, kind, title) {
    return `<span class="league-badge league-badge-${kind}" title="${esc(title)}">${esc(text)}</span>`;
  }

  function flags(m) {
    const out = [];
    if (m.fails_with_model) out.push(badge("Ignores NOAA", "bad", "Encompassing test: the free forecast still predicts outcomes after the price (Benjamini–Hochberg 10%)."));
    if (m.overconfident) out.push(badge("Too extreme", "warn", "Calibration slope significantly below 1: prices are more confident than outcomes justify."));
    if (m.underconfident) out.push(badge("Too timid", "warn", "Calibration slope significantly above 1: prices are less confident than outcomes justify."));
    if (m.bss_ci && num(m.bss_ci[0]) !== null && m.bss_ci[0] > 0) out.push(badge("Beats NOAA", "good", "Brier skill vs NOAA above zero with 95% confidence."));
    if (m.median_spread >= 0.05) out.push(badge("Wide spread", "warn", "Median bid–ask spread of 5¢ or more."));
    return out.join(" ");
  }

  function sortedRows(data) {
    return rowsFor(data).slice().sort((a, b) => {
      const ka = sorters[state.sort](a); const kb = sorters[state.sort](b);
      const order = typeof ka === "string" ? ka.localeCompare(kb) : ka - kb;
      return state.desc ? -order : order;
    });
  }

  function leagueTable(data) {
    const rows = sortedRows(data);
    const head = (key, label, title) => `<th scope="col"><button type="button" class="league-sort" data-sort="${key}" title="${esc(title)}" aria-sort="${state.sort === key ? (state.desc ? "descending" : "ascending") : "none"}">${label}${state.sort === key ? (state.desc ? " ▾" : " ▴") : ""}</button></th>`;
    const body = rows.map((m) => `<tr class="${state.selected === m.key ? "weather-selected-row" : ""}">
      <th scope="row"><button type="button" class="league-pick" data-key="${esc(m.key)}">${esc(m.city)}</button><small>${esc(variableShort[m.variable] || m.variable)} · ${esc(m.station)}</small></th>
      <td class="league-trust"><span class="league-grade league-grade-${m.trust.grade}">${m.trust.grade}</span> ${m.trust.score.toFixed(0)}<span class="league-bar"><i style="width:${m.trust.score}%"></i></span></td>
      <td>${m.events}</td>
      <td>${fx(m.brier)}</td>
      <td>${signed(num(m.bss_vs_model) === null ? null : m.bss_vs_model * 100, 1, "%")} ${ciText(m.bss_ci, 100, 1)}</td>
      <td>${pct(m.ece, 1)} <small>slope ${fx(m.calibration_slope, 2)}</small></td>
      <td>${num(m.info_market_over_model) === null ? "—" : (m.info_market_over_model * 1000).toFixed(1)}</td>
      <td>${num(m.paper_pnl) === null ? "—" : `${signed(m.paper_pnl * 100, 1, "¢")} ${ciText(m.paper_pnl_ci, 100, 1)}<small>${m.paper_trades} trades</small>`}</td>
      <td>${(m.median_spread * 100).toFixed(0)}¢</td>
      <td>${flags(m)}</td></tr>`).join("");
    return `<div class="table-scroll"><table class="league-table"><caption>${rows.length} markets · ${esc(leadNames[state.lead || data.primary_lead] || state.lead)} · click a city for detail, a header to sort</caption>
      <thead><tr>${head("market", "Market", "City and contract type")}${head("trust", "Trust", "Summary score: calibration 35%, skill vs NOAA 35%, spread 15%, evidence 15%")}${head("events", "Events", "Resolved events")}${head("brier", "Brier", "Mean squared error of prices; lower is better")}${head("bss", "Skill vs NOAA", "1 − Brier(market)/Brier(NOAA); 95% date-bootstrap interval")}${head("ece", "Calibration error", "Average gap between price and frequency; slope < 1 = too extreme")}${head("info", "Info over NOAA", "Log-likelihood the price adds on top of NOAA, ×1000 per contract")}${head("pnl", "Paper P&L after fees", "Buy when NOAA − (ask + fee) > 5 pts; ¢ per contract")}${head("spread", "Spread", "Median bid–ask")}<th scope="col">Flags</th></tr></thead>
      <tbody>${body}</tbody></table></div>`;
  }

  function reliabilityChart(m) {
    const size = 340; const pad = 52; const inner = size - 2 * pad;
    const x = (v) => pad + v * inner; const y = (v) => size - pad - v * inner;
    const dots = (table, color, dx) => (table || []).map((b) => `<g><title>Price ${pct(b.mean_price)} → happened ${pct(b.frequency)} (n=${b.n})</title>${b.ci_low !== undefined ? `<line x1="${x(b.mean_price) + dx}" x2="${x(b.mean_price) + dx}" y1="${y(b.ci_low)}" y2="${y(b.ci_high)}" stroke="${color}" stroke-width="1.5" opacity=".7"/>` : ""}<circle cx="${x(b.mean_price) + dx}" cy="${y(b.frequency)}" r="${Math.min(8, 2.5 + Math.sqrt(b.n) / 4)}" fill="${color}"/></g>`).join("");
    const ticks = [0, 0.5, 1].map((t) => `<text class="chart-tick" x="${x(t)}" y="${size - pad + 18}" text-anchor="middle">${t * 100}%</text><text class="chart-tick" x="${pad - 8}" y="${y(t) + 4}" text-anchor="end">${t * 100}%</text>`).join("");
    return `<svg class="data-chart" viewBox="0 0 ${size} ${size}" role="img" aria-label="Reliability of ${esc(m.city)} market and NOAA forecast"><rect x="${pad}" y="${pad}" width="${inner}" height="${inner}" fill="none" stroke="var(--line)"/><line x1="${x(0)}" y1="${y(0)}" x2="${x(1)}" y2="${y(1)}" stroke="#8aa0b8" stroke-dasharray="5 5"/>${dots(m.model_table, MODEL, 3)}${dots(m.reliability_table, MARKET, -3)}${ticks}<text class="chart-axis-label" x="${size / 2}" y="${size - 8}" text-anchor="middle">Stated probability</text><text class="chart-axis-label" transform="translate(12 ${size / 2}) rotate(-90)" text-anchor="middle">How often it happened</text></svg>`;
  }

  function detail(data) {
    const lead = state.lead || data.primary_lead;
    const m = data.markets.find((r) => r.key === state.selected && r.lead === lead) || sortedRows(data)[0];
    if (!m) return "";
    const enc = m.encompassing;
    const encText = !enc ? "Not enough paired forecasts to run the test."
      : m.fails_with_model ? `After the price, NOAA's forecast still predicts outcomes (β₂ = ${fx(enc.beta_model, 2)} ± ${fx(1.96 * enc.se_model, 2)}). The market is not fully using free public information.`
      : enc.beta_model < 0 ? `Once the price is known, NOAA adds nothing (β₂ = ${fx(enc.beta_model, 2)}); the price weight is β₁ = ${fx(enc.beta_market, 2)}.`
      : `No significant evidence that NOAA adds information beyond the price (β₂ = ${fx(enc.beta_model, 2)} ± ${fx(1.96 * enc.se_model, 2)}).`;
    return `<section class="panel league-detail" aria-labelledby="league-detail-title">
      <div class="section-heading"><div><p class="eyebrow">Market detail</p><h2 id="league-detail-title">${esc(m.city)} · ${esc(m.variable_label)}</h2></div><span class="scope-tag">Trust ${m.trust.score.toFixed(0)} · grade ${m.trust.grade}</span></div>
      <div class="league-detail-grid">
        <figure>${reliabilityChart(m)}<figcaption class="weather-legend"><span class="weather-legend-item"><i style="--series-color:${MARKET}"></i>Market</span><span class="weather-legend-item"><i style="--series-color:${MODEL}"></i>NOAA NBM</span><span>Dashed line = perfectly calibrated</span></figcaption></figure>
        <div>
          <dl class="data-list">
            <dt>Sample</dt><dd>${m.events} events, ${m.n} prices, ${esc(m.first_date)} to ${esc(m.last_date)}; ${m.dates} distinct dates</dd>
            <dt>Brier</dt><dd>market ${fx(m.brier)}${num(m.brier_model) !== null ? ` · NOAA ${fx(m.brier_model)} on the same ${m.n_model}` : ""}</dd>
            <dt>Decomposition</dt><dd>reliability ${fx(m.reliability, 4)} − resolution ${fx(m.resolution, 4)} + uncertainty ${fx(m.uncertainty, 4)}</dd>
            <dt>Calibration</dt><dd>error ${pct(m.ece, 1)}${num(m.model_ece) !== null ? ` (NOAA ${pct(m.model_ece, 1)})` : ""}, slope ${fx(m.calibration_slope, 2)} ± ${fx(1.96 * (m.calibration_slope_se || 0), 2)}</dd>
            <dt>Uses NOAA?</dt><dd>${esc(encText)}</dd>
            <dt>Information</dt><dd>price adds ${num(m.info_market_over_model) === null ? "—" : (m.info_market_over_model * 1000).toFixed(1)} and NOAA adds ${num(m.info_model_over_market) === null ? "—" : (m.info_model_over_market * 1000).toFixed(1)} (log-likelihood per contract ×1000)</dd>
            <dt>Paper rule</dt><dd>${num(m.paper_pnl) === null ? "no trades" : `${signed(m.paper_pnl * 100, 1, "¢")} per contract after fees over ${m.paper_trades} trades ${ciText(m.paper_pnl_ci, 100, 1)}`}. Assumes fills at the quoted ask; no size limits.</dd>
            <dt>Liquidity</dt><dd>median spread ${(m.median_spread * 100).toFixed(0)}¢, median hourly volume ${fx(m.median_volume, 0)} contracts</dd>
          </dl>
          <p class="table-note">Trust components: calibration ${pct(m.trust.calibration)}, skill ${pct(m.trust.skill)}, liquidity ${pct(m.trust.liquidity)}, evidence ${pct(m.trust.evidence)}.</p>
        </div>
      </div></section>`;
  }

  function forestPlot(data) {
    const rows = rowsFor(data).filter((m) => num(m.bss_vs_model) !== null).sort((a, b) => b.bss_vs_model - a.bss_vs_model);
    if (!rows.length) return "";
    const width = 1000; const rowH = 26; const left = 300; const right = 40; const top = 34;
    const height = top + rows.length * rowH + 40;
    const vals = rows.flatMap((m) => [m.bss_vs_model, ...(m.bss_ci || [])]).filter((v) => num(v) !== null);
    const lo = Math.min(-0.1, ...vals); const hi = Math.max(0.1, ...vals);
    const x = (v) => left + ((v - lo) / (hi - lo)) * (width - left - right);
    const ticks = [lo, lo / 2, 0, hi / 2, hi].map((t) => `<line class="chart-grid" x1="${x(t)}" x2="${x(t)}" y1="${top - 8}" y2="${height - 30}"/><text class="chart-tick" x="${x(t)}" y="${height - 12}" text-anchor="middle">${signed(t * 100, 0, "%")}</text>`).join("");
    const marks = rows.map((m, i) => {
      const yy = top + i * rowH + rowH / 2;
      const color = m.bss_ci && num(m.bss_ci[0]) !== null && m.bss_ci[0] > 0 ? "#5de0ca" : m.bss_ci && num(m.bss_ci[1]) !== null && m.bss_ci[1] < 0 ? "#ff958a" : "#b3c3d8";
      return `<g><title>${esc(m.city)} · ${esc(m.variable_label)}: ${signed(m.bss_vs_model * 100, 1, "%")}</title><text class="chart-tick" x="${left - 12}" y="${yy + 4}" text-anchor="end">${esc(m.city)} · ${esc(variableShort[m.variable] || m.variable)}</text>${m.bss_ci && num(m.bss_ci[0]) !== null ? `<line x1="${x(m.bss_ci[0])}" x2="${x(m.bss_ci[1])}" y1="${yy}" y2="${yy}" stroke="${color}" stroke-width="2.5"/>` : ""}<circle cx="${x(m.bss_vs_model)}" cy="${yy}" r="5.5" fill="${color}"/></g>`;
    }).join("");
    return `<section class="panel" aria-labelledby="forest-title"><p class="eyebrow">Which market is worth more?</p><h2 id="forest-title">Skill against NOAA's free forecast</h2>
      <p>Right of zero, the market's prices predicted outcomes better than NOAA did; left of zero, a reader would have done better ignoring the price and reading NOAA. Bars are 95% intervals from resampling whole dates.</p>
      <svg class="data-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="Brier skill score versus NOAA by market">${ticks}<line x1="${x(0)}" x2="${x(0)}" y1="${top - 8}" y2="${height - 30}" stroke="#8aa0b8" stroke-width="1.5"/>${marks}<text class="chart-axis-label" x="${(left + width - right) / 2}" y="${top - 16}" text-anchor="middle">← NOAA better · market better →</text></svg></section>`;
  }

  function heatmap(data) {
    const block = data.correlations[state.corr];
    if (!block || !block.keys.length) return "";
    const lead = data.correlations.lead;
    const labels = block.keys.map((k) => { const m = data.markets.find((r) => r.key === k && r.lead === lead) || data.markets.find((r) => r.key === k); return m ? `${m.city} · ${variableShort[m.variable] || m.variable}` : k; });
    const n = labels.length; const cell = Math.max(22, Math.min(44, 560 / n)); const left = 250; const top = 20;
    const size = left + n * cell + 20;
    const color = (r) => {
      if (r === null) return "#1b2f4a";
      const a = Math.min(1, Math.abs(r) / 0.6);
      return r >= 0 ? `rgba(255,150,82,${0.12 + 0.88 * a})` : `rgba(75,188,255,${0.12 + 0.88 * a})`;
    };
    const cells = block.matrix.map((row, i) => row.map((r, j) => `<rect x="${left + j * cell}" y="${top + i * cell}" width="${cell - 2}" height="${cell - 2}" rx="3" fill="${i === j ? "#2a4260" : color(r)}"><title>${esc(labels[i])} × ${esc(labels[j])}: ${r === null ? "too few shared dates" : `ρ = ${r.toFixed(2)}`}</title></rect>`).join("")).join("");
    const rowLabels = labels.map((l, i) => `<text class="chart-tick" x="${left - 8}" y="${top + i * cell + cell / 2 + 3}" text-anchor="end">${esc(l)}</text>`).join("");
    const pairs = block.top_pairs.slice(0, 5).map((p) => {
      const a = labels[block.keys.indexOf(p.a)]; const b = labels[block.keys.indexOf(p.b)];
      return `<li>${esc(a)} & ${esc(b)}: ρ = ${p.r.toFixed(2)} <small>(${p.n} dates)</small></li>`;
    }).join("");
    const explain = state.corr === "gap"
      ? "Correlation of each market's daily disagreement with NOAA (market-implied mean minus NOAA's, or price minus NOAA probability). Weather itself cancels out, so a strong correlation means traders lean the same way in both places: a shared habit, not shared weather."
      : "Correlation of each market's daily miss (market-implied mean minus what happened, or price minus outcome). Nearby cities share weather surprises, so some correlation is expected; it also means bets across those cities are less diversified than they look.";
    return `<section class="panel" aria-labelledby="corr-title"><p class="eyebrow">Do markets move together?</p><h2 id="corr-title">Correlated errors · ${esc(leadNames[lead] || lead)}</h2>
      <div class="weather-window-presets" role="group" aria-label="Correlation measure"><button type="button" data-corr="gap" aria-pressed="${state.corr === "gap"}">Disagreement with NOAA</button><button type="button" data-corr="market_error" aria-pressed="${state.corr === "market_error"}">Miss vs outcome</button></div>
      <p>${esc(explain)}</p>
      <div class="league-heatmap-wrap"><svg class="data-chart league-heatmap" viewBox="0 0 ${size} ${top + n * cell + 10}" role="img" aria-label="Correlation matrix">${rowLabels}${cells}</svg>
      <div><h3>Strongest pairs</h3><ol class="league-pairs">${pairs || "<li>Not enough shared dates.</li>"}</ol><p class="table-note">Orange = errors move together, blue = opposite. Pairs need 20+ shared dates.</p></div></div></section>`;
  }

  function cityTable(data) {
    if (!data.cities?.length) return "";
    const rows = data.cities.map((c) => `<tr><th scope="row">${esc(c.city)}<small>${esc(c.station)}</small></th><td>${c.trust.toFixed(0)}</td><td>${signed(num(c.bss_vs_model) === null ? null : c.bss_vs_model * 100, 1, "%")}</td><td>${num(c.info_market_over_model) === null ? "—" : (c.info_market_over_model * 1000).toFixed(1)}</td><td>${c.markets}</td><td>${c.events}</td><td>${(c.median_spread * 100).toFixed(0)}¢</td><td>${fx(c.median_volume, 0)}</td></tr>`).join("");
    return `<section class="panel" aria-labelledby="city-title"><p class="eyebrow">Is New York worth more than Chicago?</p><h2 id="city-title">By settlement station</h2>
      <p>Three different meanings of "worth": <strong>trust</strong> (can a reader take the price at face value), <strong>information</strong> (does the price know more than NOAA), and <strong>tradability</strong> (spread and volume). A thin market can look mispriced and still be useless to act on.</p>
      <div class="table-scroll"><table class="league-table"><caption>Weighted across each station's markets · ${esc(leadNames[data.primary_lead] || data.primary_lead)}</caption><thead><tr><th scope="col">Station</th><th scope="col">Trust</th><th scope="col">Skill vs NOAA</th><th scope="col">Info over NOAA</th><th scope="col">Markets</th><th scope="col">Events</th><th scope="col">Spread</th><th scope="col">Volume</th></tr></thead><tbody>${rows}</tbody></table></div></section>`;
  }

  function controls(data) {
    const variables = ["all", ...new Set(data.markets.map((m) => m.variable))];
    return `<section class="panel league-controls"><label>Decision time<select id="league-lead">${data.leads.map((l) => `<option value="${esc(l)}" ${l === (state.lead || data.primary_lead) ? "selected" : ""}>${esc(leadNames[l] || l)}</option>`).join("")}</select></label>
      <label>Contract type<select id="league-variable">${variables.map((v) => `<option value="${esc(v)}" ${v === state.variable ? "selected" : ""}>${v === "all" ? "All types" : esc(variableShort[v] || v)}</option>`).join("")}</select></label>
      <p class="control-help">${data.n_events.toLocaleString()} resolved events · ${data.n_observations.toLocaleString()} prices. Each market is scored at one decision time; switch to see how trust changes as the event gets closer.</p></section>`;
  }

  function page(data) {
    const synthetic = data.data_status !== "real_internal";
    return `
      <section class="state-panel ${synthetic ? "league-synthetic" : ""}" role="note"><strong>${synthetic ? "Synthetic method check, not real markets." : "Data status."}</strong> ${esc(data.data_notice)}</section>
      <section class="panel league-findings" aria-labelledby="findings-title"><p class="eyebrow">What the data says</p><h2 id="findings-title">Findings</h2><ul>${data.findings.map((f) => `<li>${esc(f)}</li>`).join("")}</ul></section>
      ${controls(data)}
      <section class="panel" aria-labelledby="league-title"><p class="eyebrow">How trustworthy is each market?</p><h2 id="league-title">League table</h2>${leagueTable(data)}</section>
      ${detail(data)}
      ${forestPlot(data)}
      ${cityTable(data)}
      ${heatmap(data)}
      <details class="panel methods-panel"><summary>Method</summary>
        <p><strong>Prices.</strong> YES midpoint at each decision time, from the last hourly candle that closed at or before it (no look-ahead). <strong>NOAA.</strong> The National Blend of Models station bulletin published (cycle + 1.5 h) before the decision time, at the station named in each contract's own rules. Temperature: P(a ≤ round(X) ≤ b) under N(mean, SD); rain: percentile interpolation with exact bounds.</p>
        <p><strong>Skill.</strong> BSS = 1 − Brier(market)/Brier(NOAA) on the same contracts, 95% interval from ${data.method.bootstrap_reps} bootstrap resamples of whole dates. <strong>Uses NOAA?</strong> logit P(y=1) = α + β₁·logit p + β₂·logit f with date-clustered errors; β₂ > 0 flagged at a ${data.method.fdr_q * 100}% Benjamini–Hochberg false-discovery rate across markets. <strong>Calibration slope</strong> from logit P(y=1) = a + b·logit p. <strong>Information</strong> = gain in log-likelihood per contract from adding the price to NOAA.</p>
        <p><strong>Paper rule.</strong> Buy YES if NOAA − (ask + fee) > ${data.method.paper_margin * 100} pts, buy NO if (1 − NOAA) − (NO ask + fee) > ${data.method.paper_margin * 100} pts; Kalshi general taker fee; fills at the quoted ask with no size limit. It tests whether a gap survives costs, not a strategy to run.</p>
        <p><strong>Trust score</strong> = 100 × (0.35 calibration + 0.35 skill + 0.15 liquidity + 0.15 evidence); each component is shown in the market detail. Generated ${esc(data.generated_at_utc)}.</p>
      </details>`;
  }

  function render(root) {
    load().then((data) => {
      const draw = () => { root.innerHTML = page(data); };
      draw();
      root.onclick = (event) => {
        const sort = event.target.closest("button[data-sort]");
        if (sort) { state.desc = state.sort === sort.dataset.sort ? !state.desc : true; state.sort = sort.dataset.sort; draw(); return; }
        const pick = event.target.closest("button[data-key]");
        if (pick) { state.selected = pick.dataset.key; draw(); document.querySelector("#league-detail-title")?.scrollIntoView({ behavior: "smooth", block: "start" }); return; }
        const corr = event.target.closest("button[data-corr]");
        if (corr) { state.corr = corr.dataset.corr; draw(); }
      };
      root.onchange = (event) => {
        if (event.target.id === "league-lead") { state.lead = event.target.value; draw(); }
        if (event.target.id === "league-variable") { state.variable = event.target.value; draw(); }
      };
    }).catch((error) => {
      root.innerHTML = `<section class="state-panel" role="alert"><h2>League table unavailable</h2><p>${esc(error.message)}</p><p>Build it with <code>python3 -m weather.explainer.trust</code>.</p></section>`;
    });
  }

  global.WeatherLeague = Object.freeze({ render });
})(window);
