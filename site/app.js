(() => {
"use strict";
const $ = (s) => document.querySelector(s);
const MAX = 6;
const EPOCH = new Date(2026, 11, 17);
const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const MONTHS_FULL = ["January","February","March","April","May","June","July","August","September","October","November","December"];
const KEY = "marathonle.v1";
const RACES = window.MARATHONS;
const BYID = Object.fromEntries(RACES.map((r) => [r.id, r]));

/* ---------------------------------------------------------------- persistence */
const blank = () => ({ settings: { units: "km", cb: false }, stats: { played: 0, won: 0, streak: 0, best: 0, dist: [0,0,0,0,0,0], last: null }, daily: null });
let store;
try { store = Object.assign(blank(), JSON.parse(localStorage.getItem(KEY) || "{}")); } catch { store = blank(); }
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(store)); } catch {} };

/* ---------------------------------------------------------------- helpers */
const norm = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9 ]+/g, " ").replace(/\s+/g, " ").trim();
RACES.forEach((r) => (r.hay = norm(`${r.n} ${r.c} ${r.co}`)));
const rad = (d) => (d * Math.PI) / 180;
const deg = (r) => (r * 180) / Math.PI;
function dist(a, b) {
  const dp = rad(b.la - a.la), dl = rad(b.lo - a.lo);
  const h = Math.sin(dp / 2) ** 2 + Math.cos(rad(a.la)) * Math.cos(rad(b.la)) * Math.sin(dl / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}
function bearing(a, b) {
  const dl = rad(b.lo - a.lo);
  const y = Math.sin(dl) * Math.cos(rad(b.la));
  const x = Math.cos(rad(a.la)) * Math.sin(rad(b.la)) - Math.sin(rad(a.la)) * Math.cos(rad(b.la)) * Math.cos(dl);
  return (deg(Math.atan2(y, x)) + 360) % 360;
}
const fmtDist = (km) => {
  const u = store.settings.units === "mi";
  const v = u ? km * 0.621371 : km;
  return (v < 10 ? v.toFixed(1) : Math.round(v).toLocaleString()) + (u ? " mi" : " km");
};
const fmtTime = (m) => `${Math.floor(m / 60)}:${String(Math.round(m % 60)).padStart(2, "0")}`;
const fmtField = (n) => (n >= 10000 ? Math.round(n / 1000) + "k" : n >= 1000 ? (n / 1000).toFixed(1) + "k" : String(n));
const tier = (r) => (r.fl.includes("M") ? "Major" : r.fl.includes("A") ? "Abbott" : "Open");
const STYLE = { loop: "Loop", p2p: "Point-to-point", outback: "Out & back" };
const arrow = (b) => `<svg viewBox="0 0 24 24" style="transform:rotate(${b}deg)"><path d="M12 2l7 9h-4.5v11h-5V11H5z" fill="currentColor"/></svg>`;
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.add("show"); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove("show"), 1800); }

function decode(str) {
  const pts = []; let i = 0, la = 0, lo = 0;
  while (i < str.length) {
    for (const axis of [0, 1]) {
      let s = 0, v = 0, b;
      do { b = str.charCodeAt(i++) - 63; v |= (b & 31) << s; s += 5; } while (b >= 32);
      const d = v & 1 ? ~(v >> 1) : v >> 1;
      if (axis === 0) la += d; else lo += d;
    }
    pts.push([la / 1e5, lo / 1e5]);
  }
  return pts;
}

