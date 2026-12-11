(function attachWeatherStudy(global) {
  const familyNames = {
    temperature: "Temperature",
    precipitation: "Precipitation",
    wind: "Wind",
    snowfall: "Snowfall",
  };
  const modelNames = ["Synthetic weather model A", "Synthetic weather model B", "Synthetic weather model C"];
  const modelColors = ["#4bbcff", "#f1c75b", "#b49aff"];
  const marketColor = "#ff9652";
  let weatherDataPromise;
  let chartSequence = 0;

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

  function dailyMarketHistory(event) {
    const dailySnapshots = new Map();
    for (const point of snapshots(event)) {
      const date = String(point[0] || "").slice(0, 10);
      if (!date || marketMid(point[1]) === null) continue;
      const current = dailySnapshots.get(date);
      if (!current || String(point[0]) > String(current[0])) dailySnapshots.set(date, point);
    }
    return [...dailySnapshots.entries()].sort(([dateA], [dateB]) => dateA.localeCompare(dateB)).map(([date, point]) => {
      const quote = point[1];
      return {
        date,
        time: point[0],
        lead: Number(quote[0]),
        mid: marketMid(quote),
        bid: safeNumber(quote[4]),
        ask: safeNumber(quote[5]),
        models: modelValues(point),
      };
    });
  }

  function formatDateLabel(value) {
    if (!value) return "Unknown date";
    return new Date(`${value}T00:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "2-digit", timeZone: "UTC" });
  }

  function dateWindow(events, state) {
    const dates = events.map(eventDate).filter(Boolean).sort();
    if (!dates.length) return { start: "", end: "", firstDay: 0, maxStart: 0, span: 0 };
    const firstMs = Date.parse(`${dates[0]}T00:00:00Z`);
    const lastMs = Date.parse(`${dates[dates.length - 1]}T00:00:00Z`);
    const totalDays = Math.max(1, Math.floor((lastMs - firstMs) / 86_400_000) + 1);
    if (state.customRange) {
      state.customStart = state.customStart < dates[0] ? dates[0] : state.customStart > dates[dates.length - 1] ? dates[dates.length - 1] : state.customStart;
      state.customEnd = state.customEnd < dates[0] ? dates[0] : state.customEnd > dates[dates.length - 1] ? dates[dates.length - 1] : state.customEnd;
      if (state.customEnd < state.customStart) state.customEnd = state.customStart;
    }
    const requested = state.windowDays === "all" ? totalDays : Number(state.windowDays) || 90;
    const customSpan = Math.floor((Date.parse(`${state.customEnd}T00:00:00Z`) - Date.parse(`${state.customStart}T00:00:00Z`)) / 86_400_000) + 1;
    const span = state.customRange && Number.isFinite(customSpan)
      ? Math.min(totalDays, Math.max(1, customSpan))
      : Math.min(totalDays, Math.max(1, requested));
    const maxStart = totalDays - span;
    if (state.windowStartDay === null || state.windowStartDay === undefined) state.windowStartDay = maxStart;
    if (state.customRange && state.customStart) {
      const requestedStart = Date.parse(`${state.customStart}T00:00:00Z`);
      state.windowStartDay = Math.max(0, Math.min(maxStart, Math.round((requestedStart - firstMs) / 86_400_000)));
    }
    state.windowStartDay = Math.max(0, Math.min(maxStart, Number(state.windowStartDay) || 0));
    const startMs = firstMs + state.windowStartDay * 86_400_000;
    const endMs = Math.min(lastMs, startMs + (span - 1) * 86_400_000);
    return {
      start: new Date(startMs).toISOString().slice(0, 10),
      end: new Date(endMs).toISOString().slice(0, 10),
      firstDate: dates[0],
      lastDate: dates[dates.length - 1],
      firstMs,
      lastMs,
      maxStart,
      span,
    };
  }

  function monthKey(value) {
    return String(value || "").slice(0, 7);
  }

  function shiftMonth(value, amount) {
    const date = new Date(`${value || "2000-01"}-01T00:00:00Z`);
    date.setUTCMonth(date.getUTCMonth() + amount);
    return date.toISOString().slice(0, 7);
  }

  function calendarMarkup(range, state) {
    const firstMonth = monthKey(range.firstDate);
    const lastMonth = monthKey(range.lastDate);
    const visibleMonth = state.calendarMonth || shiftMonth(monthKey(state.customRange ? state.customStart : range.end), -1);
    const month = visibleMonth < firstMonth ? firstMonth : visibleMonth > lastMonth ? shiftMonth(lastMonth, -1) : visibleMonth;
    const nextMonth = shiftMonth(month, 1);
    const selectedStart = state.customRange ? state.customStart : range.start;
    const selectedEnd = state.customRange ? state.customEnd : range.end;
    const canGoBack = month > firstMonth;
    const canGoForward = nextMonth < lastMonth;
    const selectingEnd = state.calendarSelectingEnd;
    const status = selectingEnd ? `Start ${formatDateLabel(state.customStart)} selected · choose an end date` : state.customRange ? `${formatDateLabel(selectedStart)} — ${formatDateLabel(selectedEnd)}` : "Choose a start date";
    const renderMonth = (monthKeyValue) => {
      const first = new Date(`${monthKeyValue}-01T00:00:00Z`);
      const year = first.getUTCFullYear();
      const monthIndex = first.getUTCMonth();
      const days = new Date(Date.UTC(year, monthIndex + 1, 0)).getUTCDate();
      const offset = first.getUTCDay();
      const title = first.toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "UTC" });
      const cells = Array.from({ length: offset }, () => `<span class="weather-calendar-blank" aria-hidden="true"></span>`);
      for (let day = 1; day <= days; day += 1) {
        const date = `${monthKeyValue}-${String(day).padStart(2, "0")}`;
        const disabled = date < range.firstDate || date > range.lastDate;
        const inRange = date >= selectedStart && date <= selectedEnd;
        const endpoint = date === selectedStart || date === selectedEnd;
        const label = selectingEnd ? `Select ${date} as range end` : `Select ${date} as range start`;
        const classes = ["weather-calendar-day", inRange ? "is-in-range" : "", endpoint ? "is-endpoint" : ""].filter(Boolean).join(" ");
        cells.push(`<button type="button" class="${classes}" data-calendar-date="${date}" aria-label="${label}" aria-pressed="${endpoint}" ${disabled ? "disabled" : ""}>${day}</button>`);
      }
      return `<section class="weather-calendar-month" aria-label="${esc(title)}"><h4>${esc(title)}</h4><div class="weather-calendar-grid weather-calendar-weekdays" aria-hidden="true">${["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"].map((day) => `<span>${day}</span>`).join("")}</div><div class="weather-calendar-grid">${cells.join("")}</div></section>`;
    };
    return `<div class="weather-calendar-popover" role="group" aria-label="Custom date range calendar">
      <div class="weather-calendar-header"><button type="button" data-calendar-month="-1" aria-label="Show earlier months" ${canGoBack ? "" : "disabled"}>‹</button><p>${esc(status)}</p><button type="button" data-calendar-month="1" aria-label="Show later months" ${canGoForward ? "" : "disabled"}>›</button></div>
      <div class="weather-calendar-months">${renderMonth(month)}${nextMonth <= lastMonth ? renderMonth(nextMonth) : ""}</div>
      <p class="weather-calendar-help">Dates outside the filtered event coverage are disabled. Select a start, then an end date.</p>
    </div>`;
  }

  function windowControls(range, state) {
    const choices = [[30, "30d"], [90, "90d"], [180, "6m"], [365, "1y"], ["all", "All"]];
    const active = (value) => !state.customRange && String(state.windowDays) === String(value) ? " aria-pressed=\"true\"" : " aria-pressed=\"false\"";
    return `<div class="weather-window" aria-label="Chart time window">
      <div class="weather-window-top"><div><strong>Event date range</strong><span class="weather-window-dates">${esc(formatDateLabel(range.start))} — ${esc(formatDateLabel(range.end))}</span></div>
        <div class="weather-window-presets" role="group" aria-label="Choose chart window">${choices.map(([value, label]) => `<button type="button" data-window-span="${value}"${active(value)}>${label}</button>`).join("")}</div>
      </div>
      <div class="weather-calendar-picker"><button type="button" class="weather-calendar-toggle" data-calendar-toggle aria-expanded="${state.calendarOpen ? "true" : "false"}" aria-controls="weather-calendar-popover"><span aria-hidden="true">▦</span> Choose custom dates <span class="weather-calendar-current">${esc(formatDateLabel(state.customRange ? state.customStart : range.start))} — ${esc(formatDateLabel(state.customRange ? state.customEnd : range.end))}</span></button>${state.calendarOpen ? `<div id="weather-calendar-popover">${calendarMarkup(range, state)}</div>` : ""}</div>
      <div class="weather-window-scroll"><button type="button" data-window-pan="left" aria-label="Move chart window earlier" ${state.windowStartDay <= 0 ? "disabled" : ""}>←</button>
        <input type="range" min="0" max="${range.maxStart}" step="1" value="${state.windowStartDay}" aria-label="Scroll through the available date range" data-window-start ${range.maxStart === 0 ? "disabled" : ""}>
        <button type="button" data-window-pan="right" aria-label="Move chart window later" ${state.windowStartDay >= range.maxStart ? "disabled" : ""}>→</button>
      </div><p class="control-help">This range filters the event register and family timelines. Use presets, choose dates in the calendar, or drag the slider to pan. Touchpad scrolling moves the page normally.</p>
    </div>`;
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
        <p class="lede">Explore a generated prediction-market YES price path beside synthetic weather-model estimates. Inspect each event and move the timeline to compare how the simulated market and forecast snapshots change.</p>
        <div class="hero-facts"><span>29,240 events</span><span>4 weather families</span><span>10 U.S. city labels</span><span>350,880 generated rows</span></div>
      </section>
      <section class="state-panel weather-synthetic-notice" role="note" aria-label="Synthetic data warning">
        <strong>Generated fixture only — not observed market or weather data.</strong>
        Quote anchors, daily market probabilities, weather-model values, observations, and outcomes are simulated. Forecast fixture probabilities are conditioned on generated outcomes. Use this view to explore the interface and comparison workflow; it cannot show actual market inefficiency or forecast skill. No live source is queried.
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

  function lineChart(title, description, labels, series, axisLabel = "Generated YES probability", options = {}) {
    const width = 1000; const height = 390;
    const left = 76; const right = 28; const top = 28; const bottom = 76;
    const plotWidth = width - left - right; const plotHeight = height - top - bottom;
    const count = Math.max(labels.length, 1);
    const xValues = options.xValues || labels.map((_, index) => index);
    const xNumber = (value) => Number.isFinite(Number(value)) ? Number(value) : Date.parse(value);
    const positions = xValues.map(xNumber);
    const minX = Math.min(...positions.filter(Number.isFinite));
    const maxX = Math.max(...positions.filter(Number.isFinite));
    const x = (index) => left + (count === 1 || maxX === minX ? plotWidth / 2 : ((positions[index] - minX) / (maxX - minX)) * plotWidth);
    const y = (value) => top + (1 - Math.max(0, Math.min(1, value))) * plotHeight;
    const grid = [0, .25, .5, .75, 1].map((tick) => `
      <line class="chart-grid" x1="${left}" y1="${y(tick)}" x2="${width - right}" y2="${y(tick)}"/>
      <text class="chart-tick" x="${left - 12}" y="${y(tick) + 4}" text-anchor="end">${Math.round(tick * 100)}%</text>`).join("");
    const tickIndices = [...new Set([0, Math.floor((count - 1) / 4), Math.floor((count - 1) / 2), Math.floor(3 * (count - 1) / 4), count - 1])];
    const xTicks = tickIndices.map((index) => `<text class="chart-tick" x="${x(index)}" y="${height - 38}" text-anchor="middle">${esc(labels[index] || "")}</text>`).join("");
    const clipId = `weather-clip-${++chartSequence}`;
    const bands = series.filter((item) => Array.isArray(item.lower) && Array.isArray(item.upper)).map((item) => {
      const segments = [];
      let segment = [];
      item.lower.forEach((lower, index) => {
        if (safeNumber(lower) === null || safeNumber(item.upper[index]) === null) {
          if (segment.length) segments.push(segment);
          segment = [];
        } else segment.push(index);
      });
      if (segment.length) segments.push(segment);
      return segments.map((indices) => {
        const upper = indices.map((index) => `${x(index).toFixed(1)},${y(item.upper[index]).toFixed(1)}`).join(" L");
        const lower = [...indices].reverse().map((index) => `${x(index).toFixed(1)},${y(item.lower[index]).toFixed(1)}`).join(" L");
        return `<path d="M${upper} L${lower} Z" fill="${item.bandColor || item.color}" fill-opacity="${item.bandOpacity || 0.16}" stroke="none" clip-path="url(#${clipId})"/>`;
      }).join("");
    }).join("");
    const plot = series.map((item) => {
      let path = ""; let drawing = false;
      item.values.forEach((value, index) => {
        if (safeNumber(value) === null) { drawing = false; return; }
        if (drawing && item.step) {
          const previous = Number(item.values[index - 1]);
          path += ` L${x(index).toFixed(1)} ${y(previous).toFixed(1)} L${x(index).toFixed(1)} ${y(Number(value)).toFixed(1)}`;
        } else path += `${drawing ? " L" : " M"}${x(index).toFixed(1)} ${y(Number(value)).toFixed(1)}`;
        drawing = true;
      });
      const points = labels.length <= 12 || item.showMarkers ? item.values.map((value, index) => safeNumber(value) === null ? "" : `<circle cx="${x(index)}" cy="${y(Number(value))}" r="${labels.length > 12 ? 1.8 : 3}" fill="${item.color}"><title>${esc(item.label)} · ${esc(labels[index])}: ${percent(value)}</title></circle>`).join("") : "";
      const divergence = item.highlights ? item.values.map((value, index) => item.highlights[index] && safeNumber(value) !== null ? `<circle class="weather-divergence-point" cx="${x(index)}" cy="${y(Number(value))}" r="4"><title>Market midpoint outside illustrative model interval · ${esc(labels[index])}: ${percent(value)}</title></circle>` : "").join("") : "";
      return `<path d="${path}" fill="none" stroke="${item.color}" stroke-width="${item.width || 1.5}" ${item.dash ? `stroke-dasharray="${item.dash}"` : ""} stroke-linecap="butt" stroke-linejoin="miter" shape-rendering="geometricPrecision" clip-path="url(#${clipId})"/>${points}${divergence}`;
    }).join("");
    const legend = series.map((item) => `<span class="weather-legend-item"><i style="--series-color:${item.color};${item.dash ? `--series-dash:${item.dash}` : ""};${item.lower ? `--series-band:${item.bandColor || item.color}` : ""}"></i>${esc(item.label)}</span>`).join("");
    return `<section class="panel chart-panel weather-chart-panel">
      <div class="section-heading"><div><p class="eyebrow">Event timeline</p><h2>${esc(title)}</h2></div><span class="evidence-tag">Synthetic</span></div>
      <figure class="weather-figure">
        <svg class="data-chart weather-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(description)}">
          <title>${esc(title)}</title><desc>${esc(description)} Generated quote midpoints are shown only when the quote is simulated top-of-book and fresh. Forecast points appear only where fixture alignment checks pass.</desc>
          <defs><clipPath id="${clipId}"><rect x="${left}" y="${top}" width="${plotWidth}" height="${plotHeight}"/></clipPath></defs>
          ${grid}<line class="chart-axis" x1="${left}" y1="${top}" x2="${left}" y2="${top + plotHeight}"/><line class="chart-axis" x1="${left}" y1="${top + plotHeight}" x2="${width - right}" y2="${top + plotHeight}"/>
          ${bands}${plot}${xTicks}<text class="chart-axis-label" x="${left + plotWidth / 2}" y="${height - 8}" text-anchor="middle">${esc(axisLabel)}</text>
          <text class="chart-axis-label" transform="translate(19 ${top + plotHeight / 2}) rotate(-90)" text-anchor="middle">YES probability</text>
        </svg>
        <figcaption class="weather-legend">${legend}</figcaption>
      </figure>
      <p class="chart-caption">Lines are drawn directly between generated observations; gaps remain visible when a quote or model value is unavailable. Model fixtures are synthetic and not independent operational forecasts.</p>
    </section>`;
  }

  function cohortChart(events, state) {
    if (!events.length) return `<section class="state-panel"><h2>No events in this filter</h2><p>Change the family, location, year, or search text to see the time series.</p></section>`;
    const range = dateWindow(events, state);
    const rows = dailyAverageSeries(events).filter((row) => row.label >= range.start && row.label <= range.end);
    if (!rows.length) return `<section class="state-panel"><h2>No comparable generated points in this filter</h2><p>Missing quote or alignment values are shown as unavailable, not zero.</p></section>`;
    const families = [...new Set(rows.map((row) => row.family))];
    return `<div class="weather-family-trends">${families.map((family) => {
      const familyRows = rows.filter((row) => row.family === family);
      const series = [
        { label: "Synthetic market midpoint · event-date mean", color: marketColor, values: familyRows.map((row) => row.market), width: 1.6 },
        ...modelNames.map((label, index) => ({ label, color: modelColors[index], dash: index === 1 ? "6 4" : "", values: familyRows.map((row) => row.models[index]), width: 1.2 })),
      ];
      const labels = familyRows.map((row) => formatDateLabel(row.label));
      const xValues = familyRows.map((row) => Date.parse(`${row.label}T00:00:00Z`));
      const title = `${familyNames[family] || family} · simulated market vs weather models`;
      const chart = lineChart(title, `Event-date means for ${familyNames[family] || family} under the current location and selected time-window filters`, labels, series, "Event valid date", { xValues });
      return chart.replace("<section class=\"panel chart-panel weather-chart-panel\">", `<section class="panel chart-panel weather-chart-panel"><p class="weather-chart-count">${familyRows.length.toLocaleString()} event dates · event-level means within this family</p>`);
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
    const history = dailyMarketHistory(event);
    const modelValuesByTime = modelNames.map((_, modelIndex) => history.map((point) => point.models[modelIndex]));
    const interval = history.map((_, pointIndex) => {
      const values = modelValuesByTime.map((model) => model[pointIndex]).filter((value) => value !== null);
      if (!values.length) return { mean: null, lower: null, upper: null };
      const mean = values.reduce((sum, value) => sum + value, 0) / values.length;
      const variance = values.length > 1 ? values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (values.length - 1) : 0;
      const radius = Math.max(0.025, 1.96 * Math.sqrt(variance));
      return { mean, lower: Math.max(0, mean - radius), upper: Math.min(1, mean + radius) };
    });
    const outsideInterval = history.map((point, index) => point.mid !== null && interval[index].lower !== null && (point.mid < interval[index].lower || point.mid > interval[index].upper));
    const modelSeries = modelNames.map((label, index) => ({
      label: `${label} · daily aligned snapshot`,
      color: modelColors[index],
      dash: index === 1 ? "6 4" : "",
      values: modelValuesByTime[index],
      width: 1.5,
      step: true,
    }));
    const series = [
      { label: "Synthetic bid–ask range", color: "#ff9652", bandColor: "#ff9652", lower: history.map((point) => point.bid), upper: history.map((point) => point.ask), values: history.map(() => null), bandOpacity: 0.12 },
      { label: "Illustrative model-disagreement band", color: "#c3a8ff", bandColor: "#a88bff", lower: interval.map((point) => point.lower), upper: interval.map((point) => point.upper), values: interval.map(() => null), bandOpacity: 0.16 },
      ...modelSeries,
      { label: "Prediction-market YES implied probability", color: marketColor, width: 2, step: true, values: history.map((point) => point.mid), highlights: outsideInterval },
    ];
    const labels = history.map((point) => formatDateLabel(point.date));
    const xValues = history.map((point) => Date.parse(point.time));
    const chart = lineChart(`${meta[1]}, ${meta[2]} · ${eventDate(event)}`, "Daily synthetic prediction-market YES probability compared with weather-model probabilities from the same daily decision snapshot", labels, series, "Decision date (UTC) · latest decision snapshot each day", { xValues });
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
        ${metricCard("Latest quote anchor", percent(summary.market), "Generated YES midpoint from the last fresh fixture snapshot.")}
        ${metricCard("Aligned model mean", percent(summary.modelMean), "Mean of model fixtures passing the alignment flag.")}
        ${metricCard("Model − quote", summary.gap === null ? "Unavailable" : `${summary.gap >= 0 ? "+" : "−"}${percent(Math.abs(summary.gap))}`, "Descriptive difference, not a validated gap or edge.")}
        ${metricCard("Synthetic resolution", Number(meta[13]) === 1 ? "YES" : "NO", `Generated value ${Number(meta[12]).toFixed(2)} ${esc(meta[6])}; not an observed weather record.`)}
      </div>
      ${chart}
      <p class="chart-caption weather-event-caption">One point per UTC decision date: when multiple eligible quote snapshots exist that day, the chart uses the latest one and the model probabilities recorded in that same snapshot. Missing quote or alignment-eligible model values are left blank. Outlined markers show dates when the synthetic market midpoint sits outside the shaded model interval. The band uses cross-model fixture spread with a 2.5 percentage-point display floor; it is not statistically calibrated or a confidence interval. All values are synthetic, not observed venue data.</p>
      <section class="panel weather-snapshot-panel" aria-labelledby="weather-snapshots-title">
        <div class="section-heading"><div><p class="eyebrow">Source fixture points</p><h3 id="weather-snapshots-title">Decision snapshots and model probabilities</h3></div><span class="status-line">${points.length} snapshots · ${history.length} daily chart points · ${modelNames.length} model fixtures</span></div>
        <div class="table-scroll"><table class="weather-snapshot-table"><caption>Generated quote proxy and forecast fixture values at every decision time</caption>
          <thead><tr><th scope="col">Decision time UTC</th><th scope="col">Lead</th><th scope="col">Generated YES bid / ask</th>${modelNames.map((name) => `<th scope="col">${esc(name)} probability</th>`).join("")}</tr></thead><tbody>${rows}</tbody>
        </table></div>
      </section>
    </section>`;
  }

  function renderResults(root, data, state) {
    const cohortEvents = filteredEvents(data, state);
    const selectedWindow = dateWindow(cohortEvents, state);
    const matches = cohortEvents.filter((event) => eventDate(event) >= selectedWindow.start && eventDate(event) <= selectedWindow.end);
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
      ${cohortEvents.length ? windowControls(selectedWindow, state) : ""}
      ${selected ? eventDetail(selected) : `<section class="state-panel"><h2>No selected event in this date range</h2><p>Expand the chart window or change the filters to inspect an event.</p></section>`}
      <section class="metric-grid weather-summary-metrics" aria-label="Filtered fixture summary">${summaryMetrics(matches)}</section>
      <section aria-label="Filtered weather event timeline">${cohortChart(cohortEvents, state)}</section>
      <section class="panel weather-events-panel" aria-labelledby="weather-events-title">
        <div class="section-heading"><div><p class="eyebrow">Event register</p><h2 id="weather-events-title">Every matching event</h2></div><span class="scope-tag">${esc(familyLabel)} · ${esc(range)}</span></div>
        <p class="status-line">Select an event to inspect all of its decision-time snapshots. The table contains the full filtered event set and is paginated for readability.</p>
        ${matches.length ? `<div class="table-scroll"><table class="weather-event-table"><caption>Synthetic events with latest quote anchor and aligned-model summary</caption>
          <thead><tr><th scope="col">Event / location</th><th scope="col">Valid date</th><th scope="col">Generated condition</th><th scope="col">Generated YES midpoint</th><th scope="col">Aligned model mean</th><th scope="col">Model − market</th><th scope="col">Generated outcome</th></tr></thead><tbody>${page.rows}</tbody></table></div>
          <div class="weather-pagination"><span>${esc(range)}</span><div><button type="button" data-page="previous" ${state.page <= 0 ? "disabled" : ""}>Previous</button><span>Page ${state.page + 1} of ${page.totalPages}</span><button type="button" data-page="next" ${state.page + 1 >= page.totalPages ? "disabled" : ""}>Next</button></div></div>`
          : `<div class="state-panel"><h3>No events match these filters</h3><p>Change the family, location, year, or search text. No unavailable values are replaced with zero.</p></div>`}
      </section>`;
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
      const state = { family: "all", city: "all", year: "all", sort: "date-desc", query: "", selectedId: "", page: 0, pageSize: 25, windowDays: 90, windowStartDay: null, customRange: false, customStart: "", customEnd: "", calendarOpen: false, calendarMonth: "", calendarSelectingEnd: false };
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
      [familyControl, cityControl, yearControl, sortControl].forEach((control) => control.addEventListener("change", () => {
        if (control === familyControl || control === cityControl || control === yearControl) state.windowStartDay = null;
        update();
      }));
      let searchTimer;
      searchControl.addEventListener("input", () => {
        global.clearTimeout(searchTimer);
        searchTimer = global.setTimeout(() => update(), 140);
      });
      root.addEventListener("click", (event) => {
        const spanButton = event.target.closest("button[data-window-span]");
        if (spanButton) {
          state.customRange = false;
          state.windowDays = spanButton.dataset.windowSpan === "all" ? "all" : Number(spanButton.dataset.windowSpan);
          state.windowStartDay = null;
          state.calendarOpen = false;
          state.calendarSelectingEnd = false;
          renderResults(root, data, state);
          return;
        }
        const calendarToggle = event.target.closest("button[data-calendar-toggle]");
        if (calendarToggle) {
          const range = dateWindow(filteredEvents(data, state), state);
          state.calendarOpen = !state.calendarOpen;
          state.calendarSelectingEnd = false;
          if (state.calendarOpen) {
            const firstMonth = monthKey(range.firstDate);
            const lastMonth = monthKey(range.lastDate);
            const selectedMonth = monthKey(state.customRange ? state.customStart : range.end);
            const previousMonth = shiftMonth(selectedMonth, -1);
            state.calendarMonth = previousMonth < firstMonth ? firstMonth : previousMonth > lastMonth ? lastMonth : previousMonth;
          }
          renderResults(root, data, state);
          return;
        }
        const calendarNavigation = event.target.closest("button[data-calendar-month]");
        if (calendarNavigation && !calendarNavigation.disabled) {
          const range = dateWindow(filteredEvents(data, state), state);
          const firstMonth = monthKey(range.firstDate);
          const lastMonth = monthKey(range.lastDate);
          const next = shiftMonth(state.calendarMonth, Number(calendarNavigation.dataset.calendarMonth));
          state.calendarMonth = next < firstMonth ? firstMonth : next > lastMonth ? lastMonth : next;
          renderResults(root, data, state);
          return;
        }
        const calendarDate = event.target.closest("button[data-calendar-date]");
        if (calendarDate && !calendarDate.disabled) {
          const date = calendarDate.dataset.calendarDate;
          state.customRange = true;
          state.windowStartDay = null;
          state.windowDays = "all";
          if (!state.calendarSelectingEnd || date < state.customStart) {
            state.customStart = date;
            state.customEnd = date;
            state.calendarSelectingEnd = true;
            state.calendarMonth = monthKey(date);
          } else {
            state.customEnd = date;
            state.calendarSelectingEnd = false;
            state.calendarOpen = false;
          }
          renderResults(root, data, state);
          return;
        }
        const panButton = event.target.closest("button[data-window-pan]");
        if (panButton) {
          const range = dateWindow(filteredEvents(data, state), state);
          const shift = Math.max(1, Math.floor(range.span * 0.35));
          const nextStart = Math.max(0, Math.min(range.maxStart, state.windowStartDay + (panButton.dataset.windowPan === "right" ? shift : -shift)));
          if (state.customRange) {
            state.customStart = new Date(range.firstMs + nextStart * 86_400_000).toISOString().slice(0, 10);
            state.customEnd = new Date(range.firstMs + (nextStart + range.span - 1) * 86_400_000).toISOString().slice(0, 10);
          } else state.windowStartDay = nextStart;
          renderResults(root, data, state);
          return;
        }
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
      root.addEventListener("change", (event) => {
        if (!event.target.matches("input[data-window-start]")) return;
        const range = dateWindow(filteredEvents(data, state), state);
        const nextStart = Number(event.target.value);
        if (state.customRange) {
          state.customStart = new Date(range.firstMs + nextStart * 86_400_000).toISOString().slice(0, 10);
          state.customEnd = new Date(range.firstMs + (nextStart + range.span - 1) * 86_400_000).toISOString().slice(0, 10);
        } else state.windowStartDay = nextStart;
        renderResults(root, data, state);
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
