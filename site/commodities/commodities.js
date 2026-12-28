// Commodities & metals page. Data comes from data/commodities.js (written by scripts/fetch_commodities.py
// from the World Bank's monthly prices plus the hand-kept data/outlook.json); this file lays it out and
// draws the charts. Chart and table code follows releases/releases.js and bonds/bonds.js.
(function () {
  "use strict";
  const C = window.COMMODITIES;
  const main = document.getElementById("main");
  const NS = "http://www.w3.org/2000/svg";
  const toDate = (s) => new Date(s + "T00:00:00Z");
  const esc = (t) => String(t == null ? "" : t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const monthLabel = (d) => toDate(d).toLocaleString("en-US", { month: "short", year: "numeric", timeZone: "UTC" });
  const longMonth = (d) => toDate(d).toLocaleString("en-US", { month: "long", year: "numeric", timeZone: "UTC" });
  const safeUrl = (u) => (/^https:\/\//.test(u || "") ? u : "");
  const money = (v, d) => (v === null || v === undefined ? "–" : "$" + v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }));
  const signed = (v) => (v === null || v === undefined ? "–" : (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(1) + "%");
  const cls = (v) => (v === null || v === undefined || Math.abs(v) < 0.05 ? "" : v > 0 ? "up" : "down");
  let range = 10;

  function el(tag, attrs, parent) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  function niceTicks(lo, hi, count) {
    if (lo === hi) { lo -= 1; hi += 1; }
    const raw = (hi - lo) / count, mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 2, 2.5, 5, 10].map((s) => s * mag).find((s) => s >= raw);
    const out = [];
    for (let t = Math.floor(lo / step) * step; t <= hi + step * 0.5; t += step) out.push(+t.toFixed(6));
    if (out[out.length - 1] < hi) out.push(out[out.length - 1] + step);
    return out;
  }

  function cite(n) {
    if (!n.src) return "";
    return `<span class="cite">${safeUrl(n.url) ? `<a href="${esc(n.url)}" target="_blank" rel="noopener">${esc(n.src)}</a>` : esc(n.src)}</span>`;
  }
  const note = (n) => `<li>${n.forecast ? '<span class="fc-tag">Forecast</span>' : ""}${esc(n.text)}${cite(n)}</li>`;

  // Monthly price line on a time axis, with the World Bank's annual forecasts as dashed points at mid-year.
  function draw(host, m) {
    host.textContent = "";
    const last = m.obs[m.obs.length - 1][0];
    const fromYear = range ? +last.slice(0, 4) - range + 1 : 0;
    const obs = m.obs.filter((o) => !range || +o[0].slice(0, 4) >= fromYear);
    const fc = Object.entries(m.forecast || {}).filter(([y]) => toDate(y + "-07-01") > toDate(last)).map(([y, v]) => [y + "-07-01", v]);
    if (obs.length < 2) { host.innerHTML = '<div class="empty">Not enough data yet</div>'; return; }
    const W = Math.max(280, host.clientWidth || 560), H = Math.round(Math.min(270, Math.max(200, W * 0.48)));
    const mg = { t: 12, r: 14, b: 26, l: 44 };
    const all = obs.concat(fc);
    const t0 = toDate(all[0][0]).getTime(), t1 = toDate(all[all.length - 1][0]).getTime();
    const vals = all.map((o) => o[1]);
    const ticks = niceTicks(Math.min(...vals) * 0.97, Math.max(...vals) * 1.02, 5);
    const lo = ticks[0], hi = ticks[ticks.length - 1];
    const tickText = (t) => (Math.abs(t) >= 1000 ? t.toLocaleString("en-US") : String(+t.toFixed(2)));
    mg.l = Math.max(30, 14 + Math.max(...ticks.map((t) => tickText(t).length)) * 7);
    const x = (d) => mg.l + ((toDate(d).getTime() - t0) / (t1 - t0 || 1)) * (W - mg.l - mg.r);
    const y = (v) => mg.t + (1 - (v - lo) / (hi - lo)) * (H - mg.t - mg.b);
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${m.name} price, ${m.unit}` }, host);
    for (const t of ticks) {
      el("line", { x1: mg.l, x2: W - mg.r, y1: y(t), y2: y(t), stroke: "var(--line)", "stroke-width": 0.75 }, svg);
      el("text", { x: mg.l - 8, y: y(t) + 4, "text-anchor": "end" }, svg).textContent = tickText(t);
    }
    const y0 = toDate(all[0][0]).getUTCFullYear(), y1 = toDate(all[all.length - 1][0]).getUTCFullYear();
    const every = Math.max(1, Math.ceil((y1 - y0 + 1) / Math.max(3, Math.floor(W / 70))));
    for (let yr = y0 + 1; yr <= y1; yr++) {
      if ((yr - y0) % every) continue;
      el("text", { x: x(yr + "-01-01"), y: H - 8, "text-anchor": "middle" }, svg).textContent = yr;
    }
    // forecast: dashed from the last month through the annual points
    if (fc.length) {
      const pts = [obs[obs.length - 1]].concat(fc);
      el("path", { d: pts.map((p, i) => (i ? "L" : "M") + x(p[0]).toFixed(1) + " " + y(p[1]).toFixed(1)).join(""), fill: "none", stroke: "var(--brand)", "stroke-width": 1.6, "stroke-dasharray": "5 4" }, svg);
      fc.forEach((p) => el("circle", { cx: x(p[0]), cy: y(p[1]), r: 3.5, fill: "var(--surface)", stroke: "var(--brand)", "stroke-width": 2 }, svg));
    }
    el("path", { d: obs.map((o, i) => (i ? "L" : "M") + x(o[0]).toFixed(1) + " " + y(o[1]).toFixed(1)).join(""), fill: "none", stroke: "var(--s1)", "stroke-width": 2, "stroke-linejoin": "round" }, svg);
    const lp = obs[obs.length - 1];
    el("circle", { cx: x(lp[0]), cy: y(lp[1]), r: 3.5, fill: "var(--s1)", stroke: "var(--surface)", "stroke-width": 2 }, svg);
    // hover
    const cross = el("line", { y1: mg.t, y2: H - mg.b, stroke: "var(--muted)", "stroke-width": 1, visibility: "hidden" }, svg);
    const tip = document.createElement("div");
    tip.className = "tip"; tip.hidden = true; host.appendChild(tip);
    const hit = el("rect", { x: mg.l, y: mg.t, width: W - mg.l - mg.r, height: H - mg.t - mg.b, fill: "transparent" }, svg);
    const pts = obs.map((o) => [o, false]).concat(fc.map((o) => [o, true]));
    const move = (evt) => {
      const r = svg.getBoundingClientRect();
      const px = ((evt.clientX - r.left) / r.width) * W;
      let best = pts[0], bd = Infinity;
      for (const p of pts) { const d = Math.abs(x(p[0][0]) - px); if (d < bd) { bd = d; best = p; } }
      const [o, isFc] = best;
      cross.setAttribute("x1", x(o[0])); cross.setAttribute("x2", x(o[0])); cross.setAttribute("visibility", "visible");
      tip.textContent = isFc ? `${o[0].slice(0, 4)} average, World Bank forecast\n${money(o[1], m.decimals)}` : `${monthLabel(o[0])}\n${money(o[1], m.decimals)}`;
      tip.hidden = false;
      tip.style.left = Math.min(Math.max((x(o[0]) / W) * r.width, 90), r.width - 90) + "px";
      tip.style.top = (mg.t / H) * r.height + 8 + "px";
      tip.style.transform = "translate(-50%, 0)";
    };
    hit.addEventListener("pointermove", move);
    hit.addEventListener("pointerdown", move);
    hit.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); tip.hidden = true; });
  }

  function tile(m) {
    const s = m.stats;
    return `<a class="tile" href="#m-${esc(m.key)}"><span class="t-name">${esc(m.name)}</span><span class="t-val">${money(s.value, m.decimals)}</span>` +
      `<span class="t-unit">${esc(m.unit)} · ${esc(monthLabel(s.date))} avg</span>` +
      `<span class="t-chg"><span>1M <b class="${cls(s.m1)}">${signed(s.m1)}</b></span><span>YTD <b class="${cls(s.ytd)}">${signed(s.ytd)}</b></span><span>1Y <b class="${cls(s.y1)}">${signed(s.y1)}</b></span></span></a>`;
  }

  function pictureSection(O) {
    const v = C.verdict || {};
    const keys = ["gold", "silver", "platinum", "copper", "aluminum"];
    const sec = document.createElement("section");
    sec.className = "sec"; sec.id = "picture";
    sec.innerHTML = `<header class="sec-head"><h2>The big picture</h2><p>Where the key metals stand, from the latest monthly averages. The headline rewrites itself when new prices land.</p></header>` +
      (v.head ? `<div class="verdict ${esc(v.tone)}"><div><h3>${esc(v.head)}</h3><p>${esc(v.text)}</p></div></div>` : "") +
      `<div class="tiles">${keys.map((k) => tile(C.metals[k])).join("")}</div>` +
      `<ul class="facts">${(O.big_picture || []).map((n) => `<li>${esc(n.text)} ${n.energy_link ? '<a href="../index.html#energy">See Energy →</a> ' : ""}${cite(n)}</li>`).join("")}</ul>`;
    return sec;
  }

  const HORIZONS = [["short", "Short term", "Next few months"], ["mid", "Mid term", "2027 to 2028"], ["long", "Long term", "Into the 2030s"]];

  function metalBlock(m, view) {
    const s = m.stats;
    const div = document.createElement("div");
    div.className = "metal"; div.id = "m-" + m.key;
    const O = C.outlook;
    const now = (m.auto || []).map((t, i) => (i ? { text: t, forecast: true, src: "World Bank CMO, " + O.wb_forecast_label, url: O.wb_forecast_url }
      : { text: t, src: "World Bank monthly prices", url: C.source_url }));
    now.splice(1, 0, ...(view.now || []));
    div.innerHTML = `<h3>${esc(m.name)}<span>${money(s.value, m.decimals)} · ${esc(monthLabel(s.date))} average</span></h3>` +
      `<div class="brief"><div class="writeup"><div class="kicker"><b>What's happening</b><span>Analysis: Macro Moonshot</span></div>` +
      `<ul>${now.map((n, i) => (i ? note(n) : `<li>${esc(n.text)}</li>`)).join("")}</ul></div>` +
      `<article class="card"><div class="card-head"><h3>${esc(m.name)} price</h3><span class="meta">${esc(m.unit)}</span></div>` +
      `<div class="chart" data-metal="${esc(m.key)}"></div>` +
      `<p class="chart-note">Monthly averages. Dashed: World Bank forecast of the annual average (${esc(C.outlook.wb_forecast_label)}).</p>` +
      `<div class="src">Source: World Bank · Chart: Macro Moonshot</div></article></div>` +
      `<div class="horizons">${HORIZONS.map(([k, t, sub]) => (view[k] && view[k].length ? `<div class="horizon ${k}"><h4>${t}<span>${sub}</span></h4><ul>${view[k].map(note).join("")}</ul></div>` : "")).join("")}</div>`;
    return div;
  }

  function groupSection(id, title, dek, keys, extra) {
    const sec = document.createElement("section");
    sec.className = "sec"; sec.id = id;
    sec.innerHTML = `<header class="sec-head"><h2>${esc(title)}</h2><p>${esc(dek)}</p></header>`;
    keys.forEach((k) => sec.appendChild(metalBlock(C.metals[k], C.outlook.views[k] || {})));
    if (extra) sec.insertAdjacentHTML("beforeend", extra);
    return sec;
  }

  function othersTable(keys) {
    const rows = keys.map((k) => {
      const m = C.metals[k], s = m.stats, f = m.forecast || {};
      const gap = f["2027"] ? (f["2027"] / s.value - 1) * 100 : null;
      return `<tr><td>${esc(m.name)}</td><td>${money(s.value, m.decimals)}</td><td class="${gap === null ? "" : ""}">${signed(s.m1)}</td><td>${signed(s.ytd)}</td><td>${signed(s.y1)}</td>` +
        `<td>${money(f["2027"], m.decimals)}</td><td>${signed(gap)}</td></tr>`;
    }).join("");
    return `<div class="tbl-wrap"><h3>Other industrial metals</h3><table class="tbl plain"><thead><tr><th></th><th>${esc(monthLabel(C.metals.gold.stats.date))} avg</th><th>1 month</th><th>Since Dec</th><th>1 year</th><th>2027 forecast</th><th>Forecast vs latest</th></tr></thead><tbody>${rows}</tbody></table>` +
      `<p class="tbl-note">Base metals in $ per metric ton, iron ore in $ per dry metric ton. Forecasts: World Bank, ${esc(C.outlook.wb_forecast_label)}.</p></div>` +
      (C.outlook.others_note ? `<p class="others-note">${esc(C.outlook.others_note)}</p>` : "");
  }

  function forecastSection(keys) {
    const O = C.outlook;
    const rows = keys.map((k) => {
      const m = C.metals[k], f = m.forecast || {}, v = m.stats.value;
      const g = (y) => (f[y] ? (f[y] / v - 1) * 100 : null);
      return `<tr><td>${esc(m.name)}</td><td>${money(f["2025"], m.decimals)}</td><td>${money(f["2026"], m.decimals)}</td><td>${money(v, m.decimals)}</td>` +
        `<td>${money(f["2027"], m.decimals)}</td><td>${money(f["2028"], m.decimals)}</td><td>${signed(g("2027"))}</td></tr>`;
    }).join("");
    const sec = document.createElement("section");
    sec.className = "sec"; sec.id = "forecasts";
    sec.innerHTML = `<header class="sec-head"><h2>Forecasts side by side</h2><p>The World Bank's annual-average forecasts next to the latest monthly price. A big gap means either prices move toward the forecast or the forecast gets revised.</p></header>` +
      `<div class="tbl-wrap"><h3>World Bank price forecasts (${esc(O.wb_forecast_label)})</h3><table class="tbl plain"><thead><tr><th></th><th>2025 actual</th><th>2026 forecast</th><th>Latest (${esc(monthLabel(C.metals.gold.stats.date))})</th><th>2027 forecast</th><th>2028 forecast</th><th>2027 vs latest</th></tr></thead><tbody>${rows}</tbody></table>` +
      `<p class="tbl-note">${esc(O.wb_forecast_note)} ${safeUrl(O.wb_forecast_url) ? `<a href="${esc(O.wb_forecast_url)}" target="_blank" rel="noopener">Forecast table (PDF)</a>.` : ""} These are the World Bank's projections, not Macro Moonshot's, and not investment advice.</p></div>`;
    return sec;
  }

  function energySection() {
    const b = C.metals.brent;
    if (!b) return null;
    const sec = document.createElement("section");
    sec.className = "sec"; sec.id = "energy";
    sec.innerHTML = `<header class="sec-head"><h2>Energy</h2><p>Oil and gasoline have their own section on the home page, refreshed every weekday.</p></header>` +
      `<div class="energy-link"><p>${esc(b.auto[0])} ${esc(b.auto[1] || "")}</p><a class="go" href="../index.html#energy">Energy charts →</a></div>`;
    return sec;
  }

  function linksSection(O) {
    const sec = document.createElement("section");
    sec.className = "sec"; sec.id = "links";
    sec.innerHTML = `<header class="sec-head"><h2>Live prices and research</h2><p>Daily exchange prices are licensed and can't be republished here. These free pages carry them, along with the research behind the outlooks above.</p></header>` +
      `<div class="links">${(O.links || []).filter((l) => safeUrl(l.url)).map((l) => `<a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.label)}<span>${esc(l.sub)}</span></a>`).join("")}</div>`;
    return sec;
  }

  function render() {
    if (!C) { main.innerHTML = '<div class="empty">Data is on its way.</div>'; return; }
    const O = C.outlook;
    document.getElementById("updated").textContent = "Prices through " + longMonth(C.metals.gold.stats.date) + " · notes " +
      toDate(O.as_of).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
    const secs = [
      pictureSection(O),
      groupSection("precious", "Precious metals", "Gold, silver and platinum: bought as a store of value as much as for use, so interest rates, the dollar and fear move them most.", ["gold", "silver", "platinum"]),
      groupSection("industrial", "Industrial metals", "Copper, aluminum and the rest of the base metals: priced on factory, construction and power-grid demand, and on how fast mines can keep up.", ["copper", "aluminum"],
        othersTable(["nickel", "zinc", "tin", "lead", "iron_ore"])),
      forecastSection(["gold", "silver", "platinum", "copper", "aluminum", "nickel", "zinc", "tin", "lead", "iron_ore"]),
      energySection(),
      linksSection(O),
    ].filter(Boolean);
    secs.forEach((s) => main.appendChild(s));
    document.getElementById("sections-nav").innerHTML = [["picture", "Big picture"], ["precious", "Precious metals"], ["industrial", "Industrial metals"], ["forecasts", "Forecasts"], ["energy", "Energy"], ["links", "Live prices"]]
      .map(([k, t]) => `<a href="#${k}">${t}</a>`).join("");
    const drawAll = () => document.querySelectorAll("[data-metal]").forEach((h) => draw(h, C.metals[h.dataset.metal]));
    drawAll();
    document.querySelectorAll("[data-range]").forEach((b) => b.addEventListener("click", () => {
      range = +b.dataset.range;
      document.querySelectorAll("[data-range]").forEach((o) => o.setAttribute("aria-pressed", String(o === b)));
      drawAll();
    }));
    let w = window.innerWidth;
    window.addEventListener("resize", () => { if (Math.abs(window.innerWidth - w) > 20) { w = window.innerWidth; drawAll(); } });
    const links = [...document.querySelectorAll("#sections-nav a")];
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.isIntersecting) links.forEach((a) => a.classList.toggle("on", a.getAttribute("href") === "#" + e.target.id));
    }, { rootMargin: "-40% 0px -55% 0px" });
    document.querySelectorAll("section.sec").forEach((s) => io.observe(s));
  }

  render();
})();
