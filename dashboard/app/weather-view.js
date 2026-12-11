(function attachWeatherStudy(global) {
  const familyNames = {
    temperature: "Temperature",
    precipitation: "Precipitation",
    wind: "Wind",
    snowfall: "Snowfall",
  };
  const modelNames = ["Fixture model A", "Fixture model B", "Fixture model C"];
  const modelColors = ["#087f8c", "#b76a18", "#7160bd"];
  const marketColor = "#167b56";
  const outcomeColor = "#bd4c59";
  let weatherDataPromise;

  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (character) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[character]);
  }

  function safeNumber(value) {
    return value === null || value === undefined || value === "" || !Number.isFinite(Number(value))
      ? null : Number(value);
  }

  function percent(value, digits = 1) {
    const number = safeNumber(value);
    return number === null ? "Unavailable" : `${(number * 100).toFixed(digits)}%`;
  }

  function price(value) {
    const number = safeNumber(value);
    return number === null ? "—" : `${(number * 100).toFixed(1)}¢`;
  }

  function eventDate(event) {
    return String(event[1][10] || "").slice(0, 10);
  }

  function eventMeta(event) {
    return event[1];
  }

  function snapshots(event) {
    return event[2];
  }

  function marketMid(quote) {
    const bid = safeNumber(quote[4]);
    const ask = safeNumber(quote[5]);
    if (quote[3] !== "simulated_top_of_book" || Number(quote[2]) > 600 || bid === null || ask === null) return null;
    return (bid + ask) / 2;
  }

  function modelValues(snapshot) {
    return snapshot[2].map((model) => model[4] === true ? safeNumber(model[0]) : null);
  }

  function latestComparableSnapshot(event) {
    const points = snapshots(event);
    for (let index = points.length - 1; index >= 0; index -= 1) {
      if (marketMid(points[index][1]) !== null && modelValues(points[index]).some((value) => value !== null)) return points[index];
    }
    return null;
  }

  function formatDateLabel(value) {
    if (!value) return "Unknown date";
    return new Date(`${value}T00:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "2-digit", timeZone: "UTC" });
  }

  async function loadWeatherData() {
    if (!weatherDataPromise) {
      weatherDataPromise = (async () => {
        const response = await fetch("./weather-data.json.gz");
        if (!response.ok) throw new Error(`Weather fixture request failed (${response.status}).`);
        let data;
        if (/gzip/i.test(response.headers.get("Content-Encoding") || "")) {
          data = await response.json();
        } else {
          if (!("DecompressionStream" in global)) throw new Error("This browser cannot decompress the local synthetic data bundle.");
          const body = response.body.pipeThrough(new DecompressionStream("gzip"));
          data = await new Response(body).json();
        }
        if (data?.meta?.claim_status !== "synthetic" || data?.meta?.source_used !== false || !Array.isArray(data.events)) {
          throw new Error("Weather data bundle failed its synthetic-only manifest checks.");
        }
        return data;
      })();
    }
    return weatherDataPromise;
  }

  function weatherPage() {
    return `
      <p class="eyebrow"><a href="#/">Dashboard</a> / Weather</p>
      <section class="hero study-hero weather-hero" aria-labelledby="weather-title">
        <span class="scope-tag">Synthetic event explorer · 2024–2025</span>
        <h1 id="weather-title">Weather markets, event by event</h1>
        <p class="lede">Explore generated YES quote proxies beside three generated forecast models. Follow each event through its decision-time snapshots and see where the inputs disagree or fail quality checks.</p>
        <div class="hero-facts"><span>29,240 events</span><span>4 weather families</span><span>10 U.S. city labels</span><span>350,880 generated rows</span></div>
      </section>
      <section class="state-panel weather-synthetic-notice" role="note" aria-label="Synthetic data warning">
        <strong>Generated fixture only — not observed market data.</strong>
        Quotes, model outputs, observations, and outcomes are simulated. The fixture generator conditions forecast probabilities on generated outcomes, so charts are for interface and pipeline rehearsal, not forecast skill, market behavior, or opportunities. No live source is queried.
      </section>
      <section class="panel weather-controls" aria-labelledby="weather-controls-title">
        <div class="section-heading"><div><p class="eyebrow">Narrow the event set</p><h2 id="weather-controls-title">Explore the fixture</h2></div><p id="weather-load-status" role="status">Loading generated events…</p></div>
        <div class="weather-filter-grid">
          <label>Weather family<select id="weather-family"><option value="all">All families</option></select></label>
          <label>U.S. city<select id="weather-city"><option value="all">All cities</option></select></label>
          <label>Fixture year<select id="weather-year"><option value="all">2024 and 2025</option><option value="2024">2024</option><option value="2025">2025</option></select></label>
          <label>Sort events<select id="weather-sort"><option value="date-desc">Newest event first</option><option value="date-asc">Oldest event first</option><option value="gap-desc">Largest descriptive difference</option></select></label>
          <label class="weather-search">Search city, event, or variable<input id="weather-search" type="search" autocomplete="off" placeholder="e.g. Chicago, snowfall, 2025-02"></label>
        </div>
      </section>
      <div id="weather-results" aria-live="polite"><section class="state-panel" role="status"><h2>Preparing the event explorer</h2><p>The local synthetic bundle is being loaded. No network market-data request is made.</p></section></div>`;
  }

  function metricCard(label, value, detail) {
    return `<article class="metric-card weather-metric"><p>${esc(label)}</p><strong>${esc(value)}</strong><span>${esc(detail)}</span></article>`;
  }

  function filteredEvents(data, state) {
    const query = state.query.trim().toLowerCase();
    return data.events.filter((event) => {
      const meta = eventMeta(event);
      if (state.family !== "all" && meta[0] !== state.family) return false;
      if (state.city !== "all" && meta[1] !== state.city) return false;
      if (state.year !== "all" && String(meta[4]) !== state.year) return false;
      if (!query) return true;
      return `${event[0]} ${meta[0]} ${meta[1]} ${meta[2]} ${meta[5]} ${meta[7]} ${meta[8]}`.toLowerCase().includes(query);
    });
  }

  function dailyAverageSeries(events) {
    const days = new Map();
    for (const event of events) {
      const point = latestComparableSnapshot(event);
      if (!point) continue;
      const day = eventDate(event);
      const family = eventMeta(event)[0];
      const key = `${family}|${day}`;
      if (!days.has(key)) days.set(key, { family, date: day, market: [], models: [[], [], []] });
      const group = days.get(key);
      const market = marketMid(point[1]);
      if (market !== null) group.market.push(market);
      modelValues(point).forEach((value, index) => { if (value !== null) group.models[index].push(value); });
    }
    const mean = (values) => values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
    return [...days.values()].sort((a, b) => a.family.localeCompare(b.family) || a.date.localeCompare(b.date)).map((day) => ({
      family: day.family,
      label: day.date,
      market: mean(day.market),
      models: day.models.map(mean),
    }));
  }

  function lineChart(title, description, labels, series, axisLabel = "Generated YES probability") {
    const width = 1000; const height = 390;
    const left = 76; const right = 28; const top = 28; const bottom = 76;
    const plotWidth = width - left - right; const plotHeight = height - top - bottom;
    const count = Math.max(labels.length, 1);
    const x = (index) => left + (count === 1 ? plotWidth / 2 : (index / (count - 1)) * plotWidth);
    const y = (value) => top + (1 - Math.max(0, Math.min(1, value))) * plotHeight;
    const grid = [0, .25, .5, .75, 1].map((tick) => `
      <line class="chart-grid" x1="${left}" y1="${y(tick)}" x2="${width - right}" y2="${y(tick)}"/>
      <text class="chart-tick" x="${left - 12}" y="${y(tick) + 4}" text-anchor="end">${Math.round(tick * 100)}%</text>`).join("");
    const tickIndices = [...new Set([0, Math.floor((count - 1) / 3), Math.floor(2 * (count - 1) / 3), count - 1])];
    const xTicks = tickIndices.map((index) => `<text class="chart-tick" x="${x(index)}" y="${height - 38}" text-anchor="middle">${esc(labels[index] || "")}</text>`).join("");
    const plot = series.map((item) => {
      let path = ""; let drawing = false;
      item.values.forEach((value, index) => {
        if (safeNumber(value) === null) { drawing = false; return; }
        path += `${drawing ? " L" : " M"}${x(index).toFixed(1)} ${y(Number(value)).toFixed(1)}`;
        drawing = true;
      });
      const points = labels.length <= 12 ? item.values.map((value, index) => safeNumber(value) === null ? "" : `<circle cx="${x(index)}" cy="${y(Number(value))}" r="4" fill="${item.color}"><title>${esc(item.label)} · ${esc(labels[index])}: ${percent(value)}</title></circle>`).join("") : "";
      return `<path d="${path}" fill="none" stroke="${item.color}" stroke-width="${item.width || 3}" ${item.dash ? `stroke-dasharray="${item.dash}"` : ""} stroke-linecap="round" stroke-linejoin="round"/>${points}`;
    }).join("");
    const legend = series.map((item) => `<span class="weather-legend-item"><i style="--series-color:${item.color};${item.dash ? `--series-dash:${item.dash}` : ""}"></i>${esc(item.label)}</span>`).join("");
    return `<section class="panel chart-panel weather-chart-panel">
      <div class="section-heading"><div><p class="eyebrow">Event timeline</p><h2>${esc(title)}</h2></div><span class="evidence-tag">Synthetic</span></div>
      <figure class="weather-figure">
        <svg class="data-chart weather-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(description)}">
          <title>${esc(title)}</title><desc>${esc(description)} Generated quote midpoints are shown only when the quote is simulated top-of-book and fresh. Forecast points appear only where fixture alignment checks pass.</desc>
          ${grid}<line class="chart-axis" x1="${left}" y1="${top}" x2="${left}" y2="${top + plotHeight}"/><line class="chart-axis" x1="${left}" y1="${top + plotHeight}" x2="${width - right}" y2="${top + plotHeight}"/>
          ${plot}${xTicks}<text class="chart-axis-label" x="${left + plotWidth / 2}" y="${height - 8}" text-anchor="middle">${esc(axisLabel)}</text>
          <text class="chart-axis-label" transform="translate(19 ${top + plotHeight / 2}) rotate(-90)" text-anchor="middle">YES probability</text>
        </svg>
        <figcaption class="weather-legend">${legend}</figcaption>
      </figure>
      <p class="chart-caption">A gap in a line means a missing, stale, or fixture-alignment-ineligible point. Model series are generated estimates; they are not independent forecasts.</p>
    </section>`;
  }

  function cohortChart(events) {
    const rows = dailyAverageSeries(events);
    if (!rows.length) return `<section class="state-panel"><h2>No comparable generated points in this filter</h2><p>Missing quote or alignment values are shown as unavailable, not zero.</p></section>`;
    const families = [...new Set(rows.map((row) => row.family))];
    return `<div class="weather-family-trends">${families.map((family) => {
      const familyRows = rows.filter((row) => row.family === family);
      const series = [
        { label: "Generated quote midpoint · daily mean", color: marketColor, values: familyRows.map((row) => row.market), width: 3.5 },
        ...modelNames.map((label, index) => ({ label, color: modelColors[index], dash: index === 1 ? "8 5" : "", values: familyRows.map((row) => row.models[index]) })),
      ];
      const labels = familyRows.map((row) => formatDateLabel(row.label));
      const title = `${familyNames[family] || family} · quote and model timeline`;
      const chart = lineChart(title, `Daily means for ${familyNames[family] || family} events under the current location and year filters`, labels, series, "Event valid date");
      return chart.replace("<section class=\"panel chart-panel weather-chart-panel\">", `<section class="panel chart-panel weather-chart-panel"><p class="weather-chart-count">${familyRows.length.toLocaleString()} event dates · averages within this weather family</p>`);
    }).join("")}</div>`;
  }

  function summaryMetrics(events) {
    let snapshots = 0; let quotedEvents = 0; let alignedModelPoints = 0; let possibleModelPoints = 0;
    const families = new Set(); const cities = new Set();
    for (const event of events) {
      const meta = eventMeta(event);
      families.add(meta[0]); cities.add(meta[1]);
      const latest = latestComparableSnapshot(event);
      if (latest) quotedEvents += 1;
      snapshots += snapshotsForEvent(event).length;
      for (const point of snapshotsForEvent(event)) {
        for (const model of point[2]) {
          possibleModelPoints += 1;
          if (model[4] === true) alignedModelPoints += 1;
        }
      }
    }
    return [
      metricCard("Events in view", events.length.toLocaleString(), "Every matching event remains selectable."),
      metricCard("Weather families", String(families.size), `${cities.size} U.S. city labels in these filters.`),
      metricCard("Event snapshots", snapshots.toLocaleString(), "Decision-time points across the matching events."),
      metricCard("Comparable events", quotedEvents.toLocaleString(), "Fresh generated midpoint plus at least one aligned model."),
      metricCard("Alignment checks passed", `${alignedModelPoints.toLocaleString()} / ${possibleModelPoints.toLocaleString()}`, "Generated model points only; fixture checks are not source validation."),
    ].join("");
  }

  function snapshotsForEvent(event) {
    return snapshots(event);
  }

  function latestSummary(event) {
    const point = latestComparableSnapshot(event);
    if (!point) return { market: null, modelMean: null, gap: null };
    const market = marketMid(point[1]);
    const models = modelValues(point).filter((value) => value !== null);
    const modelMean = models.length ? models.reduce((sum, value) => sum + value, 0) / models.length : null;
    return { market, modelMean, gap: market !== null && modelMean !== null ? modelMean - market : null };
  }

  function eventRows(events, state) {
    const prepared = events.map((event) => ({ event, summary: latestSummary(event) }));
    prepared.sort((a, b) => {
      if (state.sort === "gap-desc") {
        const gap = (value) => value === null ? Number.NEGATIVE_INFINITY : Math.abs(value);
        return gap(b.summary.gap) - gap(a.summary.gap);
      }
      const dateOrder = eventDate(a.event).localeCompare(eventDate(b.event));
      return state.sort === "date-asc" ? dateOrder : -dateOrder;
    });
    const totalPages = Math.max(1, Math.ceil(prepared.length / state.pageSize));
    state.page = Math.min(state.page, totalPages - 1);
    const start = state.page * state.pageSize;
    const rows = prepared.slice(start, start + state.pageSize).map(({ event, summary }) => {
      const meta = eventMeta(event);
      const selected = event[0] === state.selectedId;
      const condition = `${meta[5].replaceAll("_", " ")} ${meta[8]} ${meta[7]} ${meta[6]}`;
      const location = `${meta[1]}, ${meta[2]}`;
      const outcome = Number(meta[13]) === 1 ? "Synthetic YES" : "Synthetic NO";
      const gap = summary.gap === null ? "Unavailable" : `${summary.gap >= 0 ? "+" : "−"}${percent(Math.abs(summary.gap))}`;
      return `<tr class="${selected ? "weather-selected-row" : ""}">
        <th scope="row"><button class="weather-event-select" type="button" data-event-id="${esc(event[0])}" aria-pressed="${selected}">${esc(meta[0])} · ${esc(location)}</button><small>${esc(event[0])}</small></th>
        <td>${esc(eventDate(event))}</td><td>${esc(condition)}</td><td>${percent(summary.market)}</td><td>${percent(summary.modelMean)}</td><td>${esc(gap)}</td><td>${outcome}</td>
      </tr>`;
    }).join("");
    return { rows, totalPages, start, end: Math.min(start + state.pageSize, prepared.length) };
  }

  function eventDetail(event) {
    const meta = eventMeta(event);
    const points = snapshots(event);
    const modelSeries = modelNames.map((label, index) => ({
      label,
      color: modelColors[index],
      dash: index === 1 ? "8 5" : "",
      values: points.map((point) => point[2][index][4] === true ? safeNumber(point[2][index][0]) : null),
    }));
    const series = [
      { label: "Generated quote midpoint", color: marketColor, width: 3.5, values: points.map((point) => marketMid(point[1])) },
      ...modelSeries,
      { label: "Synthetic settlement outcome", color: outcomeColor, dash: "3 5", values: points.map(() => Number(meta[13])) },
    ];
    const labels = points.map((point) => `${point[1][0]}h before`);
    const chart = lineChart(`${meta[1]}, ${meta[2]} · ${eventDate(event)}`, "Generated quote and forecast probability timeline for one synthetic event", labels, series, "Decision snapshot · hours before valid time");
    const latest = latestComparableSnapshot(event);
    const summary = latest ? latestSummary(event) : { market: null, modelMean: null, gap: null };
    const rows = points.map((point) => {
      const quote = point[1]; const models = point[2];
      const modelCells = models.map((model, index) => `<td>${percent(model[0])}<small>${model[4] ? "Fixture-aligned" : `Flagged · ${esc(model[5].replaceAll("_", " "))}`}</small><small>Issued ${esc(model[3])}</small></td>`).join("");
      return `<tr><th scope="row">${esc(point[0])}</th><td>${quote[0]}h</td><td>${price(quote[4])} / ${price(quote[5])}<small>Age ${Number(quote[2]).toLocaleString()} sec · ${esc(quote[3].replaceAll("_", " "))}</small></td>${modelCells}</tr>`;
    }).join("");
    const condition = `${meta[5].replaceAll("_", " ")} ${meta[8]} ${meta[7]} ${meta[6]}`;
    return `<section class="weather-event-detail" aria-labelledby="weather-selected-title">
      <div class="weather-detail-header"><div><p class="eyebrow">Selected synthetic event</p><h2 id="weather-selected-title">${esc(meta[1])}, ${esc(meta[2])} · ${esc(eventDate(event))}</h2><p class="lede">${esc(condition)} · ${esc(meta[0])}</p></div><span class="scope-tag">Generated event</span></div>
      <div class="metric-grid weather-detail-metrics">
        ${metricCard("Latest comparable quote", percent(summary.market), "Generated YES midpoint; fresh fixture quote only.")}
        ${metricCard("Aligned model mean", percent(summary.modelMean), "Mean of model fixtures passing the alignment flag.")}
        ${metricCard("Model − quote", summary.gap === null ? "Unavailable" : `${summary.gap >= 0 ? "+" : "−"}${percent(Math.abs(summary.gap))}`, "Descriptive difference, not a validated gap or edge.")}
        ${metricCard("Synthetic resolution", Number(meta[13]) === 1 ? "YES" : "NO", `Generated value ${Number(meta[12]).toFixed(2)} ${esc(meta[6])}; not an observed weather record.`)}
      </div>
      ${chart}
      <section class="panel weather-snapshot-panel" aria-labelledby="weather-snapshots-title">
        <div class="section-heading"><div><p class="eyebrow">All event time points</p><h3 id="weather-snapshots-title">Decision snapshots and model probabilities</h3></div><span class="status-line">${points.length} snapshots · ${modelNames.length} model fixtures</span></div>
        <div class="table-scroll"><table class="weather-snapshot-table"><caption>Generated quote proxy and forecast fixture values at every decision time</caption>
          <thead><tr><th scope="col">Decision time UTC</th><th scope="col">Lead</th><th scope="col">Generated YES bid / ask</th>${modelNames.map((name) => `<th scope="col">${esc(name)} probability</th>`).join("")}</tr></thead><tbody>${rows}</tbody>
        </table></div>
      </section>
    </section>`;
  }

  function renderResults(root, data, state) {
    const matches = filteredEvents(data, state);
    const ids = new Set(matches.map((event) => event[0]));
    if (!ids.has(state.selectedId)) {
      const newest = matches.reduce((current, event) => !current || eventDate(event) > eventDate(current) ? event : current, null);
      state.selectedId = newest?.[0] || "";
    }
    const selected = matches.find((event) => event[0] === state.selectedId);
    const page = eventRows(matches, state);
    const familyLabel = state.family === "all" ? "All families" : familyNames[state.family];
    const range = matches.length ? `${(page.start + 1).toLocaleString()}–${page.end.toLocaleString()} of ${matches.length.toLocaleString()}` : "0 events";
    root.innerHTML = `
      <section class="metric-grid weather-summary-metrics" aria-label="Filtered fixture summary">${summaryMetrics(matches)}</section>
      <section aria-label="Filtered weather event timeline">${cohortChart(matches)}</section>
      <section class="panel weather-events-panel" aria-labelledby="weather-events-title">
        <div class="section-heading"><div><p class="eyebrow">Event register</p><h2 id="weather-events-title">Every matching event</h2></div><span class="scope-tag">${esc(familyLabel)} · ${esc(range)}</span></div>
        <p class="status-line">Select an event to inspect all of its decision-time snapshots. The table contains the full filtered event set and is paginated for readability.</p>
        ${matches.length ? `<div class="table-scroll"><table class="weather-event-table"><caption>Generated events with latest comparable quote and aligned-model summary</caption>
          <thead><tr><th scope="col">Event / location</th><th scope="col">Valid date</th><th scope="col">Generated condition</th><th scope="col">Quote midpoint</th><th scope="col">Aligned model mean</th><th scope="col">Model − quote</th><th scope="col">Generated outcome</th></tr></thead><tbody>${page.rows}</tbody></table></div>
          <div class="weather-pagination"><span>${esc(range)}</span><div><button type="button" data-page="previous" ${state.page <= 0 ? "disabled" : ""}>Previous</button><span>Page ${state.page + 1} of ${page.totalPages}</span><button type="button" data-page="next" ${state.page + 1 >= page.totalPages ? "disabled" : ""}>Next</button></div></div>`
          : `<div class="state-panel"><h3>No events match these filters</h3><p>Change the family, location, year, or search text. No unavailable values are replaced with zero.</p></div>`}
      </section>
      ${selected ? eventDetail(selected) : ""}`;
  }

  function mountWeatherControls() {
    const root = document.querySelector("#weather-results");
    if (!root) return;
    if (root.dataset.loading === "true" || root.dataset.loaded === "true") return;
    root.dataset.loading = "true";
    const status = document.querySelector("#weather-load-status");
    loadWeatherData().then((data) => {
      const familyControl = document.querySelector("#weather-family");
      const cityControl = document.querySelector("#weather-city");
      const yearControl = document.querySelector("#weather-year");
      const sortControl = document.querySelector("#weather-sort");
      const searchControl = document.querySelector("#weather-search");
      if (!familyControl || !cityControl || !yearControl || !sortControl || !searchControl) return;
      const families = [...new Set(data.events.map((event) => event[1][0]))].sort();
      const cities = [...new Set(data.events.map((event) => event[1][1]))].sort();
      familyControl.innerHTML += families.map((family) => `<option value="${esc(family)}">${esc(familyNames[family] || family)}</option>`).join("");
      cityControl.innerHTML += cities.map((city) => `<option value="${esc(city)}">${esc(city)}</option>`).join("");
      const state = { family: "all", city: "all", year: "all", sort: "date-desc", query: "", selectedId: "", page: 0, pageSize: 25 };
      root.dataset.loading = "false";
      root.dataset.loaded = "true";
      const update = (resetPage = true) => {
        state.family = familyControl.value;
        state.city = cityControl.value;
        state.year = yearControl.value;
        state.sort = sortControl.value;
        state.query = searchControl.value;
        if (resetPage) state.page = 0;
        renderResults(root, data, state);
      };
      [familyControl, cityControl, yearControl, sortControl].forEach((control) => control.addEventListener("change", () => update()));
      let searchTimer;
      searchControl.addEventListener("input", () => {
        global.clearTimeout(searchTimer);
        searchTimer = global.setTimeout(() => update(), 140);
      });
      root.addEventListener("click", (event) => {
        const select = event.target.closest(".weather-event-select");
        if (select) {
          state.selectedId = select.dataset.eventId;
          renderResults(root, data, state);
          document.querySelector("#weather-selected-title")?.scrollIntoView({ behavior: "smooth", block: "start" });
          return;
        }
        const pageButton = event.target.closest("button[data-page]");
        if (pageButton && !pageButton.disabled) {
          state.page += pageButton.dataset.page === "next" ? 1 : -1;
          renderResults(root, data, state);
        }
      });
      if (status) status.textContent = `Loaded ${data.meta.event_count.toLocaleString()} generated events · SHA-256 ${data.meta.fixture_sha256.slice(0, 12)}…`;
      update();
    }).catch((error) => {
      root.dataset.loading = "false";
      if (status) status.textContent = "Generated event bundle unavailable.";
      root.innerHTML = `<section class="state-panel" role="alert"><h2>Weather fixture could not be loaded</h2><p>${esc(error.message || "Unknown local bundle error")}</p><p>Use the repository's local static preview instructions and keep the compressed data file beside the app files.</p></section>`;
    });
  }

  global.weatherPage = weatherPage;
  global.mountWeatherControls = mountWeatherControls;
})(window);