/* ---------------------------------------------------------------- answer selection */
function mulberry(a) { return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const dayNumber = () => { const n = new Date(); return Math.round((new Date(n.getFullYear(), n.getMonth(), n.getDate()) - EPOCH) / 864e5); };
function dailyAnswer(day) {
  const order = RACES.map((_, i) => i), rnd = mulberry(20261217);
  for (let i = order.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [order[i], order[j]] = [order[j], order[i]]; }
  return RACES[order[((day % order.length) + order.length) % order.length]];
}

/* ---------------------------------------------------------------- game state */
let mode = "daily", answer, guesses = [], over = false, won = false, day;
function startGame(m) {
  mode = m;
  $("#mode-daily").classList.toggle("on", m === "daily");
  $("#mode-practice").classList.toggle("on", m === "practice");
  $("#result").hidden = true; $("#guesses").innerHTML = ""; $("#guess").value = ""; selected = null;
  if (m === "daily") {
    day = dayNumber(); answer = dailyAnswer(day);
    $("#game-no").textContent = `Daily #${day + 1}`;
    const d = store.daily;
    guesses = d && d.day === day ? d.guesses.slice() : [];
    if (!d || d.day !== day) { store.daily = { day, guesses: [] }; save(); }
  } else {
    answer = RACES[Math.floor(Math.random() * RACES.length)]; guesses = [];
    $("#game-no").textContent = "Practice round";
  }
  won = guesses.includes(answer.id); over = won || guesses.length >= MAX;
  drawMap(); $("#guesses").innerHTML = "";
  guesses.forEach((id, i) => addRow(BYID[id], false));
  refresh();
}

/* ---------------------------------------------------------------- map */
let map, routeLayer, tiles;
function drawMap() {
  if (!map) {
    map = L.map("map", { zoomControl: true, attributionControl: true, zoomSnap: 0.25, worldCopyJump: false });
    map.attributionControl.setPrefix(false);
  }
  if (routeLayer) routeLayer.remove();
  if (tiles) { tiles.remove(); tiles = null; }
  const pts = decode(window.ROUTES[answer.id]);
  const g = L.layerGroup();
  L.polyline(pts, { color: "#0a0d11", weight: 8, opacity: 0.9, lineJoin: "round" }).addTo(g);
  L.polyline(pts, { color: "#fc4c02", weight: 4.5, opacity: 1, lineJoin: "round" }).addTo(g);
  const pin = (ll, cls, z) => L.marker(ll, { zIndexOffset: z, interactive: false, icon: L.divIcon({ className: "", html: `<div class="pin ${cls}"></div>`, iconSize: [16, 16], iconAnchor: [8, 8] }) }).addTo(g);
  pin(pts[pts.length - 1], "f", 100); pin(pts[0], "s", 200);
  routeLayer = g.addTo(map);
  const b = L.latLngBounds(pts);
  map.invalidateSize(); map.fitBounds(b, { padding: [36, 36], animate: false });
  map.setMinZoom(map.getZoom() - 3);
  $("#mapnote").style.display = "none";
}
function showBasemap() {
  if (tiles) return;
  tiles = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", { maxZoom: 18, maxNativeZoom: 16, opacity: 0.9,
    attribution: "Tiles © Esri — Esri, HERE, Garmin, OpenStreetMap contributors" }).addTo(map);
  tiles.bringToBack();
}

/* ---------------------------------------------------------------- clues */
function renderClues() {
  const wrong = guesses.filter((g) => g !== answer.id).length;
  const full = over;
  const C = (label, val, need, fresh) => {
    const open = full || wrong >= need;
    return `<div class="chip ${open ? "" : "locked"} ${open && fresh === wrong && !full ? "fresh" : ""}"><div><small>${label}</small><b>${open ? val : `🔒 after ${need} misses`}</b></div></div>`;
  };
  const span = `${fmtDist(answer.w)} × ${fmtDist(answer.h)}`;
  $("#clues").innerHTML =
    C("Course type", STYLE[answer.s], 0) + C("Course span", span, 0) +
    C("Continent", answer.ct, 2, 2) + C("Basemap", "Faint map unlocked", 3, 3) +
    C("Country", answer.co, 4, 4) + C("City starts with", answer.c[0].toUpperCase(), 5, 5);
  if (full || wrong >= 3) showBasemap();
}

/* ---------------------------------------------------------------- guess rows */
function rate(guess) {
  const a = answer, g = guess;
  const d = dist(g, a), hit = g.id === a.id;
  const tiles = [];
  tiles.push({ cls: hit ? "g" : d < 500 ? "y" : "", big: hit ? "0" : fmtDist(d), sub: hit ? "✓" : arrow(bearing(g, a)) + `<br>${Math.max(0, Math.round(100 - (d / 20015) * 100))}% close` });
  const dm = a.m - g.m;
  tiles.push({ cls: dm === 0 ? "g" : Math.abs(dm) === 1 ? "y" : "", big: MONTHS[g.m - 1], sub: dm === 0 ? "✓" : dm > 0 ? `▼ later` : `▲ earlier` });
  const ratio = a.f / g.f;
  tiles.push({ cls: Math.abs(ratio - 1) <= 0.2 ? "g" : ratio < 1.6 && ratio > 1 / 1.6 ? "y" : "", big: fmtField(g.f), sub: Math.abs(ratio - 1) <= 0.2 ? "≈ same" : ratio > 1 ? "▲ more" : "▼ fewer" });
  const dt = a.t - g.t;
  tiles.push({ cls: Math.abs(dt) <= 6 ? "g" : Math.abs(dt) <= 15 ? "y" : "", big: fmtTime(g.t), sub: Math.abs(dt) <= 6 ? "≈ same" : dt > 0 ? "▲ slower" : "▼ faster" });
  tiles.push({ cls: g.co === a.co ? "g" : g.ct === a.ct ? "y" : "", big: g.co === a.co ? "Country" : g.ct === a.ct ? "Continent" : "No", sub: g.co === a.co ? "✓" : g.ct === a.ct ? "same continent" : "other" });
  tiles.push({ cls: tier(g) === tier(a) ? "g" : "", big: tier(g), sub: tier(g) === tier(a) ? "✓" : tier(a) === "Open" ? "answer: open" : `answer: ${tier(a)}` });
  return tiles;
}
function addRow(g) {
  const t = rate(g);
  const row = document.createElement("div");
  row.className = "grow";
  row.innerHTML = `<div class="gname"><b>${g.n}</b><small>${g.c}, ${g.co}</small></div>` +
    t.map((x) => `<div class="tile ${x.cls}"><div class="big">${x.big}</div><div class="sub">${x.sub}</div></div>`).join("");
  $("#guesses").prepend(row);
  $("#legend-hint").style.display = "none";
}
const emoji = (g) => rate(g).map((t) => (t.cls === "g" ? "🟩" : t.cls === "y" ? "🟨" : "⬛")).join("");

