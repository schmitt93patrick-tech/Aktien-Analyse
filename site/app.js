/* Aktien-Radar – Web-App (ohne Abhängigkeiten) */
"use strict";

const S = { data: null, bench: null, byT: {}, meta: null, list: { q: "", region: "", sector: "", verdict: "", sort: "score", dir: -1, limit: 60 } };
const $app = document.getElementById("app");

const SECTOR_DE = {
  "Technology": "Technologie", "Healthcare": "Gesundheit", "Financial Services": "Finanzen",
  "Industrials": "Industrie", "Consumer Cyclical": "Zyklischer Konsum", "Consumer Defensive": "Basiskonsum",
  "Energy": "Energie", "Utilities": "Versorger", "Basic Materials": "Rohstoffe", "Real Estate": "Immobilien",
  "Communication Services": "Kommunikation", "Unbekannt": "Unbekannt"
};
const COUNTRY_DE = { "United States": "USA", "Germany": "Deutschland", "France": "Frankreich", "United Kingdom": "Großbritannien",
  "Switzerland": "Schweiz", "Netherlands": "Niederlande", "Spain": "Spanien", "Italy": "Italien", "Sweden": "Schweden",
  "Denmark": "Dänemark", "Norway": "Norwegen", "Finland": "Finnland", "Belgium": "Belgien", "Ireland": "Irland",
  "Austria": "Österreich", "Portugal": "Portugal", "Poland": "Polen", "Luxembourg": "Luxemburg", "Jersey": "Jersey" };
const VCOLOR = { "Kaufgelegenheit": "var(--v-buy)", "Beobachten": "var(--v-watch)", "Neutral": "var(--v-neutral)", "Meiden": "var(--v-avoid)", "Zu wenig Daten": "var(--v-na)" };

/* ---------- Format ---------- */
const nf = (d) => new Intl.NumberFormat("de-DE", { minimumFractionDigits: d, maximumFractionDigits: d });
const F = { 0: nf(0), 1: nf(1), 2: nf(2) };
const isNum = (v) => typeof v === "number" && isFinite(v);
function pct(v, d = 1, sign = true) { if (!isNum(v)) return "–"; const s = F[d].format(v * 100) + " %"; return sign && v > 0 ? "+" + s : s; }
function cls(v) { return isNum(v) ? (v > 0 ? "pos" : v < 0 ? "neg" : "") : ""; }
function num(v, d = 1) { return isNum(v) ? F[d].format(v) : "–"; }
function money(v, cur) { if (!isNum(v)) return "–"; return F[2].format(v) + " " + (cur || ""); }
function bigUSD(v) { if (!isNum(v)) return "–"; if (v >= 1e12) return F[2].format(v / 1e12) + " Bio. $"; if (v >= 1e9) return F[1].format(v / 1e9) + " Mrd. $"; return F[0].format(v / 1e6) + " Mio. $"; }
function fmtMetric(m, v) {
  if (!isNum(v)) return "–";
  if (m.fmt === "pct") return pct(v, 1, ["rs_12_1", "rs_6m", "dist_sma200", "dist_sma50", "drawdown", "upside", "rev_growth", "earn_growth", "eps_growth_fwd"].includes(m.key));
  if (m.fmt === "x") return F[1].format(v);
  if (m.fmt === "trend") return { 2: "Aufwärtstrend", 1: "über GD 200", 0: "unter GD 200", "-1": "Abwärtstrend" }[v] || "–";
  return F[1].format(v);
}
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safe = (t) => t.replace(/[^A-Za-z0-9.\-]/g, "_");
const sec = (s) => SECTOR_DE[s] || s || "–";
const vBadge = (v) => `<span class="v v-${esc((v || "").split(" ")[0])}">${esc(v || "–")}</span>`;
function scoreColor(s) { if (!isNum(s)) return "var(--v-na)"; return s >= 68 ? "var(--v-buy)" : s >= 56 ? "var(--v-watch)" : s >= 44 ? "var(--v-neutral)" : "var(--v-avoid)"; }
function scoreBar(s) { return `<span class="scorebar"><span class="b"><i style="width:${isNum(s) ? s : 0}%;background:${scoreColor(s)}"></i></span><strong class="num">${num(s, 0)}</strong></span>`; }

