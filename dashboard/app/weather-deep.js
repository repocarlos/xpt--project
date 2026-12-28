(function attachWeatherDeep(global) {
  // Two jobs: the "when do they fail" panels under the daily leagues, and the
  // seasonal views (snow, hurricanes, ski openings), where results are too few
  // to judge a single market.
  const MARKET = "#d868d8";
  const NOAA = "#3d9be9";
  const GOOD = [93, 224, 202];
  const BAD = [255, 149, 138];
  const FLAT = [42, 66, 96];
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  let promise;
  let snowCity = null;

  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const plus = (v, d = 0, unit = "") => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(d)}${unit}`;
  const mix = (v, span) => { // -span = NOAA better, 0 = neutral, +span = market better
    const t = Math.min(1, Math.abs(v) / span); const to = v >= 0 ? GOOD : BAD;
    return `rgb(${FLAT.map((c, i) => Math.round(c + (to[i] - c) * t)).join(",")})`;
  };
  const day = (iso, opts = { month: "short", day: "numeric" }) => new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", ...opts });
  const key = (items) => `<p class="wx-key">${items.map(([color, text, cls = ""]) => `<span><i class="${cls}" style="${cls ? "" : `background:${color}`}"></i>${text}</span>`).join("")}</p>`;
  const wide = (svg) => `<div class="wx-map-scroll">${svg}</div>`;

  function load() {
    if (!promise) {
      promise = fetch("./weather-deep.json").then((r) => {
        if (!r.ok) throw new Error(`Analysis file request failed (${r.status}).`);
        return r.json();
      });
    }
    return promise;
  }

  // ------------------------------------------------------------ daily families
  function monthPanel(deep, data, variable) {
    const label = Object.fromEntries(data.markets.map((m) => [m.key, m]));
    const cells = {};
    deep.months.forEach((c) => {
      const m = label[c.key];
      if (!m || (variable !== "all" && m.variable !== variable)) return;
      const row = cells[m.station] ||= { city: m.city, months: {} };
      (row.months[c.month] ||= []).push(c.skill);
    });
    const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
    const rows = Object.values(cells).map((r) => ({ ...r, all: mean(Object.values(r.months).map(mean)) })).sort((a, b) => b.all - a.all);
    if (!rows.length) return "";
    const body = rows.map((r) => `<tr><th scope="row">${esc(r.city)}</th>${MONTHS.map((name, i) => {
      const v = r.months[i + 1] ? mean(r.months[i + 1]) * 100 : null;
      return v === null ? "<td><i></i></td>" : `<td data-tip="${esc(r.city)}, ${name}|${v >= 0 ? "Market" : "NOAA"} better by ${Math.abs(v).toFixed(0)}%"><i style="background:${mix(v, 25)}"></i><span class="wx-sr">${plus(v)}%</span></td>`;
    }).join("")}</tr>`).join("");
    return `<section class="panel wx-wide"><h2>When does each city go wrong?</h2>
      <p class="wx-key"><span>NOAA better</span><span class="wx-ramp" style="background:linear-gradient(90deg,${mix(-25, 25)},${mix(0, 25)},${mix(25, 25)})"></span><span>Market better</span></p>
      <div class="table-scroll"><table class="wx-heat"><thead><tr><td></td>${MONTHS.map((m) => `<th scope="col">${m}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div></section>`;
  }

  function pricePanel(prices) {
    const width = 560; const height = 290; const left = 44; const top = 16; const plotH = 210;
    const gaps = prices.map((p) => ({ ...p, gap: (p.frequency - p.price) * 100, lo: p.gap_ci[0] * 100, hi: p.gap_ci[1] * 100 }));
    const span = Math.max(6, ...gaps.flatMap((g) => [Math.abs(g.gap), Math.abs(g.lo || 0), Math.abs(g.hi || 0)])) * 1.3;
    const y = (v) => top + plotH / 2 - (v / span) * (plotH / 2);
    const slot = (width - left) / gaps.length;
    const bars = gaps.map((g, i) => {
      const cx = left + slot * (i + 0.5); const a = Math.min(y(g.gap), y(0));
      const clear = g.lo !== null && (g.lo > 0 || g.hi < 0);
      const name = g.high >= 1 ? `${g.low * 100}+` : `${Math.round(g.low * 100)}–${Math.round(g.high * 100)}`;
      return `<g data-tip="Priced ${name}¢|Average price ${(g.price * 100).toFixed(1)}¢|Happened ${(g.frequency * 100).toFixed(1)}% of the time|${g.n.toLocaleString()} prices"><rect x="${cx - slot / 2}" y="${top}" width="${slot}" height="${plotH}" fill="transparent"/><rect x="${cx - 12}" y="${a}" width="24" height="${Math.max(1, Math.abs(y(g.gap) - y(0)))}" rx="3" fill="${clear ? MARKET : "#8fa3bb"}"/><line x1="${cx}" x2="${cx}" y1="${y(g.lo)}" y2="${y(g.hi)}" stroke="#edf4ff" stroke-width="1.5"/><text class="wx-value" x="${cx}" y="${g.gap >= 0 ? Math.min(y(g.hi), y(g.gap)) - 7 : Math.max(y(g.lo), y(g.gap)) + 18}" text-anchor="middle">${plus(g.gap, 1)}</text><text class="wx-tick" x="${cx}" y="${top + plotH + 20}" text-anchor="middle">${name}</text></g>`;
    }).join("");
    const t = Math.round(span / 2);
    return `<section class="panel"><h2>Which prices are off?</h2>
      <svg class="wx-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="How far prices were from reality, by price level">${[t, 0, -t].map((v) => `<line x1="${left}" x2="${width}" y1="${y(v)}" y2="${y(v)}" stroke="${v ? "#2a4260" : "#8fa3bb"}"/><text class="wx-tick" x="${left - 6}" y="${y(v) + 4}" text-anchor="end">${plus(v)}¢</text>`).join("")}${bars}<text class="wx-tick" x="${(left + width) / 2}" y="${height - 14}" text-anchor="middle">Price of the bet, in cents</text></svg>
      <p class="wx-hint">Above zero = worth more than its price. Below = overpriced. Gray = could be chance.</p></section>`;
  }

  function surprisePanel(rows) {
    const items = rows.map((r) => ({ name: { ordinary: "Ordinary", unusual: "Unusual", extreme: "Extreme" }[r.day], v: (r.market / r.noaa - 1) * 100, n: r.n }));
    const max = Math.max(5, ...items.map((i) => Math.abs(i.v)));
    return `<section class="panel"><h2>Do extreme days fool the market?</h2>
      <div class="wx-hbars">${items.map((i) => `<div data-tip="${i.name} days|Market error ${plus(i.v, 1, "%")} vs NOAA|${i.n.toLocaleString()} prices"><span>${i.name} days</span><i style="width:${Math.max(1, (Math.abs(i.v) / max) * 55)}%;background:${i.v > 0 ? "#ff958a" : "#5de0ca"}"></i><b>${plus(i.v, 1, "%")}</b></div>`).join("")}</div>
      <p class="wx-hint">Market error compared with NOAA's. Extreme = the 10% of days furthest from normal.</p></section>`;
  }

  function dumbbells(rows, { lo, hi, ticks, aria, left = 190, rowH = 30, width = 1000 }) {
    const top = 26; const height = top + rows.length * rowH + 6;
    const x = (v) => left + ((v - lo) / (hi - lo)) * (width - left - 30);
    return wide(`<svg class="wx-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${aria}">
      ${ticks.map(([v, t]) => `<line x1="${x(v)}" x2="${x(v)}" y1="${top - 6}" y2="${height}" stroke="#2a4260"/><text class="wx-tick" x="${x(v)}" y="13" text-anchor="middle">${t}</text>`).join("")}
      ${rows.map((r, i) => {
        const y = top + i * rowH + rowH / 2; const vals = r.dots.map((d) => d.v);
        return `<g data-tip="${esc(r.tip)}"><rect x="0" y="${y - rowH / 2}" width="${width}" height="${rowH}" fill="transparent"/><text class="wx-value" x="0" y="${y + 5}">${esc(r.name)}</text><line x1="${x(Math.min(...vals))}" x2="${x(Math.max(...vals))}" y1="${y}" y2="${y}" stroke="#56708e" stroke-width="3"/>${r.dots.map((d) => (d.hollow ? `<circle cx="${x(d.v)}" cy="${y}" r="6" fill="#10223c" stroke="${d.color}" stroke-width="2.5"/>` : `<circle cx="${x(d.v)}" cy="${y}" r="7" fill="${d.color}" stroke="#10223c" stroke-width="2"/>`)).join("")}</g>`;
      }).join("")}</svg>`);
  }

  function missesPanel(rows) {
    const all = rows.flatMap((r) => [r.actual, r.market]);
    const lo = Math.floor(Math.min(...all) / 10) * 10; const hi = Math.ceil(Math.max(...all) / 10) * 10;
    const step = hi - lo > 60 ? 20 : 10; const ticks = [];
    for (let v = lo; v <= hi; v += step) ticks.push([v, `${v}°F`]);
    return `<section class="panel wx-wide"><h2>The ten biggest misses</h2>${key([[MARKET, "Market expected"], ["#edf4ff", "What happened"]])}
      ${dumbbells(rows.map((r) => ({ name: `${r.city.replace(/ \(.*/, "")} ${r.variable}, ${day(r.date)}`, tip: `${r.city}, ${day(r.date)}|Expected ${r.market.toFixed(0)}°F, got ${r.actual.toFixed(0)}°F|Off by ${Math.abs(r.market - r.actual).toFixed(0)}°F`, dots: [{ v: r.market, color: MARKET }, { v: r.actual, color: "#edf4ff" }] })), { lo, hi, ticks, left: 250, aria: "Expected and actual temperature on the ten worst days" })}</section>`;
  }

  function panels(family, data, variable) {
    const deep = data.deep?.[family];
    if (!deep) return "";
    return `<div class="wx-deep">${monthPanel(deep, data, variable)}${pricePanel(deep.prices)}${deep.surprise ? surprisePanel(deep.surprise) : ""}${deep.misses ? missesPanel(deep.misses) : ""}</div>`;
  }

  // ------------------------------------------------------------ snow
  function snowView(d) {
    const cities = d.snow.cities;
    const kind = (c) => (c.bias_ci[0] > 0 ? "over" : c.bias_ci[1] < 0 ? "under" : "even");
    const color = { over: "#ff958a", under: "#ffca72", even: "#5de0ca" };
    const words = { over: "Expects more snow than NOAA", under: "Expects less snow than NOAA", even: "In line with NOAA" };
    const yearly = (c) => c.events.reduce((a, e) => a + e.usual, 0) / 3;
    const sorted = cities.slice().sort((a, b) => b.bias - a.bias);
    const pick = cities.find((c) => c.city === snowCity) || sorted[0];
    const n = (k) => cities.filter((c) => kind(c) === k).length;
    const placed = cities.map((c) => { const [x, y] = global.USMap.project(...c.lonlat); return { c, x, y, r: 5 + Math.sqrt(yearly(c)) * 1.7 }; }).sort((a, b) => b.r - a.r);
    // Crowded East Coast: nudge circles apart until they no longer overlap.
    for (let s = 0; s < 150; s += 1) placed.forEach((a, i) => placed.slice(i + 1).forEach((b) => {
      const dx = b.x - a.x || 0.1; const dy = b.y - a.y || 0.1; const gap = a.r + b.r + 3 - Math.hypot(dx, dy);
      if (gap > 0) { const l = Math.hypot(dx, dy); a.x -= (dx / l) * gap / 2; a.y -= (dy / l) * gap / 2; b.x += (dx / l) * gap / 2; b.y += (dy / l) * gap / 2; }
    }));
    const map = `<svg class="wx-chart" viewBox="0 0 960 585" role="group" aria-label="Snow markets by city"><path d="${global.USMap.path}" class="wx-land"/>${placed.map(({ c, x, y, r }) => `<g class="wx-dot" role="button" tabindex="0" data-snow="${esc(c.city)}" data-key="${esc(c.city)}" aria-label="${esc(`${c.city}: ${words[kind(c)]}`)}" data-tip="${esc(`${c.city}|${words[kind(c)]}|About ${yearly(c).toFixed(0)} inches in a usual winter`)}"><circle cx="${x}" cy="${y}" r="${r}" fill="${color[kind(c)]}" stroke="${c === pick ? "#fff" : "#10223c"}" stroke-width="${c === pick ? 3 : 1.5}"/></g>`).join("")}</svg>`;
    const span = Math.max(...cities.flatMap((c) => c.bias_ci.map(Math.abs))) * 1.05;
    const bars = sorted.map((c) => { const p = (v) => 50 + (v / span) * 50; return `<button type="button" class="wx-snowrow" data-snow="${esc(c.city)}" aria-pressed="${c === pick}" data-tip="${esc(`${c.city}|Market minus NOAA: ${plus(c.bias, 1)} inches|99% range ${plus(c.bias_ci[0], 1)} to ${plus(c.bias_ci[1], 1)}`)}"><span>${esc(c.city)}</span><span class="wx-skill"><i class="wx-zero"></i><i class="wx-fill" style="left:${Math.min(50, p(c.bias))}%;width:${Math.abs(p(c.bias) - 50)}%;background:${color[kind(c)]}"></i><i class="wx-ci" style="left:${p(c.bias_ci[0])}%;width:${p(c.bias_ci[1]) - p(c.bias_ci[0])}%"></i></span></button>`; }).join("");
    const max = Math.ceil(Math.max(...pick.events.flatMap((e) => [e.actual, ...e.guess["1st"]])) / 5) * 5;
    const months = dumbbells(pick.events.map((e) => ({ name: e.month, tip: `${pick.city}, ${e.month}|Market ${e.guess["1st"][0].toFixed(1)} in, NOAA ${e.guess["1st"][1].toFixed(1)} in|Fell: ${e.actual.toFixed(1)} in`, dots: [{ v: e.guess["1st"][1], color: NOAA }, { v: e.guess["1st"][0], color: MARKET }, { v: e.actual, color: "#edf4ff" }] })), { lo: 0, hi: max, ticks: [0, 0.25, 0.5, 0.75, 1].map((f) => [f * max, `${+(f * max).toFixed(1)} in`]), left: 90, rowH: 24, width: 540, aria: `Snow expected and actual in ${esc(pick.city)}` });
    const top = Math.max(...d.snow.leads.flatMap((l) => [l.market, l.noaa]));
    const lead = `<div class="wx-hbars">${d.snow.leads.map((l) => `<p class="wx-when">${esc(l.lead === "Last week" ? "Last week" : `On the ${l.lead}`)}</p>${[["Market", l.market, MARKET], ["NOAA", l.noaa, NOAA]].map(([w, v, c]) => `<div><span>${w}</span><i style="width:${(v / top) * 60}%;background:${c}"></i><b>${v.toFixed(1)} in</b></div>`).join("")}`).join("")}</div>`;
    return `<h2 class="wx-find">${n("over") ? `${n("over")} of ${cities.length} cities expect more snow than NOAA does` : "Snow prices are in line with NOAA everywhere"}</h2>
      <div class="wx-deep"><section class="panel">${wide(map)}${key(["over", "even", "under"].filter(n).map((k) => [color[k], words[k]]))}<p class="wx-hint">Bigger circle = snowier city</p></section>
      <section class="panel"><h3>Market minus NOAA, on the 1st</h3><p class="wx-snowaxis"><span>◀ Less snow</span><span>More snow ▶</span></p>${bars}</section>
      <section class="panel"><h3>${esc(pick.city)}, month by month</h3>${key([[MARKET, "Market"], [NOAA, "NOAA"], ["#edf4ff", "Snow that fell"]])}${months}</section>
      <section class="panel"><h3>Average miss, as the month goes on</h3>${lead}<p class="wx-hint">Only 15 months per city, so no city gets a trust verdict yet.</p></section></div>`;
  }

  // ------------------------------------------------------------ hurricanes
  function hurricaneView(d) {
    const { places, season, usual_total: usual } = d.hurricanes;
    const width = 1000; const height = 330; const left = 44; const top = 16; const bottom = 34;
    const max = Math.ceil(Math.max(...season.map((s) => s.market), usual)) + 1;
    const x = (i) => left + (i / (season.length - 1)) * (width - left - 120); const y = (v) => top + (1 - v / max) * (height - top - bottom);
    const line = (k) => season.map((s, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(s[k]).toFixed(1)}`).join("");
    const steps = season.map((s, i) => (i ? `H${x(i).toFixed(1)}V${y(s.so_far).toFixed(1)}` : `M${x(0)},${y(s.so_far)}`)).join("");
    const end = season.at(-1); const ticks = []; for (let v = 0; v <= max; v += 2) ticks.push(v);
    let month = "";
    const marks = season.map((s, i) => { const m = day(s.date, { month: "short" }); if (m === month) return ""; month = m; return `<text class="wx-tick" x="${x(i)}" y="${height - 10}">${m}</text>`; }).join("");
    const chart = `<svg class="wx-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="Expected number of hurricanes through the season">${ticks.map((t) => `<line x1="${left}" x2="${width - 120}" y1="${y(t)}" y2="${y(t)}" stroke="#2a4260"/><text class="wx-tick" x="${left - 8}" y="${y(t) + 4}" text-anchor="end">${t}</text>`).join("")}${marks}
      <path d="${steps}V${y(0)}H${x(0)}Z" fill="#edf4ff" opacity=".12"/><path d="${steps}" fill="none" stroke="#edf4ff" stroke-width="2"/><path d="${line("usual")}" fill="none" stroke="${NOAA}" stroke-width="2" stroke-dasharray="6 4"/><path d="${line("market")}" fill="none" stroke="${MARKET}" stroke-width="2.5"/>
      <text class="wx-value" x="${x(season.length - 1) + 10}" y="${y(end.so_far) + 5}">${end.so_far} in the end</text>
      ${season.map((s, i) => `<rect x="${x(i) - 16}" y="${top}" width="32" height="${height - top - bottom}" fill="transparent" data-tip="${day(s.date)}|Market expects ${s.market.toFixed(1)} in total|Usual pace says ${s.usual.toFixed(1)}|${s.so_far} so far"/>`).join("")}</svg>`;
    const rows = places.slice().sort((a, b) => b.market - a.market);
    const above = rows.filter((p) => p.market > p.usual).length;
    const cap = Math.ceil(Math.max(...rows.map((p) => p.market)) * 5) / 5; const pt = [0, 0.25, 0.5, 0.75, 1].map((f) => [f * cap, `${Math.round(f * cap * 100)}%`]);
    return `<h2 class="wx-find">Landfall is priced above its usual chance in ${above} of ${rows.length} places</h2>
      <section class="panel"><h3>How many hurricanes will there be?</h3>${key([[MARKET, "Market expects"], [NOAA, "Usual pace"], ["#edf4ff", "So far"]])}${wide(chart)}</section>
      <section class="panel"><h3>Will one make landfall here this year?</h3>${key([[MARKET, "Market chance"], [NOAA, "Usual chance"]])}
      ${dumbbells(rows.map((p) => ({ name: `${p.place}${p.happened ? " · it did" : ""}`, tip: `${p.place}|Market ${(p.market * 100).toFixed(0)}%, usual ${(p.usual * 100).toFixed(0)}%|${p.happened ? "It happened" : "It did not happen"}`, dots: [{ v: p.usual, color: NOAA }, { v: p.market, color: MARKET }] })), { lo: 0, hi: cap, ticks: pt, left: 230, aria: "Market and usual chance of a hurricane landfall by place" })}
      <p class="wx-hint">One season gives one result per place. It takes many seasons to know if these prices are fair.</p></section>`;
  }

  // ------------------------------------------------------------ ski
  function skiView(d) {
    const num = (iso) => Date.parse(`${iso}T12:00:00Z`) / 864e5;
    const rows = d.ski.resorts.slice().sort((a, b) => num(a.actual) - num(b.actual));
    const miss = (k) => rows.reduce((a, r) => a + Math.abs(num(r[k]) - num(r.actual)), 0) / rows.length;
    const all = rows.flatMap((r) => [num(r.usual), num(r.market), num(r.actual)]);
    const lo = Math.min(...all) - 3; const hi = Math.max(...all) + 3;
    const iso = (v) => new Date(v * 864e5).toISOString().slice(0, 10);
    const ticks = []; for (let v = Math.ceil(lo); v <= hi; v += 1) { const dom = iso(v).slice(8); if (dom === "01" || dom === "15") ticks.push([v, day(iso(v))]); }
    const m = miss("market"); const u = miss("usual"); const top = Math.max(m, u);
    return `<h2 class="wx-find">${m < u ? "The market beats the usual date" : "The usual date beats the market"}: off by ${Math.min(m, u).toFixed(1)} days, not ${Math.max(m, u).toFixed(1)}</h2>
      <section class="panel"><h3>Average miss</h3><div class="wx-hbars">${[["Market", m, MARKET], ["Usual date", u, NOAA]].map(([w, v, c]) => `<div><span>${w}</span><i style="width:${(v / top) * 60}%;background:${c}"></i><b>${v.toFixed(1)} days</b></div>`).join("")}</div></section>
      <section class="panel"><h3>When did each resort open?</h3>${key([[MARKET, "Market expected"], [NOAA, "Usual date"], ["#edf4ff", "Opened"]])}
      ${dumbbells(rows.map((r) => ({ name: `${r.resort}, ${r.state}`, tip: `${r.resort}, ${r.state}|Opened ${day(r.actual)}|Market ${day(r.market)}, usual ${day(r.usual)}`, dots: [{ v: num(r.usual), color: NOAA }, { v: num(r.market), color: MARKET }, { v: num(r.actual), color: "#edf4ff" }] })), { lo, hi, ticks, left: 210, rowH: 26, aria: "Expected, usual and actual opening date by resort" })}
      <p class="wx-hint">One opening per resort, so this ranks the market as a whole, not each resort.</p></section>`;
  }

  function render(root, view) {
    load().then((data) => {
      if (!data[view]) { root.innerHTML = '<section class="panel"><p>No results collected for this group yet.</p></section>'; return; }
      const draw = () => {
        const synthetic = data.data_status !== "real_internal";
        root.innerHTML = `<p class="wx-banner ${synthetic ? "wx-banner-synthetic" : ""}" role="note"><strong>${synthetic ? "Test data, not real markets." : "Internal review only."}</strong> ${synthetic ? "Every number here is invented to show what the analysis can do." : "Do not publish until Kalshi permission is recorded (GRO-73)."}</p>${{ snow: snowView, hurricanes: hurricaneView, ski: skiView }[view](data)}`;
      };
      draw();
      global.WeatherLeague.tooltips(root);
      const act = (e) => {
        const t = e.target.closest("[data-snow]");
        if (!t) return;
        const map = Boolean(t.closest("svg")); snowCity = t.dataset.snow; draw();
        [...root.querySelectorAll("[data-snow]")].find((n) => n.dataset.snow === snowCity && Boolean(n.closest("svg")) === map)?.focus({ preventScroll: true });
      };
      root.onclick = act;
      root.onkeydown = (e) => { if ((e.key === "Enter" || e.key === " ") && e.target.closest("g[data-snow]")) { e.preventDefault(); act(e); } };
    }).catch((error) => { root.innerHTML = `<section class="state-panel" role="alert"><h2>Analysis unavailable</h2><p>${esc(error.message)}</p></section>`; });
  }

  global.WeatherDeep = Object.freeze({ load, panels, render });
})(window);
