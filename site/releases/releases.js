// Release deep dives. Everything comes from data/releases.js (written by scripts/fetch_releases.py);
// this file only lays it out and draws the charts: lines, bars with an average line, and stacked bars.
(function () {
  "use strict";
  const R = window.RELEASES;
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
    if (c.kind === "line") c.series.forEach((s, k) => items.push(`<span><i class="ln" style="background:${COLORS[k % COLORS.length]}"></i>${esc(s.label)}</span>`));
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
        const zero = v !== null && Math.abs(v) < 0.5 * Math.pow(10, -d);
        return `<td class="${zero ? "" : cls}">${v === null ? "–" : zero ? (0).toFixed(d) : (v > 0 && t.signed ? "+" : "") + fmt(v, d)}</td>`;
      }).join("");
      return head + `<tr><td>${esc(r.label)}</td>${cells}</tr>`;
    }).join("");
    return `<div class="tbl-wrap"><h3>${esc(t.title)}</h3><table class="tbl${tone ? "" : " plain"}"><thead><tr><th></th>${t.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table>` +
      (t.note ? `<p class="tbl-note">${esc(t.note)}</p>` : "") + "</div>";
  }

  function render() {
    if (!R) { main.innerHTML = '<div class="empty">Data is on its way.</div>'; return; }
    document.getElementById("updated").textContent = "Updated " + toDate(R.updated).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
    const nav = document.getElementById("sections-nav");
    nav.innerHTML = R.sections.map((s) => `<a href="#${esc(s.key)}">${esc(s.title)}</a>`).join("");
    const charts = [];
    for (const s of R.sections) {
      const sec = document.createElement("section");
      sec.className = "sec"; sec.id = s.key;
      const [lead, ...rest] = s.charts;
      const headline = s.headline || s.text[0];
      const bullets = s.headline ? s.text : s.text.slice(1);
      sec.innerHTML = `<header class="sec-head"><h2>${esc(s.title)}</h2><p>${esc(s.dek)}</p></header>` +
        `<div class="brief"><div class="writeup"><div class="kicker"><b>Latest release</b><span>${s.key === "gdp" ? "Quarter" : "Data for"} ${esc(s.ref_label)} · Source: ${esc(s.agency)} · Analysis: Macro Moonshot</span></div>` +
        `<h3 class="takeaway">${esc(headline)}</h3>` +
        `<ul>${bullets.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` +
        `<a class="more" href="${esc(s.link)}" target="_blank" rel="noopener">The ${esc(s.agency)}'s release →</a></div>` +
        (lead ? cardHtml(lead, s, 0) : "") + `</div>` +
        `<div class="cards">${rest.map((c, i) => cardHtml(c, s, i + 1)).join("")}</div>` +
        s.tables.map((t) => tableHtml(t, t.tone || s.key === "cpi")).join("");
      main.appendChild(sec);
      s.charts.forEach((c, i) => charts.push([sec.querySelector(`[data-chart="${s.key}-${i}"]`), c]));
    }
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
      `<div class="src">Source: ${esc(s.agency)} · Chart: Macro Moonshot</div></article>`;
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