/* ---------- Merkliste (lokal im Browser) ---------- */
const WL_KEY = "aktienradar.watchlist";
function wlGet() { try { return JSON.parse(localStorage.getItem(WL_KEY) || "[]"); } catch { return []; } }
function wlToggle(t) { const w = wlGet(); const i = w.indexOf(t); i >= 0 ? w.splice(i, 1) : w.push(t); try { localStorage.setItem(WL_KEY, JSON.stringify(w)); } catch {} return i < 0; }

/* ---------- Laden ---------- */
async function load() {
  const [d, b] = await Promise.all([fetch("data/stocks.json", { cache: "no-cache" }).then((r) => r.json()), fetch("data/bench.json", { cache: "no-cache" }).then((r) => r.json())]);
  S.data = d; S.bench = b; S.meta = d.meta;
  d.stocks.forEach((s) => (S.byT[s.ticker] = s));
  const dt = new Date(S.meta.generated);
  document.getElementById("stand").innerHTML = `Stand: ${dt.toLocaleDateString("de-DE")} ${dt.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })} · ${S.meta.n} Aktien` + (S.meta.demo ? '<span class="badge-demo">TESTDATEN</span>' : "");
}

/* ---------- Mini-Chart ---------- */
function spark(c, color) {
  if (!c || c.length < 2) return "";
  const w = 300, h = 44, mn = Math.min(...c), mx = Math.max(...c), r = mx - mn || 1;
  const pts = c.map((v, i) => `${(i / (c.length - 1)) * w},${h - 3 - ((v - mn) / r) * (h - 6)}`).join(" ");
  return `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none"><polyline points="${pts}" fill="none" stroke="${color}" stroke-width="1.8" vector-effect="non-scaling-stroke"/></svg>`;
}

/* ---------- Übersicht ---------- */
function viewHome() {
  const st = S.data.stocks;
  const idx = Object.entries(S.bench).map(([k, b]) => `
    <div class="panel idx">
      <div class="name">${esc(b.name)}</div>
      <div class="val num">${num(b.last, 0)} <span class="${cls(b.chg1d)}" style="font-size:14px">${pct(b.chg1d, 2)}</span></div>
      <div class="rets num"><span>1M <b class="${cls(b.ret1m)}">${pct(b.ret1m)}</b></span><span>lfd. Jahr <b class="${cls(b.ytd)}">${pct(b.ytd)}</b></span><span>1J <b class="${cls(b.ret1y)}">${pct(b.ret1y)}</b></span></div>
      ${spark(b.c, b.c[b.c.length - 1] >= b.c[0] ? "var(--pos)" : "var(--neg)")}
    </div>`).join("");
  const br = S.meta.breadth;
  const kpis = Object.entries(br).map(([reg, x]) => `
    <div class="panel kpi"><div class="lbl">${esc(reg)} · ${x.n} Aktien</div>
      <div class="big num">${x.verdicts["Kaufgelegenheit"] || 0} <span style="font-size:14px;font-weight:500" class="muted">Kaufgelegenheiten</span></div>
      <div class="lbl">${pct(x.above200, 0, false)} über 200-Tage-Linie · ${pct(x.uptrend, 0, false)} im Aufwärtstrend</div></div>`).join("");
  const top = st.filter((s) => s.verdict === "Kaufgelegenheit").sort((a, b) => b.score - a.score).slice(0, 15);
  const up = st.filter((s) => isNum(s.score_prev)).map((s) => ({ ...s, d: s.score - s.score_prev })).sort((a, b) => b.d - a.d);
  const newBuys = st.filter((s) => s.verdict === "Kaufgelegenheit" && s.verdict_prev && s.verdict_prev !== "Kaufgelegenheit");
  $app.innerHTML = `
    <h2>Marktüberblick</h2>
    <div class="grid g4">${idx}</div>
    <div class="grid g2">${kpis}</div>
    <div class="panel"><h2>Aktuelle Kaufgelegenheiten <span class="muted" style="font-weight:400;font-size:14px">– höchste Gesamtnote</span></h2>
      ${top.length ? listTable(top, false) : '<p class="muted">Derzeit erfüllt keine Aktie alle Kriterien.</p>'}
      <a class="chip more" href="#/liste">Alle Aktien durchsuchen →</a></div>
    ${newBuys.length ? `<div class="panel"><h2>Neu als Kaufgelegenheit seit gestern</h2>${listTable(newBuys.slice(0, 10), false)}</div>` : ""}
    ${up.length ? `<div class="grid g2">
      <div class="panel"><h2>Größte Verbesserungen</h2>${miniTable(up.slice(0, 8))}</div>
      <div class="panel"><h2>Größte Verschlechterungen</h2>${miniTable(up.slice(-8).reverse())}</div></div>` : ""}`;
  bindRows();
}
function miniTable(arr) {
  return `<table class="list"><tbody>${arr.map((s) => `<tr data-t="${esc(s.ticker)}"><td><div class="nm">${esc(s.name)}</div><div class="tk">${esc(s.ticker)}</div></td>
    <td class="c-v">${vBadge(s.verdict)}</td><td class="num c-r ${cls(s.d)}">${s.d > 0 ? "+" : ""}${num(s.d, 1)}</td></tr>`).join("")}</tbody></table>`;
}