/* ---------------------------------------------------------------- submit */
function submit(r) {
  if (over || !r || guesses.includes(r.id)) { if (r && guesses.includes(r.id)) toast("Already guessed"); return; }
  guesses.push(r.id); addRow(r);
  if (mode === "daily") { store.daily = { day, guesses: guesses.slice() }; }
  won = r.id === answer.id; over = won || guesses.length >= MAX;
  if (over && mode === "daily") recordStat();
  save(); $("#guess").value = ""; selected = null; refresh();
  if (over) $("#result").scrollIntoView({ behavior: "smooth", block: "nearest" });
}
function recordStat() {
  const s = store.stats;
  s.played++;
  if (won) { s.won++; s.dist[guesses.length - 1]++; }
  s.streak = won ? (s.last === day - 1 ? s.streak + 1 : 1) : 0;
  s.best = Math.max(s.best, s.streak); s.last = won ? day : s.last;
}

function refresh() {
  $("#guess-count").textContent = guesses.length;
  $("#guess").disabled = over; $("#btn-guess").disabled = over || !selected;
  $("#guessbar").style.display = over ? "none" : "";
  renderClues();
  if (!over) { $("#result").hidden = true; return; }
  const r = $("#result");
  r.hidden = false; r.className = "result " + (won ? "win" : "lose");
  const src = answer.k === "osm" ? `<span class="badge osm">Course: OpenStreetMap route data</span>` :
    answer.k === "official" ? `<span class="badge osm">Course: hand-traced from the real route</span>` :
    `<span class="badge">Illustrative route near ${answer.c} (not the official course)</span>`;
  r.innerHTML = `<h2>${won ? (guesses.length === 1 ? "Hole in one! 🏅" : `Nailed it in ${guesses.length}! 🏅`) : "Out of guesses 😮‍💨"}</h2>
    <p class="sub">${won ? "It was" : "The answer was"} <b>${answer.n}</b> — ${answer.c}, ${answer.co}</p>
    ${src}
    <div class="facts">
      <div class="fact"><small>When</small><b>${MONTHS_FULL[answer.m - 1]}</b></div>
      <div class="fact"><small>Finishers (≈)</small><b>${answer.f.toLocaleString()}</b></div>
      <div class="fact"><small>Avg finish (≈)</small><b>${fmtTime(answer.t)}</b></div>
      <div class="fact"><small>Tier</small><b>${tier(answer) === "Open" ? "Open race" : tier(answer) === "Major" ? "World Marathon Major" : "Abbott age-group qualifier"}</b></div>
    </div>
    <div class="actions">
      <button class="primary" id="btn-share">Share result</button>
      <a href="https://www.google.com/search?q=${encodeURIComponent(answer.n + " marathon " + answer.c)}" target="_blank" rel="noopener">Learn about the race ↗</a>
      <button id="btn-new">${mode === "daily" ? "Play a practice round" : "Another practice round"}</button>
    </div>
    ${mode === "daily" ? `<div class="countdown" id="countdown"></div>` : ""}`;
  $("#btn-share").onclick = share; $("#btn-new").onclick = () => startGame("practice");
  tick();
}
function share() {
  const head = `Marathonle ${mode === "daily" ? "#" + (day + 1) : "(practice)"} ${won ? guesses.length : "X"}/${MAX}`;
  const text = head + "\n" + guesses.map((id) => emoji(BYID[id])).join("\n");
  (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).then(() => toast("Copied to clipboard"), () => toast("Couldn't copy"));
}
function tick() {
  const el = $("#countdown"); if (!el) return;
  const n = new Date(), t = new Date(n.getFullYear(), n.getMonth(), n.getDate() + 1) - n;
  el.textContent = `Next daily marathon in ${Math.floor(t / 36e5)}h ${Math.floor((t % 36e5) / 6e4)}m`;
  clearTimeout(tick.t); tick.t = setTimeout(tick, 30000);
}

