// "AI and young workers" feature: the live panel at the top. Reads window.MACRO_DATA (../data/series.js,
// refreshed every weekday) and writes tiles, a chart and one sentence from the newest numbers, so nothing
// here goes stale. The story below the panel is hand-written and dated.
(function () {
  "use strict";
  const D = window.MACRO_DATA;
  if (!D) return;
  const NS = "http://www.w3.org/2000/svg";
  const toDate = (s) => new Date(s + "T00:00:00Z");
  const monthLabel = (d) => toDate(d).toLocaleString("en-US", { month: "long", year: "numeric", timeZone: "UTC" });
  const shortMonth = (d) => toDate(d).toLocaleString("en-US", { month: "short", year: "numeric", timeZone: "UTC" });
  const X = D.extras || {};
  const unrate = (() => {
    const c = (D.series || []).find((s) => s.key === "UNRATE");
    return c ? c.lines[0].obs.filter((o) => o[1] !== null) : [];
  })();
  const clean = (a) => (a || []).filter((o) => o && o[1] !== null && o[1] !== undefined);
  const young = clean(X.UNRATE_20_24), grads = clean(X.UNRATE_COLLEGE), tech = clean(X.TECH_JOBS);
  if (!unrate.length || !young.length) return;

  const last = (a) => a[a.length - 1];
  const avg3 = (a, back = 0) => { const s = a.slice(a.length - 3 - back, a.length - back); return s.reduce((t, o) => t + o[1], 0) / s.length; };
  // value about n months before the newest reading (skips gaps such as the missing October 2025 survey)
  const monthsBack = (a, n) => {
    const t = toDate(last(a)[0]); t.setUTCMonth(t.getUTCMonth() - n);
    const iso = t.toISOString().slice(0, 10);
    return a.filter((o) => o[0] <= iso).pop();
  };
  const signedPts = (v) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(1)} pts`;

  // ---------- tiles ----------
  const tiles = [];
  const uL = last(unrate), u12 = monthsBack(unrate, 12);
  tiles.push(["Unemployment, everyone", `${uL[1].toFixed(1)}%`, u12 ? `${signedPts(uL[1] - u12[1])} vs. a year ago` : ""]);
  const y3 = avg3(young), y3a = young.length > 15 ? avg3(young, 12) : null;
  tiles.push(["Ages 20 to 24", `${y3.toFixed(1)}%`, `3-month average${y3a !== null ? `, ${signedPts(y3 - y3a)} vs. a year ago` : ""}`]);
  if (grads.length > 15) {
    const g3 = avg3(grads), g3a = avg3(grads, 12);
    tiles.push(["College grads, 25+", `${g3.toFixed(1)}%`, `3-month average, ${signedPts(g3 - g3a)} vs. a year ago`]);
  }
  let techYoY = null;
  if (tech.length > 13) {
    const t12 = monthsBack(tech, 12);
    techYoY = (last(tech)[1] / t12[1] - 1) * 100;
    tiles.push(["Computer systems design jobs", `${techYoY >= 0 ? "+" : "−"}${Math.abs(techYoY).toFixed(1)}%`, "vs. a year ago"]);
  }
  const host = document.getElementById("tiles");
  tiles.forEach(([label, value, note]) => {
    const d = document.createElement("div");
    d.className = "tile";
    const l = document.createElement("span"); l.className = "tl"; l.textContent = label;
    const v = document.createElement("b"); v.textContent = value;
    const n = document.createElement("span"); n.className = "tn"; n.textContent = note;
    d.append(l, v, n);
    host.appendChild(d);
  });
  document.getElementById("asof").textContent = `Latest: ${monthLabel(uL[0])} jobs report`;

  // ---------- one sentence that follows the data ----------
  const broad2 = unrate.length > 27 ? avg3(unrate) - avg3(unrate, 24) : 0;
  const gap = y3 - avg3(unrate);
  const gapThen = young.length > 27 ? avg3(young, 24) - avg3(unrate, 24) : null;
  let s;
  if (broad2 >= 0.5) s = "Unemployment is rising across the board, which points to a slowing economy more than to AI.";
  else if (gapThen !== null && gap - gapThen >= 0.5) s = `Young workers' unemployment is running ${gap.toFixed(1)} points above the overall rate, wider than the ${gapThen.toFixed(1)}-point gap two years ago, while the overall rate is steady. That is the pattern the research describes.`;
  else if (gapThen !== null && gap - gapThen <= -0.5) s = `The gap between young workers and everyone else has narrowed to ${gap.toFixed(1)} points, from ${gapThen.toFixed(1)} two years ago. The national numbers aren't showing the AI squeeze right now.`;
  else s = `Young workers' unemployment is ${gap.toFixed(1)} points above the overall rate, about the same gap as two years ago. The national numbers show a slow-hiring market more than a clear AI break.`;
  if (techYoY !== null && techYoY <= -1) s += ` Jobs in computer systems design, the industry closest to AI coding tools, are down ${Math.abs(techYoY).toFixed(1)}% from a year earlier.`;
  document.getElementById("read").textContent = s;

  // ---------- chart: ages 20-24 vs everyone, 2015 on ----------
  const START = "2015-01-01", CHATGPT = "2022-11-01";
  const lines = [
    { label: "Ages 20 to 24", color: "var(--s2)", obs: young.filter((o) => o[0] >= START) },
    { label: "Everyone", color: "var(--s1)", obs: unrate.filter((o) => o[0] >= START) },
  ];
  const keys = document.getElementById("keys");
  lines.forEach((ln) => {
    const sp = document.createElement("span"), i = document.createElement("i");
    i.className = "ln"; i.style.background = ln.color;
    sp.append(i, document.createTextNode(ln.label));
    keys.appendChild(sp);
  });
  function el(tag, attrs, parent) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  function draw() {
    const box = document.getElementById("chart");
    box.textContent = "";
    const W = Math.max(280, box.clientWidth || 640), H = Math.round(Math.min(300, Math.max(210, W * 0.42)));
    const m = { t: 12, r: 14, b: 26, l: 36 };
    const t0 = toDate(START).getTime(), t1 = toDate(last(unrate)[0]).getTime();
    const yMax = Math.ceil(Math.max(...lines.flatMap((l) => l.obs.map((o) => o[1]))) / 5) * 5;
    const xs = (d) => m.l + ((toDate(d).getTime() - t0) / (t1 - t0)) * (W - m.l - m.r);
    const ys = (v) => m.t + (1 - v / yMax) * (H - m.t - m.b);
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img", "aria-label": "Unemployment rate for ages 20 to 24 and for everyone since 2015" }, box);
    for (let v = 0; v <= yMax; v += 5) {
      el("line", { x1: m.l, x2: W - m.r, y1: ys(v), y2: ys(v), class: "grid" }, svg);
      el("text", { x: m.l - 6, y: ys(v) + 4, "text-anchor": "end", class: "tick" }, svg).textContent = v + "%";
    }
    for (let yr = 2015; yr <= toDate(last(unrate)[0]).getUTCFullYear(); yr += W < 520 ? 3 : 1) {
      const x = xs(`${yr}-01-01`);
      el("text", { x, y: H - 8, "text-anchor": "middle", class: "tick" }, svg).textContent = String(yr);
    }
    const cx = xs(CHATGPT);
    el("line", { x1: cx, x2: cx, y1: m.t, y2: H - m.b, class: "marker" }, svg);
    el("text", { x: cx + 5, y: m.t + 11, class: "tick mk" }, svg).textContent = "ChatGPT";
    lines.forEach((ln) => {
      let d = "", prev = null;
      ln.obs.forEach((o) => {
        const gapM = prev ? (toDate(o[0]) - toDate(prev[0])) / 864e5 > 40 : false;
        d += `${!prev || gapM ? "M" : "L"}${xs(o[0]).toFixed(1)},${ys(o[1]).toFixed(1)}`;
        prev = o;
      });
      el("path", { d, fill: "none", stroke: ln.color, "stroke-width": 2, "stroke-linejoin": "round" }, svg);
    });
    // hover readout
    const tip = document.createElement("div"); tip.className = "tip ftip"; tip.hidden = true; box.appendChild(tip);
    const guide = el("line", { y1: m.t, y2: H - m.b, class: "guide", visibility: "hidden" }, svg);
    const dates = lines[1].obs.map((o) => o[0]);
    const maps = lines.map((l) => new Map(l.obs.map((o) => [o[0], o[1]])));
    const move = (ev) => {
      const r = svg.getBoundingClientRect(), px = ((ev.clientX - r.left) / r.width) * W;
      let best = dates[0];
      for (const d of dates) if (Math.abs(xs(d) - px) < Math.abs(xs(best) - px)) best = d;
      guide.setAttribute("x1", xs(best)); guide.setAttribute("x2", xs(best)); guide.setAttribute("visibility", "visible");
      tip.hidden = false;
      tip.textContent = "";
      const h = document.createElement("b"); h.textContent = shortMonth(best); tip.appendChild(h);
      lines.forEach((l, i) => {
        const v = maps[i].get(best);
        const row = document.createElement("div");
        row.textContent = `${l.label}: ${v === undefined ? "n/a" : v.toFixed(1) + "%"}`;
        tip.appendChild(row);
      });
      const left = (xs(best) / W) * r.width;
      tip.style.left = `${Math.min(Math.max(left + 10, 0), r.width - 170)}px`;
    };
    svg.addEventListener("pointermove", move);
    svg.addEventListener("pointerdown", move);
    svg.addEventListener("pointerleave", () => { tip.hidden = true; guide.setAttribute("visibility", "hidden"); });
  }
  draw();
  let t;
  window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(draw, 150); });
})();