/* ---------- Liste ---------- */
const SORTS = {
  score: ["Gesamtnote", (s) => s.score], name: ["Name", (s) => (s.name || "").toLowerCase()],
  c_bewertung: ["Bewertung", (s) => s.c_bewertung], c_qualitaet: ["Qualität", (s) => s.c_qualitaet],
  c_wachstum: ["Wachstum", (s) => s.c_wachstum], c_trend: ["Trend", (s) => s.c_trend],
  ret1y: ["Perf. 1 Jahr", (s) => s.ret1y], pe_fwd: ["KGV erw.", (s) => s.pe_fwd], mcap_usd: ["Börsenwert", (s) => s.mcap_usd],
  upside: ["Kursziel-Potenzial", (s) => s.upside], chg: ["Note-Veränderung", (s) => (isNum(s.score_prev) ? s.score - s.score_prev : null)],
};
function filtered(src) {
  const L = S.list, q = L.q.trim().toLowerCase();
  let arr = src.filter((s) => {
    if (q && !(s.name || "").toLowerCase().includes(q) && !s.ticker.toLowerCase().includes(q)) return false;
    if (L.region === "Deutschland" ? s.country !== "Germany" : L.region && s.region !== L.region) return false;
    if (L.sector && s.sector !== L.sector) return false;
    if (L.verdict && s.verdict !== L.verdict) return false;
    return true;
  });
  const f = SORTS[L.sort][1];
  arr.sort((a, b) => { const x = f(a), y = f(b); if (x == null || (typeof x === "number" && !isFinite(x))) return 1; if (y == null || (typeof y === "number" && !isFinite(y))) return -1; return (x > y ? 1 : x < y ? -1 : 0) * L.dir; });
  return arr;
}
function listTable(arr, sortable = true) {
  const th = (k, lbl, c = "") => `<th class="${c}" ${sortable ? `data-sort="${k}"` : ""}>${lbl}${sortable && S.list.sort === k ? (S.list.dir < 0 ? " ▾" : " ▴") : ""}</th>`;
  return `<div class="scroll"><table class="list"><thead><tr>${th("name", "Aktie")}${th("score", "Urteil")}${th("score", "Note")}
    ${th("c_bewertung", "Bew.", "hide-m")}${th("c_qualitaet", "Qual.", "hide-m")}${th("c_wachstum", "Wachst.", "hide-m")}${th("c_trend", "Trend", "hide-m")}
    ${th("pe_fwd", "KGV erw.", "hide-m")}${th("ret1y", "1 Jahr")}</tr></thead><tbody>
    ${arr.map((s) => `<tr data-t="${esc(s.ticker)}">
      <td><div class="nm">${esc(s.name)}</div><div class="tk">${esc(s.ticker)} · ${esc(sec(s.sector))}</div></td>
      <td class="c-v">${vBadge(s.verdict)}</td><td class="c-s">${scoreBar(s.score)}</td>
      <td class="num hide-m">${num(s.c_bewertung, 0)}</td><td class="num hide-m">${num(s.c_qualitaet, 0)}</td>
      <td class="num hide-m">${num(s.c_wachstum, 0)}</td><td class="num hide-m">${num(s.c_trend, 0)}</td>
      <td class="num hide-m">${s.pe_fwd > 0 ? num(s.pe_fwd, 1) : "–"}</td><td class="num c-r ${cls(s.ret1y)}">${pct(s.ret1y, 0)}</td></tr>`).join("")}
    </tbody></table></div>`;
}
function viewList(onlyWatch = false) {
  const L = S.list;
  const sectors = [...new Set(S.data.stocks.map((s) => s.sector).filter(Boolean))].sort((a, b) => sec(a).localeCompare(sec(b)));
  const opt = (v, l, cur) => `<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${esc(l)}</option>`;
  const wl = wlGet();
  const src = onlyWatch ? S.data.stocks.filter((s) => wl.includes(s.ticker)) : S.data.stocks;
  const arr = filtered(src);
  $app.innerHTML = `
    <h2>${onlyWatch ? "Merkliste" : "Alle Aktien"}</h2>
    ${onlyWatch && !wl.length ? '<div class="panel muted">Noch nichts gemerkt. Öffne eine Aktie und tippe auf ☆, um sie hier zu sammeln. Die Merkliste wird auf diesem Gerät gespeichert.</div>' : ""}
    <div class="panel">
      <div class="filters">
        <input type="search" id="q" placeholder="Name oder Kürzel suchen …" value="${esc(L.q)}">
        <select id="region">${opt("", "Alle Regionen", L.region)}${opt("USA", "USA", L.region)}${opt("Europa", "Europa", L.region)}${opt("Deutschland", "nur Deutschland", L.region)}</select>
        <select id="sector">${opt("", "Alle Sektoren", L.sector)}${sectors.map((s) => opt(s, sec(s), L.sector)).join("")}</select>
        <select id="sort">${Object.entries(SORTS).map(([k, v]) => opt(k, "Sortierung: " + v[0], L.sort)).join("")}</select>
      </div>
      <div class="filters" style="margin-top:8px">${["", ...S.meta.verdicts].map((v) => `<button class="chip ${L.verdict === v ? "on" : ""}" data-v="${esc(v)}">${v || "Alle Urteile"}</button>`).join("")}</div>
      <div class="count">${arr.length} Treffer</div>
      ${listTable(arr.slice(0, L.limit))}
      ${arr.length > L.limit ? `<button class="chip more" id="more">Weitere ${Math.min(60, arr.length - L.limit)} anzeigen</button>` : ""}
    </div>`;
  const rerender = () => viewList(onlyWatch);
  const q = document.getElementById("q");
  q.addEventListener("input", () => { L.q = q.value; L.limit = 60; const pos = q.selectionStart; rerender(); const n = document.getElementById("q"); n.focus(); n.setSelectionRange(pos, pos); });
  ["region", "sector"].forEach((id) => document.getElementById(id).addEventListener("change", (e) => { L[id] = e.target.value; L.limit = 60; rerender(); }));
  document.getElementById("sort").addEventListener("change", (e) => { L.sort = e.target.value; L.dir = e.target.value === "name" || e.target.value === "pe_fwd" ? 1 : -1; rerender(); });
  $app.querySelectorAll("[data-v]").forEach((b) => b.addEventListener("click", () => { L.verdict = b.dataset.v; L.limit = 60; rerender(); }));
  $app.querySelectorAll("th[data-sort]").forEach((th) => th.addEventListener("click", () => { const k = th.dataset.sort; L.dir = L.sort === k ? -L.dir : (k === "name" || k === "pe_fwd" ? 1 : -1); L.sort = k; rerender(); }));
  const m = document.getElementById("more"); if (m) m.addEventListener("click", () => { L.limit += 60; rerender(); });
  bindRows();
}
function bindRows() { $app.querySelectorAll("tr[data-t]").forEach((tr) => tr.addEventListener("click", () => (location.hash = "#/a/" + encodeURIComponent(tr.dataset.t)))); }