/* ---------------------------------------------------------------- autocomplete */
let selected = null, matches = [], act = -1;
const input = $("#guess"), box = $("#suggest");
function search(q) {
  q = norm(q); if (!q) return [];
  const out = [];
  for (const r of RACES) {
    const nn = norm(r.n);
    let s = -1;
    if (nn.startsWith(q)) s = 0; else if (nn.includes(" " + q)) s = 1; else if (r.hay.includes(q)) s = 2;
    else if (q.split(" ").every((w) => r.hay.includes(w))) s = 3;
    if (s >= 0) out.push([s + (r.fl ? -0.5 : 0), r]);
  }
  return out.sort((a, b) => a[0] - b[0] || b[1].f - a[1].f).slice(0, 8).map((x) => x[1]);
}
function renderSuggest() {
  if (!matches.length) { box.hidden = true; return; }
  box.innerHTML = matches.map((r, i) => `<li data-i="${i}" class="${i === act ? "act" : ""} ${guesses.includes(r.id) ? "used" : ""}"><span>${r.n}</span><small>${r.c}, ${r.co}</small></li>`).join("");
  box.hidden = false;
}
function choose(r) { selected = r; input.value = r.n; matches = []; box.hidden = true; $("#btn-guess").disabled = false; }
input.addEventListener("input", () => { selected = null; $("#btn-guess").disabled = true; matches = search(input.value); act = matches.length ? 0 : -1; renderSuggest();
  const exact = RACES.find((r) => norm(r.n) === norm(input.value)); if (exact) { selected = exact; $("#btn-guess").disabled = false; } });
input.addEventListener("keydown", (e) => {
  if (e.key === "ArrowDown" && matches.length) { act = (act + 1) % matches.length; renderSuggest(); e.preventDefault(); }
  else if (e.key === "ArrowUp" && matches.length) { act = (act - 1 + matches.length) % matches.length; renderSuggest(); e.preventDefault(); }
  else if (e.key === "Escape") { box.hidden = true; }
  else if (e.key === "Enter") {
    e.preventDefault();
    if (matches.length && act >= 0) choose(matches[act]);
    else if (selected) submit(selected);
  }
});
box.addEventListener("mousedown", (e) => { const li = e.target.closest("li"); if (li) { e.preventDefault(); choose(matches[+li.dataset.i]); input.focus(); } });
document.addEventListener("click", (e) => { if (!e.target.closest(".inputwrap")) box.hidden = true; });
$("#btn-guess").onclick = () => selected && submit(selected);

/* ---------------------------------------------------------------- dialogs & settings */
$("#btn-help").onclick = () => $("#dlg-help").showModal();
$("#btn-settings").onclick = () => $("#dlg-settings").showModal();
$("#btn-stats").onclick = () => {
  const s = store.stats, mx = Math.max(1, ...s.dist);
  $("#stats-body").innerHTML = `<div class="statgrid"><div><b>${s.played}</b><small>Played</small></div><div><b>${s.played ? Math.round((s.won / s.played) * 100) : 0}%</b><small>Win rate</small></div><div><b>${s.streak}</b><small>Streak</small></div><div><b>${s.best}</b><small>Best</small></div></div>
  <h3 style="margin:0 0 6px;font-size:13px;color:var(--muted)">GUESS DISTRIBUTION (DAILY)</h3>` +
    s.dist.map((n, i) => `<div class="bar"><span>${i + 1}</span><i style="width:${Math.max(8, (n / mx) * 100)}%">${n}</i></div>`).join("");
  $("#dlg-stats").showModal();
};
$("#set-units").value = store.settings.units;
$("#set-units").onchange = (e) => { store.settings.units = e.target.value; save(); guesses.forEach(() => {}); startGameKeep(); };
$("#set-cb").checked = store.settings.cb; document.body.classList.toggle("cb", store.settings.cb);
$("#set-cb").onchange = (e) => { store.settings.cb = e.target.checked; document.body.classList.toggle("cb", e.target.checked); save(); };
$("#btn-reset").onclick = () => { if (confirm("Reset all stats and today's progress?")) { store = blank(); save(); location.reload(); } };
function startGameKeep() { const g = guesses.slice(), a = answer; $("#guesses").innerHTML = ""; g.forEach((id) => addRow(BYID[id])); renderClues(); if (over) refresh(); }
$("#mode-daily").onclick = () => startGame("daily");
$("#mode-practice").onclick = () => startGame("practice");

startGame("daily");
if (!localStorage.getItem(KEY + ".seen")) { try { localStorage.setItem(KEY + ".seen", "1"); } catch {} setTimeout(() => $("#dlg-help").showModal(), 300); }
window.addEventListener("resize", () => map && map.invalidateSize());
})();
