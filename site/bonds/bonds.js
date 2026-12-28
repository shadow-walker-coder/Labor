// Bond market page. Everything comes from data/bonds.js (written by scripts/fetch_bonds.py);
// this file only lays it out and draws the charts: lines over time and the yield curve by maturity.
// The line chart and table code follows releases/releases.js.
(function () {
  "use strict";
  const R = window.BONDS;
  const main = document.getElementById("main");
  const COLORS = ["var(--s1)", "var(--s2)", "var(--s3)", "#8a5cc2", "#b38a14"];
  const STACK = ["#c9a227", "#d4612a", "#3f8f6b", "#1f5fbf", "#8a5cc2"];
  const NS = "http://www.w3.org/2000/svg";
  const toDate = (s) => new Date(s + "T00:00:00Z");
  const esc = (t) => String(t == null ? "" : t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const monthLabel = (d) => toDate(d).toLocaleString("en-US", { month: "short", year: "numeric", timeZone: "UTC" });
  const qLabel = (d) => { const t = toDate(d); return "Q" + (Math.floor(t.getUTCMonth() / 3) + 1) + " " + t.getUTCFullYear(); };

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
  const fmt = (v, d) => (v === null || v === undefined ? "–" : (Math.abs(v) >= 1000 ? Math.round(v).toLocaleString("en-US") : v.toFixed(d)));

  function draw(host, c) {
    if (c.kind === "curve") return drawCurve(host, c);
    host.textContent = "";
    const W = Math.max(280, host.clientWidth || 560), H = Math.round(Math.min(270, Math.max(200, W * 0.48)));
    const m = { t: 12, r: 12, b: 26, l: 44 };
    const lines = c.kind === "line" ? c.series : (c.overlay || []);
    const bars = c.kind === "line" ? [] : c.series;
    const dates = [...new Set(c.series.concat(lines).flatMap((s) => s.obs.map((o) => o[0])))].sort();
    if (dates.length < 2) { host.innerHTML = '<div class="empty">Not enough data yet</div>'; return; }
    const byDate = (s) => new Map(s.obs.map((o) => [o[0], o[1]]));
    const barMaps = bars.map(byDate), lineMaps = lines.map(byDate);
    let lo = Infinity, hi = -Infinity;
    const see = (v) => { if (v !== null && v !== undefined) { lo = Math.min(lo, v); hi = Math.max(hi, v); } };
    for (const d of dates) {
      if (c.kind === "stack") {
        let pos = 0, neg = 0;
        barMaps.forEach((mp) => { const v = mp.get(d) || 0; if (v >= 0) pos += v; else neg += v; });
        see(pos); see(neg);
      } else barMaps.forEach((mp) => see(mp.get(d)));
      lineMaps.forEach((mp) => see(mp.get(d)));
    }
    if (bars.length || lo * hi < 0) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
    if (c.target !== undefined) { lo = Math.min(lo, c.target); hi = Math.max(hi, c.target); }
    const ticks = niceTicks(lo, hi, 5);
    lo = ticks[0]; hi = ticks[ticks.length - 1];
    const tickText = (t) => (Math.abs(t) >= 1000 ? t.toLocaleString("en-US") : String(+t.toFixed(2)));
    m.l = Math.max(30, 14 + Math.max(...ticks.map((t) => tickText(t).length)) * 7);
    const n = dates.length, iw = W - m.l - m.r;
    const slot = bars.length ? iw / n : iw / (n - 1);
    const x = (i) => m.l + (bars.length ? (i + 0.5) * slot : i * slot);
    const y = (v) => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b);
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": c.title }, host);
    for (const t of ticks) {
      el("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), stroke: t === 0 ? "var(--muted)" : "var(--line)", "stroke-width": t === 0 ? 1 : 0.75 }, svg);
      el("text", { x: m.l - 8, y: y(t) + 4, "text-anchor": "end" }, svg).textContent = tickText(t);
    }
    // x labels: one per year (or per few years when narrow)
    const years = [...new Set(dates.map((d) => d.slice(0, 4)))];
    const every = Math.ceil(years.length / Math.max(3, Math.floor(W / 80)));
    years.forEach((yr, k) => {
      if (k % every) return;
      const i = dates.findIndex((d) => d.startsWith(yr));
      if (i < 0 || (i === 0 && dates[0].slice(5, 7) !== "01" && years.length > 2)) return;
      el("text", { x: x(i), y: H - 8, "text-anchor": "middle" }, svg).textContent = yr;
    });
    if (c.target !== undefined) {
      el("line", { x1: m.l, x2: W - m.r, y1: y(c.target), y2: y(c.target), stroke: "var(--ink)", "stroke-dasharray": "4 4", "stroke-width": 1 }, svg);
      el("text", { x: m.l + 6, y: y(c.target) - 5, "text-anchor": "start" }, svg).textContent = c.target_label || c.target;
    }
    const bw = Math.max(1, slot * (c.kind === "stack" ? 0.78 : 0.7));
    dates.forEach((d, i) => {
      if (c.kind === "stack") {
        let pos = 0, neg = 0;
        barMaps.forEach((mp, k) => {
          const v = mp.get(d);
          if (v === undefined || v === null) return;
          const base = v >= 0 ? pos : neg, top = base + v;
          if (v >= 0) pos = top; else neg = top;
          el("rect", { x: x(i) - bw / 2, y: y(Math.max(base, top)), width: bw, height: Math.max(0.5, Math.abs(y(base) - y(top))), fill: STACK[k % STACK.length] }, svg);
        });
      } else if (bars.length) {
        const v = barMaps[0].get(d);
        if (v === undefined || v === null) return;
        el("rect", { x: x(i) - bw / 2, y: y(Math.max(v, 0)), width: bw, height: Math.max(1, Math.abs(y(v) - y(0))), rx: Math.min(2, bw / 2), fill: v < 0 ? "var(--neg)" : "var(--accent)" }, svg);
      }
    });
    lines.forEach((s, k) => {
      const mp = lineMaps[k];
      let path = "", pen = false;
      dates.forEach((d, i) => {
        const v = mp.get(d);
        if (v === undefined || v === null) { pen = false; return; }
        path += (pen ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1);
        pen = true;
      });
      const color = c.kind === "line" ? COLORS[k % COLORS.length] : "var(--ink)";
      el("path", { d: path, fill: "none", stroke: color, "stroke-width": c.kind === "line" ? 2 : 1.75, "stroke-linejoin": "round" }, svg);
      const lastI = dates.map((d) => mp.get(d)).map((v, i) => (v === undefined || v === null ? -1 : i)).filter((i) => i >= 0).pop();
      if (lastI !== undefined) el("circle", { cx: x(lastI), cy: y(mp.get(dates[lastI])), r: 3.5, fill: color, stroke: "var(--surface)", "stroke-width": 2 }, svg);
    });
    // hover
    const cross = el("line", { y1: m.t, y2: H - m.b, stroke: "var(--muted)", "stroke-width": 1, visibility: "hidden" }, svg);
    const tip = document.createElement("div");
    tip.className = "tip"; tip.hidden = true; host.appendChild(tip);
    const hit = el("rect", { x: m.l, y: m.t, width: iw, height: H - m.t - m.b, fill: "transparent" }, svg);
    const label = c.quarterly ? qLabel : monthLabel;
    const d0 = c.kind === "bars" ? 0 : 1;
    const move = (evt) => {
      const r = svg.getBoundingClientRect();
      const px = ((evt.clientX - r.left) / r.width) * W;
      const i = Math.max(0, Math.min(n - 1, Math.round(bars.length ? (px - m.l) / slot - 0.5 : (px - m.l) / slot)));
      const d = dates[i];
      cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
      const rows = [label(d)];
      lines.forEach((s, k) => rows.push(`${s.label}: ${fmt(lineMaps[k].get(d), c.kind === "bars" ? 0 : (c.decimals ?? (c.unit === "ratio" ? 2 : 1)))}`));
      bars.forEach((s, k) => rows.push(`${s.label}: ${fmt(barMaps[k].get(d), c.kind === "bars" ? d0 : 2)}`));
      tip.textContent = rows.join("\n");
      tip.hidden = false;
      tip.style.left = Math.min(Math.max((x(i) / W) * r.width, 90), r.width - 90) + "px";
      tip.style.top = (m.t / H) * r.height + 8 + "px";
      tip.style.transform = "translate(-50%, 0)";
    };
    hit.addEventListener("pointermove", move);
    hit.addEventListener("pointerdown", move);
    hit.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); tip.hidden = true; });
  }

  function keysHtml(c) {
    const items = [];
    if (c.kind === "curve") c.series.forEach((s, k) => items.push(`<span><i class="ln${k ? " dash" : ""}" style="background:${CURVE[k]}"></i>${esc(s.label)}</span>`));
    else if (c.kind === "line") c.series.forEach((s, k) => items.push(`<span><i class="ln" style="background:${COLORS[k % COLORS.length]}"></i>${esc(s.label)}</span>`));
    else {
      c.series.forEach((s, k) => items.push(`<span><i style="background:${c.kind === "stack" ? STACK[k % STACK.length] : "var(--accent)"}"></i>${esc(s.label)}</span>`));
      (c.overlay || []).forEach((s) => items.push(`<span><i class="ln" style="background:var(--ink)"></i>${esc(s.label)}</span>`));
    }
    return items.length > 1 || c.kind !== "line" ? `<div class="keys">${items.join("")}</div>` : "";
  }

  function tableHtml(t, tone) {
    let group = null;
    const body = t.rows.map((r) => {
      let head = "";
      if (r.group && r.group !== group) { group = r.group; head = `<tr class="grp"><td colspan="${t.columns.length + 1}">${esc(group)}</td></tr>`; }
      const cells = r.cells.map((v, i) => {
        const cls = tone && v !== null ? (v > 0 ? "up" : v < 0 ? "down" : "") : "";
        const d = (t.decimals || [])[i] ?? 1;
        const sg = Array.isArray(t.signed) ? t.signed[i] : t.signed;
        return `<td class="${cls}">${v === null ? "–" : (v > 0 && sg ? "+" : "") + fmt(v, d)}</td>`;
      }).join("");
      return head + `<tr><td>${esc(r.label)}</td>${cells}</tr>`;
    }).join("");
    return `<div class="tbl-wrap"><h3>${esc(t.title)}</h3><table class="tbl${tone ? "" : " plain"}"><thead><tr><th></th>${t.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table>` +
      (t.note ? `<p class="tbl-note">${esc(t.note)}</p>` : "") + "</div>";
  }

  // Yield curve: maturities along the x axis, one line per date (the newest solid, older ones dashed).
  const CURVE = ["var(--accent)", "var(--brand)", "var(--muted)"];
  function drawCurve(host, c) {
    host.textContent = "";
    const W = Math.max(280, host.clientWidth || 560), H = Math.round(Math.min(270, Math.max(200, W * 0.48)));
    const m = { t: 12, r: 14, b: 26, l: 40 };
    const vals = c.series.flatMap((s) => s.values).filter((v) => v !== null && v !== undefined);
    if (!vals.length) { host.innerHTML = '<div class="empty">Not enough data yet</div>'; return; }
    const pad = (Math.max(...vals) - Math.min(...vals)) * 0.1 || 0.5;
    const ticks = niceTicks(Math.min(...vals) - pad, Math.max(...vals) + pad, 5);
    const lo = ticks[0], hi = ticks[ticks.length - 1], n = c.x.length;
    const x = (i) => m.l + (i / (n - 1)) * (W - m.l - m.r);
    const y = (v) => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b);
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": c.title }, host);
    for (const t of ticks) {
      el("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), stroke: "var(--line)", "stroke-width": 0.75 }, svg);
      el("text", { x: m.l - 8, y: y(t) + 4, "text-anchor": "end" }, svg).textContent = String(+t.toFixed(2));
    }
    c.x.forEach((lab, i) => { if (W > 420 || i % 2 === 0 || i === n - 1) el("text", { x: x(i), y: H - 8, "text-anchor": "middle" }, svg).textContent = lab; });
    c.series.slice().reverse().forEach((s, rk) => {
      const k = c.series.length - 1 - rk;
      let path = "", pen = false;
      s.values.forEach((v, i) => {
        if (v === null || v === undefined) { pen = false; return; }
        path += (pen ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1); pen = true;
      });
      el("path", { d: path, fill: "none", stroke: CURVE[k], "stroke-width": k ? 1.6 : 2.6, "stroke-dasharray": k ? "5 4" : "none", "stroke-linejoin": "round" }, svg);
      if (!k) s.values.forEach((v, i) => { if (v !== null) el("circle", { cx: x(i), cy: y(v), r: 3.2, fill: "var(--surface)", stroke: CURVE[0], "stroke-width": 2 }, svg); });
    });
    const cross = el("line", { y1: m.t, y2: H - m.b, stroke: "var(--muted)", "stroke-width": 1, visibility: "hidden" }, svg);
    const tip = document.createElement("div");
    tip.className = "tip"; tip.hidden = true; host.appendChild(tip);
    const hit = el("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: "transparent" }, svg);
    const move = (evt) => {
      const r = svg.getBoundingClientRect();
      const px = ((evt.clientX - r.left) / r.width) * W;
      const i = Math.max(0, Math.min(n - 1, Math.round(((px - m.l) / (W - m.l - m.r)) * (n - 1))));
      cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
      tip.textContent = [c.x[i] + " Treasury"].concat(c.series.map((s) => `${s.label}: ${fmt(s.values[i], 2)}%`)).join("\n");
      tip.hidden = false;
      tip.style.left = Math.min(Math.max((x(i) / W) * r.width, 100), r.width - 100) + "px";
      tip.style.top = (m.t / H) * r.height + 8 + "px";
      tip.style.transform = "translate(-50%, 0)";
    };
    hit.addEventListener("pointermove", move);
    hit.addEventListener("pointerdown", move);
    hit.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); tip.hidden = true; });
  }

  const TONE = { good: "Calm", watch: "Elevated", concern: "Stressed", info: "" };
  const safeUrl = (u) => (/^https:\/\//.test(u || "") ? u : "");
  const link = (label, url) => (safeUrl(url) ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(label)}</a>` : esc(label));
  const dayLabel = (d) => toDate(d).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });

  function stressSection() {
    const v = R.verdict || {};
    const tiles = (R.gauges || []).map((g) =>
      `<div class="gauge"><div class="g-top"><span class="g-name">${esc(g.name)}</span>${(g.label || TONE[g.tone]) ? `<span class="tag ${esc(g.tone)}">${esc(g.label || TONE[g.tone])}</span>` : ""}</div>` +
      `<div class="g-val">${esc(g.value)}</div><p>${esc(g.note)}</p><div class="src">${esc(g.src)} · ${esc(g.when)}</div></div>`).join("");
    const sec = document.createElement("section");
    sec.className = "sec"; sec.id = "stress";
    sec.innerHTML = `<header class="sec-head"><h2>Stress gauges</h2><p>Where the bond market stands right now. Each reading rewrites itself when new data lands.</p></header>` +
      (v.head ? `<div class="verdict ${esc(v.tone)}"><span class="tag ${esc(v.tone)}">${TONE[v.tone] || ""}</span><div><h3>${esc(v.head)}</h3><p>${esc(v.text)}</p></div></div>` : "") +
      `<div class="gauges">${tiles}</div>`;
    return sec;
  }

  function deskSection() {
    const D = R.desk;
    if (!D || !D.as_of) return null;
    const sec = document.createElement("section");
    sec.className = "sec"; sec.id = "desk";
    const asOf = toDate(D.as_of).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
    const iss = (D.issuance || []).map((t) => `<div class="gauge"><div class="g-top"><span class="g-name">${esc(t.name)}</span></div><div class="g-val">${esc(t.value)}</div><p>${esc(t.note)}</p><div class="src">${link(t.src, t.url)}</div></div>`).join("");
    const deals = (D.deals || []).map((r) => `<tr class="${r.grade === "hy" ? "hy" : "ig"}"><td>${esc(r.date)}</td><td>${esc(r.issuer)}</td><td>${esc(r.deal)}</td><td>${esc(r.size)}</td><td>${esc(r.why)}</td></tr>`).join("");
    const news = (D.headlines || []).map((h) => `<article><time>${esc(dayLabel(h.date))}</time><div><h4>${esc(h.head)}</h4><p>${esc(h.text)}</p>` +
      `<div class="n-tag"><span class="tag ${esc(h.tone === "info" ? "" : h.tone)}">${esc(h.tag)}</span>${link(h.src, h.url)}</div></div></article>`).join("");
    const pc = (D.private_credit || []).map((r) => `<tr><td>${esc(r.name)}</td><td>${esc(r.value)}</td><td>${esc(r.detail)}</td><td>${link(r.src, r.url)}</td></tr>`).join("");
    const clo = (D.clo_watch || []).map((r) => `<li>${esc(r.text)}${r.url ? ` (${link(r.src, r.url)})` : ""}</li>`).join("");
    sec.innerHTML = `<header class="sec-head"><h2>Market notes</h2><p>Deals, headlines and private credit, kept by hand. Last updated ${esc(asOf)}.</p></header>` +
      `<p class="desk-note">${esc(D.note)}</p>` +
      `<h3 class="sub">Who's borrowing</h3><div class="gauges">${iss}</div>` +
      `<div class="tbl-wrap"><h3>Notable recent deals</h3><table class="tbl plain deals"><thead><tr><th>When</th><th>Issuer</th><th>Deal</th><th>Size</th><th>Why it matters</th></tr></thead><tbody>${deals}</tbody></table>` +
      `<p class="tbl-note">Blue rule: investment grade. Red rule: high yield. Reported by ${(D.deals_src || []).map((s) => link(s.label, s.url)).join(" and ")}; not checked against final terms.</p></div>` +
      `<h3 class="sub">Credit headlines</h3><div class="news">${news}</div>` +
      `<div class="brief pc"><div class="tbl-wrap"><h3>Private credit: the pressure point of 2026</h3><table class="tbl plain deals"><thead><tr><th>Indicator</th><th>Latest</th><th>Detail</th><th>Source</th></tr></thead><tbody>${pc}</tbody></table>` +
      `<p class="tbl-note">Default rates differ a lot depending on who counts and how, so compare each one with itself over time.</p></div>` +
      `<div class="writeup"><div class="kicker"><b>CLOs to watch</b></div><ul class="plain-list">${clo}</ul></div></div>`;
    return sec;
  }

  function render() {
    if (!R) { main.innerHTML = '<div class="empty">Data is on its way.</div>'; return; }
    document.getElementById("updated").textContent = "Updated " + toDate(R.updated).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
    main.appendChild(stressSection());
    const charts = [];
    for (const s of R.sections) {
      const sec = document.createElement("section");
      sec.className = "sec"; sec.id = s.key;
      const [lead, ...rest] = s.charts;
      sec.innerHTML = `<header class="sec-head"><h2>${esc(s.title)}</h2><p>${esc(s.dek)}</p></header>` +
        `<div class="brief"><div class="writeup"><div class="kicker"><b>${esc(s.ref_label)}</b><span>Analysis: Macro Moonshot</span></div>` +
        `<ul>${s.text.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` +
        (safeUrl(s.link) ? `<a class="more" href="${esc(s.link)}" target="_blank" rel="noopener">${esc(s.link_label || "Source")} →</a>` : "") + `</div>` +
        (lead ? cardHtml(lead, s, 0) : "") + `</div>` +
        `<div class="cards">${rest.map((c, i) => cardHtml(c, s, i + 1)).join("")}</div>` +
        s.tables.map((t) => tableHtml(t, false)).join("");
      main.appendChild(sec);
      s.charts.forEach((c, i) => charts.push([sec.querySelector(`[data-chart="${s.key}-${i}"]`), c]));
    }
    const desk = deskSection();
    if (desk) main.appendChild(desk);
    const nav = document.getElementById("sections-nav");
    nav.innerHTML = [["stress", "Stress gauges"]].concat(R.sections.map((s) => [s.key, s.title]))
      .concat(desk ? [["desk", "Market notes"]] : []).concat([["primer", "IG vs junk"], ["links", "Live data"]])
      .map(([k, t]) => `<a href="#${esc(k)}">${esc(t)}</a>`).join("");
    const drawAll = () => charts.forEach(([host, c]) => host && draw(host, c));
    drawAll();
    let w = window.innerWidth;
    window.addEventListener("resize", () => { if (Math.abs(window.innerWidth - w) > 20) { w = window.innerWidth; drawAll(); } });
    spy();
  }

  function cardHtml(c, s, i) {
    return `<article class="card"><div class="card-head"><h3>${esc(c.title)}</h3><span class="meta">${esc(c.unit)}</span></div>` +
      keysHtml(c) + `<div class="chart" data-chart="${s.key}-${i}"></div>` +
      (c.note ? `<p class="chart-note">${esc(c.note)}</p>` : "") +
      `<div class="src">Source: ${esc(c.source || s.agency)} · Chart: Macro Moonshot</div></article>`;
  }

  function spy() {
    const links = [...document.querySelectorAll("#sections-nav a")];
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.isIntersecting) links.forEach((a) => a.classList.toggle("on", a.getAttribute("href") === "#" + e.target.id));
    }, { rootMargin: "-40% 0px -55% 0px" });
    document.querySelectorAll("section.sec").forEach((s) => io.observe(s));
  }

  render();
})();