/* ---------- Detail ---------- */
function ring(score, verdict) {
  const r = 40, c = 2 * Math.PI * r, p = isNum(score) ? score / 100 : 0;
  return `<svg class="ring" viewBox="0 0 96 96"><circle cx="48" cy="48" r="${r}" fill="none" stroke="var(--soft)" stroke-width="9"/>
    <circle cx="48" cy="48" r="${r}" fill="none" stroke="${VCOLOR[verdict] || "var(--v-na)"}" stroke-width="9" stroke-linecap="round" stroke-dasharray="${c * p} ${c}" transform="rotate(-90 48 48)"/>
    <text x="48" y="55" text-anchor="middle" font-size="24">${num(score, 0)}</text></svg>`;
}
function perfChart(el, hist, bench, benchName) {
  const bmap = new Map(); bench.t.forEach((d, i) => bmap.set(d, bench.c[i]));
  let lastB = null; const bs = hist.t.map((d) => { if (bmap.has(d)) lastB = bmap.get(d); else if (lastB == null) { for (let i = bench.t.length - 1; i >= 0; i--) if (bench.t[i] <= d) { lastB = bench.c[i]; break; } } return lastB; });
  const first = bs.findIndex((v) => v != null);
  const s0 = hist.c[Math.max(first, 0)], b0 = bs[Math.max(first, 0)];
  const A = hist.c.map((v) => (v / s0) * 100), B = bs.map((v) => (v != null && b0 ? (v / b0) * 100 : null));
  const vals = [...A, ...B.filter((v) => v != null)], mn = Math.min(...vals), mx = Math.max(...vals);
  const W = Math.max(320, el.clientWidth || 800), H = W < 600 ? 200 : 260, pl = 8, pr = 46, pt = 10, pb = 22, n = A.length;
  const X = (i) => pl + (i / (n - 1)) * (W - pl - pr), Y = (v) => pt + (1 - (v - mn) / (mx - mn || 1)) * (H - pt - pb);
  const path = (arr) => arr.map((v, i) => (v == null ? "" : `${i === 0 || arr[i - 1] == null ? "M" : "L"}${X(i).toFixed(1)},${Y(v).toFixed(1)}`)).join("");
  const ticks = []; const step = (mx - mn) / 4; for (let k = 0; k <= 4; k++) ticks.push(mn + step * k);
  const months = []; let pm = ""; hist.t.forEach((d, i) => { const m = d.slice(0, 7); if (m !== pm) { pm = m; if (i > 5 && i < n - 5) months.push([i, d]); } });
  el.innerHTML = `<div class="legend"><span><i style="background:var(--accent)"></i>Aktie</span><span><i style="background:var(--bench)"></i>${esc(benchName)}</span><span>(Start = 100)</span></div>
    <svg viewBox="0 0 ${W} ${H}" style="height:${H}px">
      ${ticks.map((v) => `<line x1="${pl}" x2="${W - pr}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)" vector-effect="non-scaling-stroke"/><text x="${W - pr + 6}" y="${Y(v) + 4}" font-size="11" fill="var(--muted)">${num(v, 0)}</text>`).join("")}
      ${months.filter((_, i) => i % (W < 600 ? 3 : 2) === 0).map(([i, d]) => `<text x="${X(i)}" y="${H - 6}" font-size="11" fill="var(--muted)" text-anchor="middle">${new Date(d).toLocaleDateString("de-DE", { month: "short", year: "2-digit" })}</text>`).join("")}
      <path d="${path(B)}" fill="none" stroke="var(--bench)" stroke-width="1.6" vector-effect="non-scaling-stroke"/>
      <path d="${path(A)}" fill="none" stroke="var(--accent)" stroke-width="2.2" vector-effect="non-scaling-stroke"/>
      <line id="cx" y1="${pt}" y2="${H - pb}" stroke="var(--muted)" stroke-dasharray="3 3" vector-effect="non-scaling-stroke" style="display:none"/>
    </svg><div class="tip"></div>`;
  const svg = el.querySelector("svg"), tip = el.querySelector(".tip"), cx = el.querySelector("#cx");
  const move = (e) => {
    const r = svg.getBoundingClientRect(), x = ((e.touches ? e.touches[0].clientX : e.clientX) - r.left) / r.width * W;
    const i = Math.max(0, Math.min(n - 1, Math.round(((x - pl) / (W - pl - pr)) * (n - 1))));
    cx.setAttribute("x1", X(i)); cx.setAttribute("x2", X(i)); cx.style.display = "";
    tip.style.display = "block";
    tip.innerHTML = `${new Date(hist.t[i]).toLocaleDateString("de-DE")} · Aktie <b class="${cls(A[i] - 100)}">${pct(A[i] / 100 - 1)}</b> · Index <b class="${cls((B[i] ?? 100) - 100)}">${B[i] != null ? pct(B[i] / 100 - 1) : "–"}</b>`;
  };
  svg.addEventListener("mousemove", move); svg.addEventListener("touchmove", move, { passive: true });
  svg.addEventListener("mouseleave", () => { tip.style.display = "none"; cx.style.display = "none"; });
}

