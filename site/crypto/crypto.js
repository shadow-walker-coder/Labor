// Crypto page. Prices come from data/crypto.js (written every day by scripts/fetch_crypto.py from
// CoinGecko); the narrative and outlooks come from data/view.js (kept by hand). The headline reading
// at the top is worked out here from the prices, so it changes as the market does.
(function () {
  "use strict";
  const C = window.CRYPTO;
  const V = window.CRYPTO_VIEW || {};
  const M = window.MACRO_DATA;
  const main = document.getElementById("main");
  const NS = "http://www.w3.org/2000/svg";
  const COLORS = ["var(--s1)", "var(--s2)", "var(--s3)"];
  const toDate = (s) => new Date(s.slice(0, 10) + "T00:00:00Z");
  const esc = (t) => String(t == null ? "" : t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const safeUrl = (u) => (/^https:\/\//.test(u || "") ? u : "");
  const link = (label, url) => (safeUrl(url) ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(label)}</a>` : esc(label));
  const srcLink = (k) => { const s = (V.sources || {})[k]; return s ? link(s.label, s.url) : ""; };
  const day = (d, year) => toDate(d).toLocaleDateString("en-US", Object.assign({ month: "short", day: "numeric", timeZone: "UTC" }, year ? { year: "numeric" } : {}));

  function usd(v) {
    if (v === null || v === undefined) return "–";
    const a = Math.abs(v);
    if (a >= 1e12) return "$" + (v / 1e12).toFixed(2) + " trillion";
    if (a >= 1e9) return "$" + (v / 1e9).toFixed(a >= 1e11 ? 0 : 1) + " billion";
    if (a >= 1000) return "$" + Math.round(v).toLocaleString("en-US");
    if (a >= 1) return "$" + v.toFixed(2);
    return "$" + v.toFixed(4);
  }
  const pct = (v, d = 1) => (v === null || v === undefined ? "–" : (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(d) + "%");
  const tone = (v) => (v === null || v === undefined ? "" : v >= 0 ? "good" : "concern");
  const mean = (a) => a.reduce((s, v) => s + v, 0) / a.length;

  function movingAvg(obs, n) {
    const out = [];
    for (let i = n - 1; i < obs.length; i++) out.push([obs[i][0], mean(obs.slice(i - n + 1, i + 1).map((o) => o[1]))]);
    return out;
  }
  function priceOn(obs, date) {
    let hit = null;
    for (const o of obs) { if (o[0] <= date) hit = o; else break; }
    return hit;
  }

  // ---------- chart (dates along x; one or more lines) ----------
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
  function draw(host, c) {
    host.textContent = "";
    const W = Math.max(280, host.clientWidth || 560), H = Math.round(Math.min(270, Math.max(200, W * 0.48)));
    const m = { t: 12, r: 12, b: 26, l: 44 };
    const dates = [...new Set(c.series.flatMap((s) => s.obs.map((o) => o[0])))].sort();
    if (dates.length < 2) { host.innerHTML = '<div class="empty">Not enough data yet</div>'; return; }
    const maps = c.series.map((s) => new Map(s.obs));
    const vals = c.series.flatMap((s) => s.obs.map((o) => o[1]));
    const pad = (Math.max(...vals) - Math.min(...vals)) * 0.06;
    const ticks = niceTicks(Math.min(...vals) - pad, Math.max(...vals) + pad, 5);
    const lo = ticks[0], hi = ticks[ticks.length - 1];
    const tickText = c.tick || ((t) => (Math.abs(t) >= 1000 ? (t / 1000).toLocaleString("en-US") + "k" : String(+t.toFixed(4))));
    m.l = Math.max(30, 14 + Math.max(...ticks.map((t) => tickText(t).length)) * 7);
    const n = dates.length, iw = W - m.l - m.r;
    const x = (i) => m.l + (i / (n - 1)) * iw;
    const y = (v) => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b);
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": c.title }, host);
    for (const t of ticks) {
      el("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), stroke: "var(--line)", "stroke-width": 0.75 }, svg);
      el("text", { x: m.l - 8, y: y(t) + 4, "text-anchor": "end" }, svg).textContent = tickText(t);
    }
    // x labels: first day of every other month (every month when wide)
    const every = W > 640 ? 2 : 3;
    let k = 0;
    dates.forEach((d, i) => {
      if (i === 0 || d.slice(8) !== "01") return;
      if (k++ % every) return;
      el("text", { x: x(i), y: H - 8, "text-anchor": "middle" }, svg).textContent = toDate(d).toLocaleString("en-US", { month: "short", timeZone: "UTC" }) + (d.slice(5, 7) === "01" ? " \u2019" + d.slice(2, 4) : "");
    });
    c.series.forEach((s, k) => {
      const mp = maps[k];
      let path = "", pen = false;
      dates.forEach((d, i) => {
        const v = mp.get(d);
        if (v === undefined || v === null) { pen = false; return; }
        path += (pen ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1);
        pen = true;
      });
      el("path", { d: path, fill: "none", stroke: s.color || COLORS[k % COLORS.length], "stroke-width": s.thin ? 1.4 : 2, "stroke-dasharray": s.dash ? "5 4" : "none", "stroke-linejoin": "round" }, svg);
      if (!s.thin) {
        const last = s.obs[s.obs.length - 1];
        el("circle", { cx: x(dates.indexOf(last[0])), cy: y(last[1]), r: 3.5, fill: s.color || COLORS[k % COLORS.length], stroke: "var(--surface)", "stroke-width": 2 }, svg);
      }
    });
    const cross = el("line", { y1: m.t, y2: H - m.b, stroke: "var(--muted)", "stroke-width": 1, visibility: "hidden" }, svg);
    const tip = document.createElement("div");
    tip.className = "tip"; tip.hidden = true; host.appendChild(tip);
    const hit = el("rect", { x: m.l, y: m.t, width: iw, height: H - m.t - m.b, fill: "transparent" }, svg);
    const fmt = c.fmt || usd;
    const move = (evt) => {
      const r = svg.getBoundingClientRect();
      const px = ((evt.clientX - r.left) / r.width) * W;
      const i = Math.max(0, Math.min(n - 1, Math.round(((px - m.l) / iw) * (n - 1))));
      const d = dates[i];
      cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
      tip.textContent = [day(d, true)].concat(c.series.map((s, k) => maps[k].has(d) ? `${s.label}: ${fmt(maps[k].get(d))}` : null).filter(Boolean)).join("\n");
      tip.hidden = false;
      tip.style.left = Math.min(Math.max((x(i) / W) * r.width, 90), r.width - 90) + "px";
      tip.style.top = (m.t / H) * r.height + 8 + "px";
      tip.style.transform = "translate(-50%, 0)";
    };
    hit.addEventListener("pointermove", move);
    hit.addEventListener("pointerdown", move);
    hit.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); tip.hidden = true; });
  }
  function cardHtml(c, i) {
    const keys = c.series.length > 1 ? `<div class="keys">${c.series.map((s, k) => `<span><i class="ln${s.dash ? " dash" : ""}" style="background:${s.color || COLORS[k % COLORS.length]}"></i>${esc(s.label)}</span>`).join("")}</div>` : "";
    return `<article class="card"><div class="card-head"><h3>${esc(c.title)}</h3><span class="meta">${esc(c.unit)}</span></div>` + keys +
      `<div class="chart" data-chart="${i}"></div>` + (c.note ? `<p class="chart-note">${esc(c.note)}</p>` : "") +
      `<div class="src">Source: ${esc(c.source || "CoinGecko")} · Chart: Macro Moonshot</div></article>`;
  }

  // ---------- 1. where it stands ----------
  function verdict(btc, ma200, eth) {
    const dd = btc.ath_change;
    const t = dd <= -50 ? "concern" : dd <= -20 ? "watch" : "good";
    const label = dd <= -50 ? "Bear market" : dd <= -20 ? "Correction" : "Near its record";
    const head = dd <= -20
      ? `Bitcoin is ${Math.round(-dd)}% below its record` + (dd <= -50 ? ", a full bear market." : ".")
      : `Bitcoin is within ${Math.max(1, Math.round(-dd))}% of its record.`;
    const above = btc.price >= ma200;
    const parts = [
      `At ${usd(btc.price)}, it is ${above ? "above" : "below"} its 200-day average of ${usd(ma200)} and ${btc.chg_30d >= 0 ? "up" : "down"} ${Math.abs(btc.chg_30d).toFixed(0)}% over the past 30 days. The record was ${usd(btc.ath)} on ${day(btc.ath_date, true)}.`,
      `Ether is ${Math.round(-eth.ath_change)}% below its own record and ${eth.chg_30d >= 0 ? "up" : "down"} ${Math.abs(eth.chg_30d).toFixed(0)}% over 30 days.`,
    ];
    if (dd <= -20) parts.push(above
      ? "A move back above the 200-day average has often come early in past recoveries, though it has also failed before."
      : "Past bear markets have usually ended with prices well below the 200-day average; none of them ended quickly.");
    return { tone: t, label, head, text: parts.join(" ") };
  }

  function macroTile() {
    if (!M || !M.series) return "";
    const last = (key) => {
      const c = M.series.find((s) => s.key === key);
      const obs = c && c.lines && c.lines[0] && c.lines[0].obs.filter((o) => o[1] !== null);
      return obs && obs.length ? obs[obs.length - 1] : null;
    };
    const ff = last("FEDFUNDS"), ty = last("DGS10");
    if (!ff || !ty) return "";
    const mon = (d) => toDate(d).toLocaleString("en-US", { month: "short", year: "numeric", timeZone: "UTC" });
    return `<div class="gauge"><div class="g-top"><span class="g-name">Backdrop: interest rates</span></div>` +
      `<div class="g-val">${ty[1].toFixed(2)}%</div><p>10-year Treasury yield (${esc(mon(ty[0]))} average); the Fed funds rate averaged ${ff[1].toFixed(2)}% in ${esc(mon(ff[0]))}. Higher yields make an asset that pays no interest harder to hold.</p>` +
      `<div class="src">FRED · <a href="../index.html#money">Financial conditions</a></div></div>`;
  }

  function nowSection() {
    const [btc, eth] = C.coins;
    const ma200 = mean(C.history.btc.slice(-200).map((o) => o[1]));
    const v = verdict(btc, ma200, eth);
    const tiles = C.coins.map((c) =>
      `<div class="gauge coin"><div class="g-top"><span class="g-name">${esc(c.name)} · ${esc(c.symbol)}</span><span class="tag ${tone(c.chg_30d)}">30 days ${pct(c.chg_30d, 0)}</span></div>` +
      `<div class="g-val">${usd(c.price)}</div>` +
      `<dl class="moves"><div><dt>24 hours</dt><dd class="${tone(c.chg_24h)}">${pct(c.chg_24h)}</dd></div><div><dt>7 days</dt><dd class="${tone(c.chg_7d)}">${pct(c.chg_7d)}</dd></div><div><dt>1 year</dt><dd class="${tone(c.chg_1y)}">${pct(c.chg_1y, 0)}</dd></div></dl>` +
      `<p>${Math.round(-c.ath_change)}% below its record of ${usd(c.ath)} (${esc(day(c.ath_date, true))}). Market value ${usd(c.mcap)}.</p></div>`).join("");
    const g = C.global, stableTotal = C.stables.reduce((s, x) => s + x.mcap, 0);
    const st = C.history.stable_bn, stPeak = Math.max(...st.map((o) => o[1]));
    const wide = `<div class="gauge"><div class="g-top"><span class="g-name">Whole crypto market</span><span class="tag ${tone(g.mcap_change_24h)}">24h ${pct(g.mcap_change_24h)}</span></div>` +
      `<div class="g-val">${usd(g.total_mcap)}</div><p>Combined value of all coins CoinGecko tracks. Bitcoin is ${g.btc_share.toFixed(0)}% of it, ether ${g.eth_share.toFixed(0)}%.</p></div>` +
      `<div class="gauge"><div class="g-top"><span class="g-name">Dollar stablecoins (USDT + USDC)</span></div>` +
      `<div class="g-val">${usd(stableTotal)}</div><p>Tokens pegged to the dollar, a rough gauge of cash waiting on crypto networks. ${Math.round((1 - st[st.length - 1][1] / stPeak) * 100) > 0 ? Math.round((1 - st[st.length - 1][1] / stPeak) * 100) + "% below their high of the past year." : "At their high of the past year."}</p></div>` +
      macroTile();
    const sec = document.createElement("section");
    sec.className = "sec"; sec.id = "now";
    sec.innerHTML = `<header class="sec-head"><h2>Where it stands</h2><p>Live prices, refreshed every day. The reading below rewrites itself from the numbers.</p></header>` +
      `<div class="verdict ${v.tone}"><span class="tag ${v.tone}">${esc(v.label)}</span><div><h3>${esc(v.head)}</h3><p>${esc(v.text)}</p></div></div>` +
      `<div class="gauges">${tiles}</div><div class="gauges wide">${wide}</div>`;
    return { sec, ma200 };
  }

  // ---------- 2. charts ----------
  function chartSection(ma200) {
    const H = C.history;
    const btcMA = movingAvg(H.btc, 200);
    const charts = [
      { title: "Bitcoin price, past year", unit: "US$", series: [{ label: "Bitcoin", obs: H.btc }, { label: "200-day average", obs: btcMA, dash: true, thin: true, color: "var(--muted)" }],
        note: "The 200-day average smooths out daily swings; trading below it is a common definition of a downtrend." },
      { title: "Ether price, past year", unit: "US$", series: [{ label: "Ether", obs: H.eth, color: "var(--s2)" }] },
      { title: "Ether measured in bitcoin", unit: "ETH/BTC", series: [{ label: "ETH per BTC", obs: H.eth_btc, color: "var(--s3)" }], fmt: (v) => v.toFixed(4), tick: (t) => String(+t.toFixed(3)),
        note: "Rising means ether is beating bitcoin. Smaller coins have tended to outperform late in recoveries and lose more in sell-offs." },
      { title: "Dollar stablecoins in circulation", unit: "US$ billions", series: [{ label: "USDT + USDC", obs: H.stable_bn, color: "var(--accent)" }], fmt: (v) => "$" + v.toFixed(1) + "B", tick: (t) => String(+t.toFixed(0)),
        note: "Tether and USD Coin, about 85% of all dollar stablecoins. Growth usually means new money coming into crypto." },
    ];
    const sec = document.createElement("section");
    sec.className = "sec"; sec.id = "charts";
    sec.innerHTML = `<header class="sec-head"><h2>The past year</h2><p>Daily closing prices in U.S. dollars. Hover or tap a chart for values.</p></header>` +
      `<div class="cards">${charts.map((c, i) => cardHtml(c, i)).join("")}</div>`;
    return { sec, charts };
  }

  // ---------- 3. what's happening ----------
  function happeningSection() {
    const items = (V.happening || []).map((h) =>
      `<article><span class="tag ${esc(h.tone === "info" ? "" : h.tone)}">${esc(h.tag)}</span><div><h4>${esc(h.head)}</h4><p>${esc(h.text)}</p>` +
      `<div class="n-src">${(h.src || []).map(srcLink).filter(Boolean).join(" · ")}</div></div></article>`).join("");
    const sec = document.createElement("section");
    sec.className = "sec"; sec.id = "happening";
    sec.innerHTML = `<header class="sec-head"><h2>What's happening</h2><p>What has happened and why, from the reports linked under each item. Facts only; forecasts are in the next section. Last revised ${esc(day(V.as_of, true))}.</p></header>` +
      `<div class="news happen">${items}</div>`;
    return sec;
  }

  // ---------- 4. outlook ----------
  function outlookSection() {
    const btc = C.coins[0];
    const then = priceOn(C.history.btc, V.as_of);
    let since = "";
    if (then && V.as_of < C.history.btc[C.history.btc.length - 1][0]) {
      const ch = (btc.price / then[1] - 1) * 100;
      since = ` Bitcoin is ${Math.abs(ch) < 1 ? "about where it was" : `${Math.abs(ch).toFixed(0)}% ${ch > 0 ? "higher" : "lower"} than`} on ${day(V.as_of)}${Math.abs(ch) < 1 ? "" : ""}, when this was last revised.`;
    }
    const li = (a) => a.map((t) => `<li>${esc(t)}</li>`).join("");
    const panels = (V.horizons || []).map((h) =>
      `<article class="horizon" id="h-${esc(h.key)}"><header><span class="span">${esc(h.span)}</span><h3>${esc(h.title)}</h3><p>${esc(h.summary)}</p></header>` +
      `<div class="views"><h4>What forecasters say</h4>${h.views.map((v) => `<div class="view"><b>${esc(v.who)}</b><span class="when">${esc(v.when)}</span><p>${esc(v.text)} <span class="vsrc">${srcLink(v.src)}</span></p></div>`).join("")}</div>` +
      `<div class="cases"><div class="case bull"><h4>Bull case</h4><ul>${li(h.bull)}</ul></div><div class="case bear"><h4>Bear case</h4><ul>${li(h.bear)}</ul></div></div>` +
      `<div class="watchlist"><h4>Signals to watch</h4><ul>${li(h.watch)}</ul></div></article>`).join("");
    const sec = document.createElement("section");
    sec.className = "sec"; sec.id = "outlook";
    sec.innerHTML = `<header class="sec-head"><h2>Outlook</h2><p>Short, mid and long term. Each view is a named firm's forecast with its date; the bull and bear cases are the arguments those reports make. Macro Moonshot doesn't set price targets.${esc(since)}</p></header>` +
      `<div class="horizons">${panels}</div>`;
    return sec;
  }

  // ---------- 5. forecast tracker ----------
  function forecastSection() {
    const price = { Bitcoin: C.coins[0].price, Ether: C.coins[1].price };
    const rows = (V.forecasts || []).map((f) => {
      const gap = price[f.asset] ? (f.target / price[f.asset] - 1) * 100 : null;
      return `<tr><td>${esc(f.firm)}</td><td>${esc(f.asset)}</td><td>${esc(f.horizon)}</td><td class="num">${usd(f.target)}</td><td class="num">${f.prior ? usd(f.prior) : "–"}</td>` +
        `<td class="num ${gap === null ? "" : gap >= 0 ? "up" : "down"}">${gap === null ? "–" : pct(gap, 0)}</td><td>${esc(day(f.date))}</td><td>${srcLink(f.src)}</td></tr>`;
    }).join("");
    const sec = document.createElement("section");
    sec.className = "sec"; sec.id = "forecasts";
    sec.innerHTML = `<header class="sec-head"><h2>Forecast tracker</h2><p>Every price target quoted above, set against today's price. Targets are often wrong by a wide margin, and many were cut by half in December alone.</p></header>` +
      `<div class="tbl-wrap"><table class="tbl plain fc"><thead><tr><th>Forecaster</th><th>Coin</th><th>Horizon</th><th>Target</th><th>Before</th><th>vs today</th><th>Reported</th><th>Source</th></tr></thead><tbody>${rows}</tbody></table>` +
      `<p class="tbl-note">"vs today" compares each target with the latest price at the top of the page. "Before" is the firm's previous target where reported.</p></div>`;
    return sec;
  }

  // ---------- 6, 7. primer and links ----------
  function primerSection() {
    const sec = document.createElement("section");
    sec.className = "sec"; sec.id = "primer";
    sec.innerHTML = `<header class="sec-head"><h2>What moves crypto</h2><p>The forces behind most big swings, in plain terms.</p></header>` +
      `<div class="explain grid">${(V.primer || []).map((p) => `<div><h3>${esc(p.head)}</h3><p>${esc(p.text)}</p></div>`).join("")}</div>`;
    return sec;
  }
  function linksSection() {
    const sec = document.createElement("section");
    sec.className = "sec"; sec.id = "links";
    sec.innerHTML = `<header class="sec-head"><h2>Live data elsewhere</h2><p>Free pages for the numbers this page can't carry, such as daily ETF flows.</p></header>` +
      `<div class="links">${(V.links || []).map((l) => safeUrl(l.url) ? `<a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.label)}<span>${esc(l.sub)}</span></a>` : "").join("")}</div>`;
    return sec;
  }

  function render() {
    if (!C || !C.coins || !C.coins.length) {
      main.innerHTML = '<div class="empty">Prices are on their way.</div>';
      main.append(happeningSection(), primerSection(), linksSection());
      return;
    }
    const upd = new Date(C.updated.replace("Z", ":00Z"));
    document.getElementById("updated").textContent = "Prices " + upd.toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "America/New_York", timeZoneName: "short" });
    const now = nowSection();
    const ch = chartSection(now.ma200);
    main.append(now.sec, ch.sec, happeningSection(), outlookSection(), forecastSection(), primerSection(), linksSection());
    const nav = document.getElementById("sections-nav");
    nav.innerHTML = [["now", "Where it stands"], ["charts", "The past year"], ["happening", "What's happening"], ["outlook", "Outlook"], ["forecasts", "Forecast tracker"], ["primer", "What moves crypto"], ["links", "Live data"]]
      .map(([k, t]) => `<a href="#${k}">${t}</a>`).join("") + `<a class="out" href="../index.html">Macro Moonshot →</a>`;
    const hosts = [...ch.sec.querySelectorAll("[data-chart]")];
    const drawAll = () => ch.charts.forEach((c, i) => draw(hosts[i], c));
    drawAll();
    let w = window.innerWidth;
    window.addEventListener("resize", () => { if (Math.abs(window.innerWidth - w) > 20) { w = window.innerWidth; drawAll(); } });
    const links = [...nav.querySelectorAll("a")];
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.isIntersecting) links.forEach((a) => a.classList.toggle("on", a.getAttribute("href") === "#" + e.target.id));
    }, { rootMargin: "-40% 0px -55% 0px" });
    document.querySelectorAll("section.sec").forEach((s) => io.observe(s));
  }

  render();
})();
