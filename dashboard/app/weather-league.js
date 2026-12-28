(function attachWeatherLeague(global) {
  // Which weather markets can a reader trust? Verdict tiles filter everything,
  // the map and scoreboard show every market, and picking one explains it.
  const MARKET = "#d868d8";
  const MODEL = "#3d9be9";
  const LINK_MIN = 0.3;
  const FAMILIES = { temperature: ["high", "low"], rain: ["rain_day", "rain_month"] };
  let leaguePromise;
  const state = { family: "temperature", lead: null, variable: "all", level: null, sort: "trust", desc: true, selected: null, corr: "gap" };

  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const num = (v) => (v === null || v === undefined || v === "" || !Number.isFinite(Number(v)) ? null : Number(v));
  const fx = (v, d = 3) => (num(v) === null ? "—" : Number(v).toFixed(d));
  const pct = (v, d = 0) => (num(v) === null ? "—" : `${(v * 100).toFixed(d)}%`);
  const signed = (v, d = 1, unit = "") => (num(v) === null ? "—" : `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(d)}${unit}`);
  const leadNames = { day_before_noon: "Noon, day before", morning_of: "8 a.m. on the day", evening_before: "8 p.m., evening before", month_day_1: "1st of the month", month_day_15: "15th of the month", month_last_week: "Last week of month" };
  const variableShort = { high: "High", low: "Low", rain_day: "Rain", rain_month: "Rain (month)", snow_month: "Snow (month)", snow_day: "Snow" };
  const letters = { high: "H", low: "L", rain_day: "R", rain_month: "R", snow_month: "S", snow_day: "S" };
  const LEVELS = {
    trust: { name: "Trust the price", color: "#5de0ca", order: 0 },
    care: { name: "Be careful", color: "#ffca72", order: 1 },
    avoid: { name: "Use NOAA instead", color: "#ff958a", order: 2 },
    unsure: { name: "Can't tell yet", color: "#8fa3bb", order: 3 },
  };
  const REASONS = {
    misses_noaa: "Misses what NOAA knows", too_extreme: "Too sure of itself", too_timid: "Too cautious", wide_spread: "Costly to trade",
    unproven: "Skill unproven", few_dates: "Too little history", no_noaa: "No NOAA comparison",
  };
  const place = (m) => m.city.replace(/ \(.*\)$/, "");
  const levelOf = (m) => LEVELS[m.verdict.level] || LEVELS.unsure;

  function load() {
    if (!leaguePromise) {
      leaguePromise = fetch("./weather-league.json").then((r) => {
        if (!r.ok) throw new Error(`League file request failed (${r.status}).`);
        return r.json();
      }).then(async (data) => {
        data.deep = await global.WeatherDeep.load();
        if (data.schema !== "weather-league/1" || !data.markets.every((m) => m.verdict)) throw new Error("League file is out of date.");
        return data;
      });
    }
    return leaguePromise;
  }

  // Every market appears once: at the chosen decision time, or its own closest
  // later one (lows use the evening before, not 8 a.m. on the day).
  const LATE = ["morning_of", "evening_before"];
  function atLead(data, lead) {
    const wanted = LATE.includes(lead) ? LATE : [lead];
    return data.markets.filter((m) => wanted.includes(m.lead) && FAMILIES[state.family].includes(m.variable));
  }
  const inType = (data) => atLead(data, state.lead || data.primary_lead).filter((m) => state.variable === "all" || m.variable === state.variable);
  const rowsFor = (data) => inType(data).filter((m) => !state.level || m.verdict.level === state.level);
  const ranked = (rows) => rows.slice().sort((a, b) => levelOf(a).order - levelOf(b).order || (num(b.bss_vs_model) ?? -9) - (num(a.bss_vs_model) ?? -9));
  function selectedKey(data) {
    const rows = rowsFor(data);
    return rows.some((m) => m.key === state.selected) ? state.selected : ranked(rows)[0]?.key;
  }

  // Verdicts carry a shape as well as a color.
  function shape(level, x, y, r) {
    const c = (LEVELS[level] || LEVELS.unsure).color;
    const ring = 'stroke="#10223c" stroke-width="2"';
    if (level === "avoid") return `<rect x="${x - r}" y="${y - r}" width="${2 * r}" height="${2 * r}" rx="3" fill="${c}" ${ring}/>`;
    if (level === "care") return `<path d="M${x},${y - r * 1.3}L${x + r * 1.3},${y}L${x},${y + r * 1.3}L${x - r * 1.3},${y}Z" fill="${c}" ${ring}/>`;
    return `<circle cx="${x}" cy="${y}" r="${r * 1.1}" fill="${c}" ${ring}/>`;
  }
  const icon = (level, size = 16) => `<svg class="wx-icon" width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true">${shape(level, 12, 12, 8.5)}</svg>`;
  const tip = (m) => `${m.city} · ${variableShort[m.variable] || m.variable}|${levelOf(m).name}|${num(m.bss_vs_model) === null ? "No NOAA comparison" : `${Math.abs(m.bss_vs_model * 100).toFixed(1)}% ${m.bss_vs_model >= 0 ? "less" : "more"} error than NOAA`}`;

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
    const body = rows.map((m) => `<tr class="${selectedKey(data) === m.key ? "weather-selected-row" : ""}">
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


  function verdictTiles(data) {
    const all = inType(data);
    const tiles = Object.entries(LEVELS).map(([level, L]) => {
      const n = all.filter((m) => m.verdict.level === level).length;
      if (!n && level !== state.level) return "";
      return `<button type="button" class="wx-tile" data-level="${level}" data-fid="level-${level}" aria-pressed="${state.level === level}">${icon(level, 30)}<strong>${n}</strong><span>${L.name}</span></button>`;
    }).join("");
    return `<div class="wx-tiles" role="group" aria-label="Filter by verdict">${tiles}</div>`;
  }

  function toolbar(data) {
    const lead = state.lead || data.primary_lead;
    const leads = data.leads.filter((l) => l !== "evening_before" || !data.leads.includes("morning_of"));
    const leadText = (l) => (l === "morning_of" && data.leads.includes("evening_before") ? "Just before" : l === "day_before_noon" ? "Day before" : leadNames[l] || l);
    const own = [...new Set(data.markets.map((m) => m.variable))].filter((v) => FAMILIES[state.family].includes(v));
    const variables = own.length > 1 ? ["all", ...own] : [];
    const seg = (name, items) => `<div class="wx-seg" role="group" aria-label="${name}">${items.join("")}</div>`;
    return `<div class="wx-toolbar">
      ${!variables.length ? "<span></span>" : seg("Contract type", variables.map((v) => `<button type="button" data-variable="${esc(v)}" data-fid="var-${esc(v)}" aria-pressed="${v === state.variable}">${v === "all" ? "All" : esc(variableShort[v] || v)}</button>`))}
      ${seg("When the price is read", leads.map((l) => `<button type="button" data-lead="${esc(l)}" data-fid="lead-${esc(l)}" aria-pressed="${l === lead}" title="${l === "morning_of" ? "8 a.m. on the day; lows at 8 p.m. the evening before" : esc(leadNames[l] || l)}">${esc(leadText(l))}</button>`))}
    </div>`;
  }

  // ---------------------------------------------------------------- map
  function clusters(rows) {
    const list = [];
    rows.forEach((m) => {
      if (!m.lonlat) return;
      const [x, y] = global.USMap.project(...m.lonlat);
      let c = list.find((k) => Math.hypot(k.ax - x, k.ay - y) < 14);
      if (!c) { c = { ax: x, ay: y, x, y, name: place(m), items: [] }; list.push(c); }
      c.items.push(m);
    });
    list.forEach((c) => { c.name = [...new Set(c.items.map(place))].join(" · "); c.w = Math.max(c.items.length * 32, c.name.length * 8.5) + 6; c.h = 56; });
    // Push overlapping groups apart; a leader line keeps the true location.
    for (let step = 0; step < 200; step += 1) {
      let moved = false;
      for (let i = 0; i < list.length; i += 1) for (let j = i + 1; j < list.length; j += 1) {
        const a = list[i]; const b = list[j];
        const ox = (a.w + b.w) / 2 - Math.abs(a.x - b.x); const oy = (a.h + b.h) / 2 - Math.abs(a.y - b.y);
        if (ox > 0 && oy > 0) {
          moved = true;
          if (oy <= ox) { const d = (a.y <= b.y ? -1 : 1) * (oy / 2 + 0.5); a.y += d; b.y -= d; } else { const d = (a.x <= b.x ? -1 : 1) * (ox / 2 + 0.5); a.x += d; b.x -= d; }
        }
      }
      list.forEach((c) => { c.x = Math.min(955 - c.w / 2, Math.max(5 + c.w / 2, c.x)); c.y = Math.min(562, Math.max(24, c.y)); });
      if (!moved) break;
    }
    return list;
  }

  function map(data) {
    const shown = new Set(rowsFor(data).map((m) => m.key));
    const list = clusters(inType(data));
    const pos = {};
    const picked = selectedKey(data);
    const groups = list.map((c) => {
      const n = c.items.length;
      const dots = c.items.map((m, i) => {
        const x = c.x + (i - (n - 1) / 2) * 32; const y = c.y;
        pos[m.key] = [x, y];
        const on = shown.has(m.key);
        return `<g class="wx-dot ${on ? "" : "wx-dim"}" ${on ? `role="button" tabindex="0" data-key="${esc(m.key)}" data-fid="map-${esc(m.key)}" aria-label="${esc(tip(m).replaceAll("|", ", "))}" data-tip="${esc(tip(m))}"` : ""}>
          <circle cx="${x}" cy="${y}" r="18" fill="${m.key === picked ? "#edf4ff" : "transparent"}"/>${shape(m.verdict.level, x, y, 12)}
          <text x="${x}" y="${y + 5}" text-anchor="middle" class="wx-letter">${letters[m.variable] || "?"}</text></g>`;
      }).join("");
      const far = Math.hypot(c.x - c.ax, c.y - c.ay) > 12;
      return `${far ? `<line x1="${c.ax}" y1="${c.ay}" x2="${c.x}" y2="${c.y}" class="wx-leader"/><circle cx="${c.ax}" cy="${c.ay}" r="3" fill="#8fa3bb"/>` : ""}${dots}<text x="${c.x}" y="${c.y + 33}" text-anchor="middle" class="wx-city">${esc(c.name)}</text>`;
    }).join("");
    const lead = state.lead || data.primary_lead;
    const seen = new Set();
    const links = lead !== data.correlations.lead ? [] : data.correlations.gap.top_pairs.filter((p) => {
      const pair = [p.a, p.b].map((k) => k.split(":")[2]).sort().join();
      if (p.r < LINK_MIN || !shown.has(p.a) || !shown.has(p.b) || seen.has(pair) || p.a.split(":")[2] === p.b.split(":")[2]) return false;
      seen.add(pair);
      return true;
    });
    const arcs = links.map((p) => {
      const [x1, y1] = pos[p.a] || []; const [x2, y2] = pos[p.b] || [];
      if (x1 === undefined || x2 === undefined) return "";
      const d = `M${x1},${y1}Q${Math.min(945, Math.max(x1, x2) + 110)},${(y1 + y2) / 2} ${x2},${y2}`;
      return `<g data-tip="Same mistakes|These two markets lean away from NOAA on the same days|Correlation ${p.r.toFixed(2)}"><path d="${d}" class="wx-link-hit"/><path d="${d}" class="wx-link"/></g>`;
    }).join("");
    const used = [...new Set(inType(data).map((m) => m.variable))];
    const missing = inType(data).filter((m) => !m.lonlat).length;
    return `<section class="panel wx-map-panel" aria-label="Trust map"><div class="wx-map-scroll"><svg class="wx-chart" viewBox="0 0 960 585" role="group" aria-label="Map of weather markets, marked by verdict">
      <path d="${global.USMap.path}" class="wx-land"/>${arcs}${groups}</svg></div>
      <p class="wx-key">${used.map((v) => `<span><b>${letters[v] || "?"}</b> ${esc(variableShort[v] || v)}</span>`).join("")}${links.length ? '<span><i class="wx-key-link"></i>Make the same mistakes</span>' : ""}${missing ? `<span>${missing} not on the map</span>` : ""}</p></section>`;
  }

  // ---------------------------------------------------------------- one market
  function calibrationSvg(m, size, mini) {
    const pad = mini ? 6 : 38; const inner = size - pad - (mini ? 6 : 20); const top = mini ? 6 : 12;
    const bins = m.reliability_table.filter((b) => b.n >= 5);
    // Range markets rarely price above 50%, so zoom in when nothing is up there.
    const max = bins.every((b) => b.mean_price <= 0.48 && b.frequency <= 0.48) ? 0.5 : 1;
    const x = (v) => pad + (Math.min(v, max) / max) * inner; const y = (v) => top + (1 - Math.min(v, max) / max) * inner;
    const path = bins.map((b, i) => `${i ? "L" : "M"}${x(b.mean_price).toFixed(1)},${y(b.frequency).toFixed(1)}`).join("");
    const whisk = mini ? "" : bins.map((b) => `<line x1="${x(b.mean_price)}" x2="${x(b.mean_price)}" y1="${y(b.ci_low)}" y2="${y(b.ci_high)}" stroke="${MARKET}" stroke-width="1.5" opacity=".55"/>`).join("");
    const dots = bins.map((b) => `<g ${mini ? "" : `data-tip="Price said ${pct(b.mean_price)}|It happened ${pct(b.frequency)}|${b.n} prices"`}><circle cx="${x(b.mean_price)}" cy="${y(b.frequency)}" r="${mini ? 3 : 14}" fill="${mini ? MARKET : "transparent"}"/>${mini ? "" : `<circle cx="${x(b.mean_price)}" cy="${y(b.frequency)}" r="5" fill="${MARKET}" stroke="#10223c" stroke-width="2"/>`}</g>`).join("");
    const labels = mini ? "" : `${[0, max / 2, max].map((t) => `<text x="${x(t)}" y="${top + inner + 20}" text-anchor="middle" class="wx-tick">${t * 100}%</text><text x="${pad - 7}" y="${y(t) + 4}" text-anchor="end" class="wx-tick">${t * 100}%</text>`).join("")}`;
    return `<svg class="wx-chart" viewBox="0 0 ${size} ${size + (mini ? 0 : 2)}" ${mini ? 'aria-hidden="true"' : `role="img" aria-label="How often ${esc(m.city)} prices came true"`}><rect x="${x(0)}" y="${y(1)}" width="${inner}" height="${inner}" class="wx-frame"/><line x1="${x(0)}" y1="${y(0)}" x2="${x(1)}" y2="${y(1)}" class="wx-ideal"/>${whisk}<path d="${path}" fill="none" stroke="${MARKET}" stroke-width="2"/>${dots}${labels}</svg>`;
  }

  function sentence(m) {
    const gap = Math.abs((m.bss_vs_model || 0) * 100).toFixed(0);
    const level = m.verdict.level;
    if (level === "avoid") return `Prices here had ${gap}% more error than NOAA's free forecast.`;
    if (level === "unsure") return m.verdict.reasons.includes("few_dates") ? "Not enough days of history to judge." : "There is no NOAA forecast to compare with.";
    if (level === "care") return "Not clearly worse than NOAA, but there is a problem to know about.";
    if (m.bss_ci[0] > 0) return `Prices here beat NOAA's free forecast, with ${Number(gap) || "under 1"}% less error.`;
    return "Prices here were as good as NOAA's forecast, with no fault found.";
  }

  function headToHead(data, m) {
    const order = Object.keys(leadNames);
    const times = data.markets.filter((r) => r.key === m.key && num(r.brier_model) !== null).sort((a, b) => order.indexOf(a.lead === "evening_before" ? "morning_of" : a.lead) - order.indexOf(b.lead === "evening_before" ? "morning_of" : b.lead));
    if (!times.length) return "";
    const max = Math.max(...times.flatMap((t) => [t.brier_market_paired, t.brier_model]));
    const bar = (label, v, color) => `<div class="wx-bar-row" data-tip="${label}|Error score ${v.toFixed(3)}|Lower is better"><span>${label}</span><i style="width:${(68 * v) / max}%;background:${color}"></i><b>${v.toFixed(3)}</b></div>`;
    return `<h4>Error <small>shorter is better</small></h4>${times.map((t) => `<p class="wx-when">${esc(leadNames[t.lead] || t.lead)}</p>${bar("Market", t.brier_market_paired, MARKET)}${bar("NOAA", t.brier_model, MODEL)}`).join("")}`;
  }

  function detail(data) {
    const key = selectedKey(data);
    const m = rowsFor(data).find((r) => r.key === key);
    if (!m) return `<section class="panel wx-detail"><p>No market matches these filters.</p></section>`;
    const chips = m.verdict.reasons.map((r) => `<span class="wx-chip">${esc(REASONS[r] || r)}</span>`).join("");
    return `<section class="panel wx-detail" aria-labelledby="league-detail-title">
      <h2 id="league-detail-title">${esc(m.city)}<small>${esc(m.variable_label)}</small></h2>
      <p class="wx-verdict">${icon(m.verdict.level, 22)}<strong>${levelOf(m).name}</strong></p>
      <p class="wx-sentence">${esc(sentence(m))}</p>${chips ? `<p class="wx-chips">${chips}</p>` : ""}
      <h4>Did prices come true?</h4>
      <div class="wx-calib"><span class="wx-ylab">It happened</span>${calibrationSvg(m, 250, false)}<span class="wx-xlab">Price said</span></div>
      <p class="wx-hint">On the dashed line = honest prices</p>
      ${headToHead(data, m)}</section>`;
  }

  // ---------------------------------------------------------------- scoreboard
  function scoreboard(data) {
    const rows = ranked(rowsFor(data));
    if (!rows.length) return "";
    const vals = rows.flatMap((m) => [m.bss_vs_model, ...(m.bss_ci || [])]).map(num).filter((v) => v !== null);
    const span = Math.max(0.1, ...vals.map(Math.abs)) * 1.05;
    const x = (v) => 50 + (v / span) * 50;
    const picked = selectedKey(data);
    const mark = (state3, text) => `<span class="wx-mark wx-mark-${state3}" data-tip="${esc(text)}"><b aria-hidden="true">${{ ok: "✓", warn: "!", bad: "✕", none: "–" }[state3]}</b><span class="wx-sr">${esc(text.replaceAll("|", ", "))}</span></span>`;
    const body = rows.map((m) => {
      const r = m.verdict.reasons; const L = levelOf(m);
      const ci = m.bss_ci && num(m.bss_ci[0]) !== null ? m.bss_ci : null;
      const v = num(m.bss_vs_model);
      const skill = v === null ? '<span class="wx-hint">no NOAA forecast</span>' : `<span class="wx-skill" data-tip="${esc(`${signed(v * 100, 1, "%")} vs NOAA${ci ? `|95% range ${signed(ci[0] * 100, 1, "%")} to ${signed(ci[1] * 100, 1, "%")}` : ""}|${m.events} events`)}"><i class="wx-zero"></i><i class="wx-fill" style="left:${Math.min(50, x(v))}%;width:${Math.abs(x(v) - 50)}%;background:${L.color}"></i>${ci ? `<i class="wx-ci" style="left:${x(ci[0])}%;width:${x(ci[1]) - x(ci[0])}%"></i>` : ""}</span>`;
      return `<tr class="${m.key === picked ? "wx-picked" : ""}" data-key="${esc(m.key)}"><th scope="row"><button type="button" class="wx-name" data-key="${esc(m.key)}" data-fid="row-${esc(m.key)}">${icon(m.verdict.level, 20)}<span class="wx-sr">${L.name}: </span><span>${esc(m.city)}<small>${esc(variableShort[m.variable] || m.variable)}</small></span></button></th>
        <td>${skill}</td><td class="wx-mini">${calibrationSvg(m, 64, true)}</td>
        <td>${mark(m.overconfident ? "bad" : m.underconfident ? "warn" : num(m.calibration_slope) === null ? "none" : "ok", m.overconfident ? "Too sure of itself|Long shots win more often than priced" : m.underconfident ? "Too cautious|Favorites win more often than priced" : num(m.calibration_slope) === null ? "Not tested" : "No fault found|Prices match how often things happened")}</td>
        <td>${mark(num(m.bss_vs_model) === null ? "none" : m.fails_with_model ? "bad" : "ok", num(m.bss_vs_model) === null ? "Not tested" : m.fails_with_model ? "Misses what NOAA knows|The free forecast still adds information" : "No fault found|NOAA adds nothing significant to the price")}</td>
        <td>${mark(r.includes("wide_spread") ? "bad" : m.median_spread >= 0.03 ? "warn" : "ok", `Typical gap between buy and sell: ${(m.median_spread * 100).toFixed(0)}¢`)}</td></tr>`;
    }).join("");
    return `<section class="panel" aria-labelledby="league-title"><h2 id="league-title">Every market, best to worst</h2>
      <div class="table-scroll wx-board-scroll"><table class="wx-board"><thead><tr><th scope="col">Market</th><th scope="col" class="wx-axis"><span>◀ NOAA better</span><span>Market better ▶</span></th><th scope="col">Prices vs reality</th><th scope="col">Honest odds</th><th scope="col">Uses NOAA</th><th scope="col">Cheap to trade</th></tr></thead><tbody>${body}</tbody></table></div>
      <p class="wx-hint">Bar = error compared with NOAA, scale ±${(span * 100).toFixed(0)}%. Thin line = 95% range; if it crosses the center, there is no clear winner.</p></section>`;
  }

  function heatmap(data) {
    const full = data.correlations[state.corr];
    const mine = (k) => FAMILIES[state.family].includes(k.split(":")[1]);
    const lon = Object.fromEntries(data.markets.map((m) => [m.key, m.lonlat ? m.lonlat[0] : 0]));
    const order = (full?.keys || []).map((k, i) => i).filter((i) => mine(full.keys[i])).sort((i, j) => lon[full.keys[i]] - lon[full.keys[j]]);
    const block = full && { keys: order.map((i) => full.keys[i]), matrix: order.map((i) => order.map((j) => full.matrix[i][j])), top_pairs: full.top_pairs.filter((p) => mine(p.a) && mine(p.b)) };
    if (!block || !block.keys.length) return "";
    const lead = data.correlations.lead;
    const labels = block.keys.map((k) => { const m = data.markets.find((r) => r.key === k && r.lead === lead) || data.markets.find((r) => r.key === k); return m ? `${m.city} · ${variableShort[m.variable] || m.variable}` : k; });
    const n = labels.length; const cell = Math.max(14, Math.min(44, 560 / n)); const left = 250; const top = 20;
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
    return `<div><h3>${esc(leadNames[lead] || lead)}</h3>
      <div class="weather-window-presets" role="group" aria-label="Correlation measure"><button type="button" data-corr="gap" aria-pressed="${state.corr === "gap"}">Disagreement with NOAA</button><button type="button" data-corr="market_error" aria-pressed="${state.corr === "market_error"}">Miss vs outcome</button></div>
      <p>${esc(explain)}</p>
      <div class="league-heatmap-wrap"><svg class="data-chart league-heatmap" viewBox="0 0 ${size} ${top + n * cell + 10}" role="img" aria-label="Correlation matrix">${rowLabels}${cells}</svg>
      <div><h3>Strongest pairs</h3><ol class="league-pairs">${pairs || "<li>Not enough shared dates.</li>"}</ol><p class="table-note">Orange = errors move together, blue = opposite. Pairs need 20+ shared dates.</p></div></div></div>`;
  }

  function page(data) {
    const synthetic = data.data_status !== "real_internal";
    const more = (id, title, html) => `<details class="panel wx-more" data-more="${id}"><summary>${title}</summary>${html}</details>`;
    return `
      <p class="wx-banner ${synthetic ? "wx-banner-synthetic" : ""}" role="note"><strong>${synthetic ? "Test data, not real markets." : "Internal review only."}</strong> ${synthetic ? "Every price here is invented, with planted faults, to check that the method finds them." : esc(data.data_notice)}</p>
      ${toolbar(data)}
      <div class="wx-stage"><div class="wx-left">${verdictTiles(data)}${map(data)}</div>${detail(data)}</div>
      ${scoreboard(data)}
      ${global.WeatherDeep.panels(state.family, data, state.variable)}
      ${more("numbers", "All the numbers", leagueTable(data))}
      ${more("mistakes", "Which markets make the same mistakes", heatmap(data))}
      <details class="panel methods-panel wx-more" data-more="method"><summary>How this is calculated</summary>
        <p><strong>Prices.</strong> YES midpoint at each decision time, from the last hourly candle that closed at or before it (no look-ahead). <strong>NOAA.</strong> The National Blend of Models station bulletin published (cycle + 1.5 h) before the decision time, at the station named in each contract's own rules. Temperature: P(a ≤ round(X) ≤ b) under N(mean, SD); rain: percentile interpolation with exact bounds.</p>
        <p><strong>Skill.</strong> BSS = 1 − Brier(market)/Brier(NOAA) on the same contracts, 95% interval from ${data.method.bootstrap_reps} bootstrap resamples of whole dates. <strong>Uses NOAA?</strong> logit P(y=1) = α + β₁·logit p + β₂·logit f with date-clustered errors; β₂ > 0 flagged at a ${data.method.fdr_q * 100}% Benjamini–Hochberg false-discovery rate across markets. <strong>Calibration slope</strong> from logit P(y=1) = a + b·logit p. <strong>Information</strong> = gain in log-likelihood per contract from adding the price to NOAA.</p>
        <p><strong>Paper rule.</strong> Buy YES if NOAA − (ask + fee) > ${data.method.paper_margin * 100} pts, buy NO if (1 − NOAA) − (NO ask + fee) > ${data.method.paper_margin * 100} pts; Kalshi general taker fee; fills at the quoted ask with no size limit. It tests whether a gap survives costs, not a strategy to run.</p>
        <p><strong>Verdict.</strong> Use NOAA instead: the whole 95% skill interval is below zero and the gap is at least 2%. Be careful: a test found a fault, or the data cannot rule out being 5%+ worse than NOAA. Can't tell yet: under 60 dates or no NOAA comparison. Trust: none of these.</p>
        <p><strong>Trust score</strong> = 100 × (0.35 calibration + 0.35 skill + 0.15 liquidity + 0.15 evidence); a blend shown only in the full table; the verdict above does not use it. Generated ${esc(data.generated_at_utc)}.</p>
      </details>`;
  }

  function mountTooltip(root) {
    let box = document.querySelector(".wx-tip");
    if (!box) { box = document.createElement("div"); box.className = "wx-tip"; box.hidden = true; document.body.append(box); }
    const show = (target, cx, cy) => {
      const [head, ...rest] = target.dataset.tip.split("|");
      box.innerHTML = `<strong>${esc(head)}</strong>${rest.map((t) => `<span>${esc(t)}</span>`).join("")}`;
      box.hidden = false;
      const r = box.getBoundingClientRect();
      box.style.left = `${Math.max(8, Math.min(window.innerWidth - r.width - 8, cx + 14))}px`;
      box.style.top = `${cy + r.height + 22 > window.innerHeight ? cy - r.height - 12 : cy + 16}px`;
    };
    root.onpointermove = (e) => { const t = e.target.closest("[data-tip]"); if (t) show(t, e.clientX, e.clientY); else box.hidden = true; };
    root.onpointerleave = () => { box.hidden = true; };
    root.onfocusin = null;
    window.addEventListener("hashchange", () => { box.hidden = true; }, { once: true });
  }

  function render(root, family = "temperature") {
    if (family !== state.family) Object.assign(state, { family, variable: "all", level: null, selected: null });
    load().then((data) => {
      const draw = () => {
        const fid = root.contains(document.activeElement) ? document.activeElement.dataset.fid : null;
        const open = [...root.querySelectorAll("details[data-more][open]")].map((d) => d.dataset.more);
        const scroll = root.querySelector(".wx-map-scroll")?.scrollLeft || 0;
        root.innerHTML = page(data);
        open.forEach((id) => root.querySelector(`details[data-more="${id}"]`)?.setAttribute("open", ""));
        root.querySelector(".wx-map-scroll").scrollLeft = scroll;
        if (fid) root.querySelector(`[data-fid="${CSS.escape(fid)}"]`)?.focus({ preventScroll: true });
      };
      draw();
      mountTooltip(root);
      const act = (event) => {
        const t = event.target.closest("[data-level],[data-variable],[data-lead],[data-sort],[data-corr],[data-key]");
        if (!t || !root.contains(t)) return false;
        const d = t.dataset;
        if (d.level) state.level = state.level === d.level ? null : d.level;
        else if (d.variable) { state.variable = d.variable; state.level = null; } else if (d.lead) { state.lead = d.lead; state.level = null; } else if (d.sort) { state.desc = state.sort === d.sort ? !state.desc : true; state.sort = d.sort; } else if (d.corr) state.corr = d.corr;
        else state.selected = d.key;
        draw();
        if (d.key && !t.closest("svg")) {
          const panel = root.querySelector(".wx-detail"); const box = panel.getBoundingClientRect();
          if (box.bottom < 120 || box.top > window.innerHeight - 120) root.querySelector(".wx-stage").scrollIntoView({ behavior: "smooth", block: "start" });
        }
        return true;
      };
      root.onclick = act;
      root.onkeydown = (event) => { if ((event.key === "Enter" || event.key === " ") && event.target.closest("g[data-key]")) { event.preventDefault(); act(event); } };
    }).catch((error) => {
      root.innerHTML = `<section class="state-panel" role="alert"><h2>League table unavailable</h2><p>${esc(error.message)}</p><p>Build it with <code>python3 -m weather.explainer.trust</code>.</p></section>`;
    });
  }

  global.WeatherLeague = Object.freeze({ render, tooltips: mountTooltip });
})(window);