async function viewDetail(t) {
  const s = S.byT[t];
  if (!s) { $app.innerHTML = `<div class="panel">Aktie „${esc(t)}“ nicht gefunden. <a href="#/liste">Zur Liste</a></div>`; return; }
  const M = S.meta.metrics, cats = S.meta.categories;
  const grpKey = (s.peer_level === "Branche" ? "Branche:" : "Sektor:") + s.peer_group;
  const grp = S.data.groups[grpKey] || { med: {}, n: 0 };
  const mkt = S.data.markets[s.region] || { med: {} };
  const peers = S.data.stocks.filter((x) => x.peer_group === s.peer_group).sort((a, b) => (b.score ?? -1) - (a.score ?? -1));
  const fav = wlGet().includes(t);
  const bName = (S.bench[s.bench] || {}).name || s.bench;
  const d = isNum(s.score_prev) ? s.score - s.score_prev : null;

  const catRows = Object.keys(S.meta.weights).map((c) => `<div class="row"><span>${esc(cats[c])} <span class="muted" style="font-size:12px">${F[0].format(S.meta.weights[c] * 100)} %</span></span>
    <div class="bar"><i style="width:${s["c_" + c] ?? 0}%;background:${scoreColor(s["c_" + c])}"></i><u></u></div><strong class="num" style="text-align:right">${num(s["c_" + c], 0)}</strong></div>`).join("");

  const metricRows = Object.keys(cats).map((c) => {
    const rows = M.filter((m) => m.cat === c).map((m) => {
      const sc = s["s_" + m.key];
      return `<tr><td>${esc(m.label)}</td><td class="num"><b>${fmtMetric(m, s[m.key])}</b></td>
        <td class="num muted">${m.scope === "abs" ? "" : fmtMetric(m, grp.med[m.key])}</td><td class="num muted">${m.scope === "abs" ? "" : fmtMetric(m, mkt.med[m.key])}</td>
        <td class="num">${isNum(sc) ? `${num(sc, 0)}<span class="pts"><i style="width:${sc}%;background:${scoreColor(sc)}"></i></span>` : "–"}</td></tr>`;
    }).join("");
    return `<tr class="cat"><td colspan="5">${esc(cats[c])} – ${num(s["c_" + c], 0)} Punkte</td></tr>${rows}`;
  }).join("");

  const perfRow = (lbl, a, b) => `<tr><td>${lbl}</td><td class="num ${cls(a)}">${pct(a)}</td><td class="num ${cls(b)}">${pct(b)}</td><td class="num ${cls(isNum(a) && isNum(b) ? a - b : null)}"><b>${isNum(a) && isNum(b) ? pct(a - b) : "–"}</b></td></tr>`;

  $app.innerHTML = `
    <a class="back" href="javascript:history.back()">← zurück</a>
    <div class="panel head">
      <div><h1>${esc(s.name)}</h1>
        <div class="sub">${esc(s.ticker)} · ${esc(sec(s.sector))} · ${esc(s.industry || "")} · ${esc(COUNTRY_DE[s.country] || s.country || s.region)}</div>
        <div class="sub">${esc((s.indices || "").split("|").join(", "))}${isNum(s.mcap_usd) ? " · Börsenwert " + bigUSD(s.mcap_usd) : ""}</div></div>
      <div style="display:flex;gap:12px;align-items:center">
        <div><div class="price num">${money(s.price, s.currency)}</div><div class="num ${cls(s.chg1d)}" style="text-align:right">${pct(s.chg1d, 2)} heute · ${esc(s.last_date || "")}</div></div>
        <button class="star ${fav ? "on" : ""}" id="star" title="Merken">${fav ? "★" : "☆"}</button></div>
    </div>
    <div class="grid g2">
      <div class="panel">
        <div class="verdict">${ring(s.score, s.verdict)}
          <div class="vtxt">${vBadge(s.verdict)}
            <p>Platz <b>${num(s.peer_rank, 0)}</b> von ${num(s.peer_n, 0)} in ${esc(s.peer_level)} „${esc(s.peer_group)}“<br>
            Besser als <b>${num(s.market_pct, 0)} %</b> aller Aktien (${esc(s.region)})
            ${isNum(d) ? `<br>Seit gestern: <b class="${cls(d)}">${d > 0 ? "+" : ""}${num(d, 1)}</b>${s.verdict_prev && s.verdict_prev !== s.verdict ? ` (vorher ${esc(s.verdict_prev)})` : ""}` : ""}</p></div></div>
        <div class="cats" style="margin-top:14px">${catRows}</div>
        <div class="muted" style="font-size:12px;margin-top:6px">Punkte 0–100, Strich = Durchschnitt der Vergleichsgruppe. Datenabdeckung ${pct(s.coverage, 0, false)}.</div>
      </div>
      <div class="panel">
        <h3>Stärken</h3>${s.pros?.length ? `<ul class="pc pros">${s.pros.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : '<p class="muted">Keine herausragenden Stärken.</p>'}
        <h3 style="margin-top:14px">Schwächen</h3>${s.cons?.length ? `<ul class="pc cons">${s.cons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : '<p class="muted">Keine auffälligen Schwächen.</p>'}
        ${s.warn?.length ? `<div class="warn">${s.warn.map((w) => `<div>⚠ ${esc(w)}</div>`).join("")}</div>` : ""}
      </div>
    </div>
    <div class="panel"><h2>Kursentwicklung 1 Jahr vs. ${esc(bName)}</h2><div class="chart" id="chart"><div class="loading">Lade Kursverlauf …</div></div>
      <table class="mt" style="margin-top:10px"><thead><tr><th>Zeitraum</th><th>Aktie</th><th>${esc(bName)}</th><th>Differenz</th></tr></thead><tbody>
      ${perfRow("1 Monat", s.ret1m, s.b_ret1m)}${perfRow("3 Monate", s.ret3m, s.b_ret3m)}${perfRow("6 Monate", s.ret6m, s.b_ret6m)}${perfRow("1 Jahr", s.ret1y, s.b_ret1y)}</tbody></table></div>
    <div class="panel"><h2>Kennzahlen im Vergleich</h2><div class="scroll"><table class="mt">
      <thead><tr><th>Kennzahl</th><th>Aktie</th><th>Median ${esc(s.peer_level)} (${grp.n})</th><th>Median Markt ${esc(s.region)}</th><th>Punkte</th></tr></thead>
      <tbody>${metricRows}</tbody></table></div>
      <div class="muted" style="font-size:12px;margin-top:8px">Fundamentaldaten vom ${esc(s.fund_date || "–")}, kursabhängige Kennzahlen auf den aktuellen Kurs umgerechnet. ${isNum(s.n_analysts) ? `${num(s.n_analysts, 0)} Analysten, Kursziel Ø ${money(s.target_mean, s.currency)}.` : ""} ${isNum(s.div_yield) ? `Dividendenrendite ${pct(s.div_yield, 1, false)}.` : ""} ${isNum(s.beta) ? `Beta ${num(s.beta, 2)}.` : ""}</div></div>
    <div class="panel"><h2>Konkurrenten: ${esc(s.peer_group)} <span class="muted" style="font-weight:400;font-size:14px">(${peers.length} Werte)</span></h2>
      <div class="scroll"><table class="list"><thead><tr><th>Aktie</th><th>Urteil</th><th>Note</th><th class="hide-m">Bew.</th><th class="hide-m">Qual.</th><th class="hide-m">Wachst.</th><th class="hide-m">Trend</th><th class="hide-m">KGV erw.</th><th>1 Jahr</th></tr></thead>
      <tbody>${peers.slice(0, 25).map((p) => `<tr data-t="${esc(p.ticker)}" class="${p.ticker === t ? "me" : ""}"><td><div class="nm">${esc(p.name)}</div><div class="tk">${esc(p.ticker)}</div></td>
        <td class="c-v">${vBadge(p.verdict)}</td><td class="c-s">${scoreBar(p.score)}</td><td class="num hide-m">${num(p.c_bewertung, 0)}</td><td class="num hide-m">${num(p.c_qualitaet, 0)}</td>
        <td class="num hide-m">${num(p.c_wachstum, 0)}</td><td class="num hide-m">${num(p.c_trend, 0)}</td><td class="num hide-m">${p.pe_fwd > 0 ? num(p.pe_fwd, 1) : "–"}</td><td class="num c-r ${cls(p.ret1y)}">${pct(p.ret1y, 0)}</td></tr>`).join("")}</tbody></table></div></div>
    <div class="panel" id="about" style="display:none"></div>`;
  bindRows();
  document.getElementById("star").addEventListener("click", (e) => { const on = wlToggle(t); e.target.classList.toggle("on", on); e.target.textContent = on ? "★" : "☆"; });
  try {
    const h = await fetch(`data/d/${safe(t)}.json`).then((r) => r.json());
    if (location.hash !== "#/a/" + encodeURIComponent(t)) return;
    const b = S.bench[s.bench];
    if (b) perfChart(document.getElementById("chart"), h, b, bName); else document.getElementById("chart").innerHTML = "";
    if (h.summary) { const a = document.getElementById("about"); a.style.display = ""; a.innerHTML = `<h2>Über das Unternehmen</h2><p class="summary">${esc(h.summary)}</p>${h.website ? `<a href="${esc(h.website)}" target="_blank" rel="noopener">${esc(h.website)}</a>` : ""}`; }
  } catch { document.getElementById("chart").innerHTML = '<p class="muted">Kursverlauf nicht verfügbar.</p>'; }
}

/* ---------- Methodik ---------- */
function viewMethod() {
  const m = S.meta, cats = m.categories;
  $app.innerHTML = `<div class="panel method"><h1>Wie wird bewertet?</h1>
    <p>Jede Aktie bekommt eine Gesamtnote von 0 bis 100. Sie setzt sich aus sechs Kategorien zusammen:</p>
    <ul>${Object.entries(m.weights).map(([c, w]) => `<li><b>${esc(cats[c])}</b> (${F[0].format(w * 100)} %): ${m.metrics.filter((x) => x.cat === c).map((x) => esc(x.label)).join(", ")}</li>`).join("")}</ul>
    <p><b>Vergleich mit Konkurrenten:</b> Bewertung, Qualität und Wachstum werden innerhalb der eigenen Branche verglichen (mindestens 6 Werte, sonst Sektor). 100 Punkte heißt: bester Wert der Vergleichsgruppe. So wird eine Bank nicht am KGV eines Softwarekonzerns gemessen.</p>
    <p><b>Vergleich mit dem Gesamtmarkt:</b> Trend und relative Stärke messen, wie sich die Aktie gegenüber ihrem Index (S&P 500, STOXX Europe 600 bzw. DAX) entwickelt hat, und werden gegen alle Aktien der Region verglichen.</p>
    <p><b>Einstiegs-Timing:</b> bevorzugt Rücksetzer im intakten Trend – RSI im neutralen Bereich, Kurs 8–20 % unter dem 52-Wochen-Hoch und nahe der 50-Tage-Linie.</p>
    <p><b>Urteil:</b> ab ${m.thresholds["Kaufgelegenheit"]} Punkten „Kaufgelegenheit“, ab ${m.thresholds["Beobachten"]} „Beobachten“, ab ${m.thresholds["Neutral"]} „Neutral“, darunter „Meiden“. Aktien im intakten Abwärtstrend werden nie als Kaufgelegenheit eingestuft. Fehlen für mehr als 40 % der Gewichtung Daten, gibt es kein Urteil.</p>
    <p class="muted">Die Daten stammen von Yahoo Finance und werden jeden Werktag nach US-Börsenschluss aktualisiert. Sie können Lücken oder Fehler enthalten. Die Auswertung ist ein Filter für eigene Recherche, keine Anlageberatung.</p></div>`;
}

/* ---------- Router ---------- */
function route() {
  const h = location.hash || "#/";
  document.querySelectorAll(".tabs a").forEach((a) => a.classList.toggle("on", (h === "#/" && a.dataset.tab === "home") || h.startsWith("#/" + a.dataset.tab)));
  if (h.startsWith("#/a/")) viewDetail(decodeURIComponent(h.slice(4)));
  else if (h.startsWith("#/liste")) viewList(false);
  else if (h.startsWith("#/merkliste")) viewList(true);
  else if (h.startsWith("#/methodik")) viewMethod();
  else viewHome();
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);
load().then(route).catch((e) => { $app.innerHTML = `<div class="panel">Daten konnten nicht geladen werden (${esc(e.message)}). Läuft die tägliche Aktualisierung schon?</div>`; });
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
