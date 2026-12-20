// Kijkstand: mappen, raster, groot beeld. POSTs: omzetten, Toon in Verkenner, weggooien (naar quarantaine) en Ctrl+Z.
"use strict";
const $ = (id) => document.getElementById(id);
const bestandUrl = (pad) => "/api/kijk/bestand?pad=" + encodeURIComponent(pad);
const dagTekst = (d) => {
  if (!d) return "Zonder datum";
  const t = new Date(d + "T12:00:00");
  return t.toLocaleDateString("nl-NL", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
};

let boom = [], open = null, items = [], dagen = [], index = -1, sel = new Set(), bezig = false;
const opslag = {
  lees(sleutel, standaard) {
    try { const raw = localStorage.getItem("ltc_kijk_" + sleutel); return raw ? JSON.parse(raw) : standaard; }
    catch (e) { return standaard; }
  },
  schrijf(sleutel, waarde) {
    try { localStorage.setItem("ltc_kijk_" + sleutel, JSON.stringify(waarde)); }
    catch (e) { /* opslag niet beschikbaar */ }
  },
};

const thumbGroot = (pad) => "/api/thumb?groot=1&pad=" + encodeURIComponent(pad);
let zoom = { z: 1, x: 0, y: 0 }, rotatie = 0, tikken = 0;
let infoOpen = false, stripVerborgen = false, diaAan = false, diaTimer = 0;

function zetZijbalk(open_) {
  const app = $("kijkapp"), knop = $("zijbalkknop"), sluier = $("ksluier");
  if (!app || !knop) return;
  const nieuw = open_ === undefined ? !app.classList.contains("mappen-open") : !!open_;
  app.classList.toggle("mappen-open", nieuw);
  knop.setAttribute("aria-expanded", String(nieuw));
  if (sluier) sluier.hidden = !nieuw;
}

// ---------- mappen ----------
let ingeklapt = new Set(Array.isArray(opslag.lees("jaren_dicht", [])) ? opslag.lees("jaren_dicht", []) : []);

const legeStaat = (icoon, tekst) =>
  el("div", { class: "kleegstaat" }, el("span", { class: "kico", "aria-hidden": "true" }, icoon), el("p", {}, tekst));

function schakelJaar(j) {
  if (ingeklapt.has(j)) ingeklapt.delete(j); else ingeklapt.add(j);
  opslag.schrijf("jaren_dicht", [...ingeklapt]);
  tekenMappen();
}

function tekenMappen() {
  const z = $("zoek").value.trim().toLowerCase();
  const perJaar = new Map();
  for (const b of boom) {
    if (z && !b.rel.toLowerCase().includes(z)) continue;
    const jaar = b.rel.split("/")[0];
    if (!perJaar.has(jaar)) perJaar.set(jaar, []);
    perJaar.get(jaar).push(b);
  }
  const jaren = [...perJaar.keys()].sort().reverse();
  if (!jaren.length) { vul($("mappen"), legeStaat("🔍", "Geen mappen gevonden.")); return; }
  vul($("mappen"), jaren.flatMap((j) => {
    const dicht = !z && ingeklapt.has(j);
    const kop = el("button", { class: "kjaarknop", type: "button", "aria-expanded": String(!dicht), onclick: () => schakelJaar(j) },
      el("span", { class: "kpijl", "aria-hidden": "true" }, "▾"), el("span", { class: "kjaar" }, j));
    if (dicht) return [kop];
    return [kop, ...perJaar.get(j).map((b) => el("button", {
      class: "kmap" + (b.rel === open ? " aan" : "") + (b.n === 0 ? " leegmap" : ""),
      type: "button", title: b.rel, onclick: () => openMap(b.rel),
    },
    el("span", { style: `padding-left:${Math.max(0, b.rel.split("/").length - 2) * 12}px` },
      b.rel.includes("/") ? b.rel.split("/").pop() : "Losse foto's"),
    el("span", { class: "n" }, String(b.n))))];
  }));
}

const _maatInit = opslag.lees("maat", "m");
let rasterMaat = ["s", "m", "l"].includes(_maatInit) ? _maatInit : "m";
let voorlaadTimer = 0, voorlaadRing = [], scrollTimer = 0;

function zetRasterMaat(m) {
  if (!["s", "m", "l"].includes(m)) return;
  rasterMaat = m;
  $("raster").dataset.maat = m;
  for (const id of ["s", "m", "l"]) {
    const b = $("maat-" + id);
    if (b) b.setAttribute("aria-pressed", String(id === m));
  }
  opslag.schrijf("maat", m);
}

function beweegRasterFocus(k) {
  const knoppen = [...$("raster").querySelectorAll(".kfoto")];
  if (!knoppen.length) return false;
  const actief = document.activeElement;
  let idx = knoppen.indexOf(actief);
  if (idx < 0) {
    const eersteSel = knoppen.findIndex((b) => sel.has(b.dataset.pad));
    idx = eersteSel >= 0 ? eersteSel : 0;
  } else if (k === "ArrowRight") idx = Math.min(knoppen.length - 1, idx + 1);
  else if (k === "ArrowLeft") idx = Math.max(0, idx - 1);
  else {
    const r = knoppen[idx].getBoundingClientRect(), cx = r.left + r.width / 2, richting = k === "ArrowDown" ? 1 : -1;
    let beste = idx, besteAfstand = Infinity;
    for (let j = 0; j < knoppen.length; j++) {
      if (j === idx) continue;
      const o = knoppen[j].getBoundingClientRect();
      const dy = (o.top + o.height / 2) - (r.top + r.height / 2);
      if (dy * richting <= r.height * 0.4) continue;
      const d = Math.abs(dy) * 3 + Math.abs((o.left + o.width / 2) - cx);
      if (d < besteAfstand) { besteAfstand = d; beste = j; }
    }
    idx = beste;
  }
  const doel = knoppen[idx];
  doel.focus({ preventScroll: true });
  doel.scrollIntoView({ block: "nearest" });
  sel = new Set([doel.dataset.pad]);
  $("raster").querySelectorAll(".kfoto.sel").forEach((b) => b.classList.remove("sel"));
  doel.classList.add("sel");
  return true;
}

function planVoorladen(i) {
  clearTimeout(voorlaadTimer);
  voorlaadTimer = setTimeout(() => {
    for (const j of [i - 2, i - 1, i + 1, i + 2]) {
      const it = items[j];
      if (!it || it.video) continue;
      const img = new Image();
      img.decoding = "async";
      img.src = thumbGroot(it.pad);
      voorlaadRing.push(img);
      if (voorlaadRing.length > 8) voorlaadRing.shift();
    }
  }, 120);
}

async function openMap(rel, naTonen) {
  open = rel; sel = new Set();
  const jaar = rel.split("/")[0];
  if (ingeklapt.delete(jaar)) opslag.schrijf("jaren_dicht", [...ingeklapt]);
  tekenMappen();
  opslag.schrijf("map", rel);
  if (window.matchMedia("(max-width: 760px)").matches) zetZijbalk(false);
  vul($("raster"), legeStaat("⏳", "Map wordt geladen…"));
  const m = await API.get("/api/bib/map?rel=" + encodeURIComponent(rel));
  if (open !== rel) return;
  dagen = m.dagen.map((d) => ({ ...d, items: d.items.map((it) => ({ ...it, dag: d.dag })) }));
  items = dagen.flatMap((d) => d.items);
  tekenRaster();
  if (naTonen) naTonen();
}

// 19 dec: map weggooien (naar quarantaine, Ctrl+Z = terug); Albums en Screenshots niet
const beschermd = (rel) => ["albums", "screenshots & app-afbeeldingen"].includes((rel || "").split("/")[0].toLowerCase());
function rasterKop() {
  if (!open) return null;
  const maten = el("div", { class: "kmaten", role: "group", "aria-label": "Grootte van miniaturen" },
    ["s", "m", "l"].map((m) => el("button", {
      class: "knop", type: "button", id: "maat-" + m,
      "aria-pressed": String(rasterMaat === m),
      title: `Miniaturen ${m.toUpperCase()}`,
      onclick: () => zetRasterMaat(m),
    }, m.toUpperCase())));
  return el("div", { class: "krasterkop" }, el("strong", {}, open), maten,
    beschermd(open) ? null : el("button", { class: "knop", type: "button", id: "mapweg", title: "Deze map weggooien (naar de quarantaine)",
      onclick: () => vraagMapWeg() }, "🗑 Map weggooien"));
}

function vraagMapWeg() {
  const rel = open, sub = boom.filter((b) => b.rel.startsWith(rel + "/")).length;
  const dlg = el("dialog", { class: "kdialoog", onclose: () => dlg.remove() });
  const ja = el("button", { class: "knop hoofd", type: "button", id: "mapwegja", onclick: async () => {
    ja.disabled = true;
    try {
      const r = await API.post("/api/bib/map/weggooien", { map: rel });
      dlg.close();
      open = null; items = []; dagen = [];
      try { boom = await API.get("/api/bib/boom"); } catch (e) { /* lijst later */ }
      tekenMappen(); vul($("raster"), legeStaat("📁", "Kies links een map om te beginnen."));
      toast(`Map weggegooid (${r.gedaan} bestanden) · Ctrl+Z = terug`);
    } catch (e) { dlg.close(); toast(e.message || "Weggooien lukte niet."); }
  } }, "Weggooien");
  dlg.append(el("h3", {}, "Map weggooien?"),
    el("p", {}, `${rel}: ${items.length} bestanden${sub ? ` en ${sub} submap${sub > 1 ? "pen" : ""}` : ""} gaan naar de quarantaine. Ctrl+Z zet alles terug.`),
    el("div", { class: "kdialoogknoppen" }, ja, el("button", { class: "knop", type: "button", onclick: () => dlg.close() }, "Annuleren")));
  document.body.append(dlg); dlg.showModal(); ja.focus();
}

function tekenRaster() {
  $("raster").dataset.maat = rasterMaat;
  vul($("raster"), rasterKop(), ...(items.length ? dagen.map((d) => el("section", { class: "kdagblok" },
    el("div", { class: "kdag" }, `${dagTekst(d.dag)} · ${d.items.length}`),
    el("div", { class: "kgrid" }, d.items.map((it) => el("button", { class: "kfoto" + (sel.has(it.pad) ? " sel" : ""), type: "button", "data-pad": it.pad, title: it.naam,
      onclick: (e) => klikFoto(e, it) },
      thumb(it.pad, it.naam), it.video ? el("span", { class: "kplay", "aria-hidden": "true" }, "▶") : null)))))
    : [legeStaat("🖼", "Deze map is leeg.")]));
}

function klikFoto(e, it) {
  if (e.ctrlKey || e.metaKey) {                        // Ctrl+klik = meer kiezen
    if (sel.has(it.pad)) sel.delete(it.pad); else sel.add(it.pad);
    e.currentTarget.classList.toggle("sel", sel.has(it.pad));
    return;
  }
  sel = new Set([it.pad]);                             // klik = deze kiezen (en openen)
  document.querySelectorAll(".kfoto.sel").forEach((k) => k.classList.remove("sel"));
  e.currentTarget.classList.add("sel");
  toonGroot(items.indexOf(it));
}

let toastTimer = 0;
function toast(t) {
  const d = $("toast"); d.textContent = t; d.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { d.hidden = true; }, 3000);
}

function zetActieBezig(aan) {
  bezig = !!aan;
  for (const id of ["weg", "mapweg"]) { const b = $(id); if (b) b.disabled = bezig; }
}

async function weggooi(paden) {
  if (bezig || !paden.length) return;
  zetActieBezig(true);
  try {
    const r = await API.post("/api/bib/weggooien", { paden });
    if (!r.gedaan) { toast("Niets weggegooid."); return; }
    const weg = new Set(paden), oud = index;
    dagen = dagen.map((d) => ({ ...d, items: d.items.filter((it) => !weg.has(it.pad)) })).filter((d) => d.items.length);
    items = dagen.flatMap((d) => d.items);
    for (const p of paden) sel.delete(p);
    const b = boom.find((x) => x.rel === open); if (b) b.n = Math.max(0, b.n - r.gedaan);
    tekenMappen(); tekenRaster();
    delete $("strip").dataset.map;
    if (groot()) { if (items.length) toonGroot(Math.min(oud, items.length - 1)); else sluitGroot(); }
    toast("Weggegooid · Ctrl+Z = terug");
  } catch (e) { toast(e.message || "Weggooien lukte niet."); }
  finally { zetActieBezig(false); }
}

async function maakOngedaan() {
  if (bezig) return;
  zetActieBezig(true);
  try {
    const r = await API.post("/api/bib/ongedaan", {});
    toast(`${r.teruggezet || 0} teruggezet`);
    if (!r.teruggezet) return;
    const wasGroot = groot(), oud = index;
    try { boom = await API.get("/api/bib/boom"); } catch (e) { /* oude aantallen laten staan */ }
    delete $("strip").dataset.map;
    if (open) await openMap(open, () => { if (wasGroot && items.length) toonGroot(Math.min(oud, items.length - 1)); else if (wasGroot) sluitGroot(); });
    else tekenMappen();
  } catch (e) { toast(e.message || "Terugzetten lukte niet."); }
  finally { zetActieBezig(false); }
}

// 19 dec: in het app-venster (pywebview) werkt de browser-fullscreen niet; dan het venster zelf volledig scherm
let volAan = false, volStilTimer = 0;
const pyApi = () => window.pywebview && window.pywebview.api && window.pywebview.api.volscherm ? window.pywebview.api : null;
const isVol = () => volAan || !!document.fullscreenElement;
function toonVolChrome() {
  const g = $("groot");
  g.classList.remove("stil");
  clearTimeout(volStilTimer);
  if (!isVol() || !groot()) return;
  volStilTimer = setTimeout(() => {
    if (!isVol() || !groot()) return;
    if (document.querySelector(".kbovenin:hover, .kstrip:hover")) { toonVolChrome(); return; }
    g.classList.add("stil");
  }, 2000);
}
function zetVolKlasse(aan) {
  const g = $("groot"), k = $("volscherm");
  g.classList.toggle("vol", !!aan);
  if (k) {
    k.setAttribute("aria-pressed", String(!!aan));
    k.title = aan ? "Volledig scherm verlaten (F / Esc)" : "Volledig scherm (F)";
  }
  if (aan) toonVolChrome();
  else { clearTimeout(volStilTimer); g.classList.remove("stil"); }
  requestAnimationFrame(() => pasBeeld(true));
}
function schakelVolscherm(aan) {
  const nieuw = aan === undefined ? !isVol() : !!aan;
  const api = pyApi();
  if (api) { api.volscherm(nieuw).then((v) => { volAan = !!v; zetVolKlasse(volAan); }).catch(() => {}); return; }
  if (!nieuw) { if (document.fullscreenElement) document.exitFullscreen().catch(() => {}); else zetVolKlasse(false); }
  else document.documentElement.requestFullscreen().catch(() => {});
}

// ---------- groot beeld ----------
const groot = () => !$("groot").hidden;

let zoomBadgeTimer = 0;
function toonZoomBadge(tekst) {
  const b = $("zoombadge");
  if (!b) return;
  b.textContent = tekst; b.hidden = false;
  clearTimeout(zoomBadgeTimer);
  zoomBadgeTimer = setTimeout(() => { b.hidden = true; }, 1000);
}

function zetZoom(z, x, y, stil = false) {
  const img = $("podium").querySelector("img.kbeeld");
  z = Number(z.toFixed(3));
  zoom = { z, x, y };
  if (!img) return;
  img.style.transform = rotatie ? `translate(${x}px, ${y}px) scale(${z}) rotate(${rotatie}deg)` : `translate(${x}px, ${y}px) scale(${z})`;
  img.classList.toggle("zoom", z > 1);
  if (!stil) toonZoomBadge(Math.round(z * 100) + "%");
}

function begrens() {
  const podium = $("podium"), img = podium.querySelector("img.kbeeld");
  if (!img) return { mx: 0, my: 0 };
  const vw = rotatie % 180 ? img.clientHeight : img.clientWidth;
  const vh = rotatie % 180 ? img.clientWidth : img.clientHeight;
  const mx = (vw * zoom.z - podium.clientWidth) / 2, my = (vh * zoom.z - podium.clientHeight) / 2;
  zoom.x = mx > 0 ? Math.max(-mx, Math.min(mx, zoom.x)) : 0;
  zoom.y = my > 0 ? Math.max(-my, Math.min(my, zoom.y)) : 0;
  return { mx, my };
}

function zoomOp(nieuw, px, py, stil = false) {   // px, py: muis t.o.v. midden van het podium
  nieuw = Math.max(1, Math.min(8, nieuw));
  if (nieuw > 1) { const b = $("podium").querySelector("img.kbeeld"); if (b && b.wissel) b.wissel(); }
  if (nieuw <= 1.001) {
    zoom = { z: 1, x: 0, y: 0 };
    zetZoom(1, 0, 0, stil);
    return;
  }
  const f = nieuw / zoom.z;
  zoom.x = px - (px - zoom.x) * f; zoom.y = py - (py - zoom.y) * f; zoom.z = nieuw;
  begrens(); zetZoom(zoom.z, zoom.x, zoom.y, stil);
}

function zoomEchtePixels() {
  const img = $("podium").querySelector("img.kbeeld");
  if (!img) return;
  if (img.wissel) img.wissel();
  const pas100 = () => {
    const doel = img.clientWidth ? Math.max(1, Math.min(8, img.naturalWidth / img.clientWidth)) : 1;
    zoomOp(doel, 0, 0, true);
    toonZoomBadge("100%");
  };
  if (img.dataset.origineel === "1") pas100();
  else { img.naOrigineel = pas100; toonZoomBadge("100%"); }
}

function panMetPijl(k) {
  if (zoom.z <= 1 || !$("podium").querySelector("img.kbeeld")) return false;
  const { mx, my } = begrens(), stap = 80;
  if (k === "ArrowLeft" || k === "ArrowRight") {
    if (mx <= 0.5) return false;
    zoom.x += k === "ArrowLeft" ? stap : -stap;
  } else if (k === "ArrowUp" || k === "ArrowDown") {
    if (my <= 0.5) return false;
    zoom.y += k === "ArrowUp" ? stap : -stap;
  } else return false;
  begrens(); zetZoom(zoom.z, zoom.x, zoom.y, true);
  return true;
}

function pasBeeld(stil = true) {
  const podium = $("podium"), img = podium.querySelector("img.kbeeld");
  if (!img || !img.naturalWidth || !img.naturalHeight) return;
  const pw = podium.clientWidth, ph = podium.clientHeight;
  if (!pw || !ph) return;
  const nw = img.naturalWidth, nh = img.naturalHeight;
  const s = rotatie % 180 ? Math.min(pw / nh, ph / nw) : Math.min(pw / nw, ph / nh);
  img.style.width = Math.max(1, Math.round(nw * s)) + "px";
  img.style.height = Math.max(1, Math.round(nh * s)) + "px";
  begrens(); zetZoom(zoom.z, zoom.x, zoom.y, stil);
}

function tekenInfo() {
  const paneel = $("info");
  if (!paneel) return;
  paneel.hidden = !infoOpen;
  if (!infoOpen) return;
  const it = items[index];
  if (!it) { vul(paneel, el("p", { class: "leeg" }, "Geen bestand gekozen.")); return; }
  const img = $("podium").querySelector("img.kbeeld"), vid = $("podium").querySelector("video");
  const afm = img && img.naturalWidth ? `${img.naturalWidth} × ${img.naturalHeight} px`
    : (vid && vid.videoWidth ? `${vid.videoWidth} × ${vid.videoHeight} px` : "Bezig met laden…");
  const datum = dagTekst(it.dag) + (it.tijd ? ` · ${it.tijd}` : "");
  const rijen = [
    ["Naam", it.naam],
    ["Datum", datum],
    ["Map", open || "–"],
    it.gps && it.gps.length === 2 ? ["GPS", `${Number(it.gps[0]).toFixed(5)}, ${Number(it.gps[1]).toFixed(5)}`] : null,
    ["Afmeting", afm],
    ["Video", it.video ? "Ja" : "Nee"],
  ].filter(Boolean);
  vul(paneel,
    el("div", { class: "kinfo-kop" }, el("h3", {}, "Gegevens"),
      el("button", { class: "knop stil", type: "button", title: "Sluiten (I)", onclick: () => schakelInfo(false) }, "✕")),
    el("dl", { class: "kinfo-rij" }, rijen.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])));
}

function schakelInfo(aan) {
  infoOpen = aan === undefined ? !infoOpen : !!aan;
  const k = $("infoknop"); if (k) k.setAttribute("aria-pressed", String(infoOpen));
  tekenInfo();
  requestAnimationFrame(() => pasBeeld(true));
}

function draaiBeeld() {
  const img = $("podium").querySelector("img.kbeeld");
  if (!img) return;
  rotatie = (rotatie + 90) % 360;
  pasBeeld(true);
  zetZoom(zoom.z, zoom.x, zoom.y, true);
}

function schakelStrip(aan) {
  stripVerborgen = aan === undefined ? !stripVerborgen : !!aan;
  $("strip").hidden = stripVerborgen;
  $("groot").classList.toggle("zonder-strip", stripVerborgen);
  requestAnimationFrame(() => pasBeeld(true));
}

function planVolgendeDia() {
  clearTimeout(diaTimer);
  if (!diaAan || !groot() || items.length < 2) return;
  const v = $("podium").querySelector("video");
  if (v) {
    v.loop = false;
    const h = $("vherhaal"); if (h) h.setAttribute("aria-pressed", "false");
    v.addEventListener("ended", () => { if (diaAan && groot()) toonGroot((index + 1) % items.length); }, { once: true });
    return;
  }
  diaTimer = setTimeout(() => { if (diaAan && groot()) toonGroot((index + 1) % items.length); }, 3000);
}

function schakelDia(aan) {
  diaAan = aan === undefined ? !diaAan : !!aan;
  const k = $("diaknop");
  if (k) { k.setAttribute("aria-pressed", String(diaAan)); k.firstChild.textContent = diaAan ? "⏸" : "▶"; }
  clearTimeout(diaTimer);
  if (diaAan && groot()) { toast("Diavoorstelling gestart · S of Esc stopt"); planVolgendeDia(); }
  else if (!diaAan && aan === undefined) toast("Diavoorstelling gestopt");
}

function schakelHelp() {
  const dlg = $("helpdialoog");
  if (!dlg) return;
  if (dlg.open) dlg.close(); else dlg.showModal();
}

function zetLader(aan) {
  const l = $("podium").querySelector(".klader");
  if (l) l.hidden = !aan;
}

function maakFoto(it) {
  const img = el("img", { class: "kbeeld", alt: it.naam, draggable: "false", src: thumbGroot(it.pad) });
  img.addEventListener("load", () => { zetLader(false); pasBeeld(true); if (infoOpen) tekenInfo(); });
  img.addEventListener("error", () => zetLader(false));
  const tok = tikken;                                  // eerst de snelle groot-miniatuur, origineel volgt op de achtergrond
  let gevraagd = false;
  img.wissel = () => {
    if (gevraagd) return; gevraagd = true;
    const n = new Image();
    n.onload = () => {
      if (!img.isConnected || tok !== tikken) return;
      img.dataset.origineel = "1";
      img.classList.add("direct");
      img.src = n.src;
      pasBeeld(true);
      if (infoOpen) tekenInfo();
      requestAnimationFrame(() => img.classList.remove("direct"));
      if (img.naOrigineel) { const fn = img.naOrigineel; img.naOrigineel = null; fn(); }
    };
    n.src = bestandUrl(it.pad);
  };
  setTimeout(() => { if (img.isConnected && tok === tikken) img.wissel(); }, 400);
  const rel = (e) => { const r = $("podium").getBoundingClientRect(); return [e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2]; };
  img.addEventListener("wheel", (e) => {
    e.preventDefault();
    const [px, py] = rel(e);
    const factor = e.ctrlKey ? Math.max(0.5, Math.min(2, Math.exp(-e.deltaY * 0.01))) : Math.pow(1.25, Math.max(-1, Math.min(1, -e.deltaY / 100)));
    zoomOp(zoom.z * factor, px, py);
  }, { passive: false });
  img.addEventListener("dblclick", (e) => {
    e.preventDefault();
    const [px, py] = rel(e);
    if (zoom.z > 1.01) zoomOp(1, 0, 0); else zoomOp(2.5, px, py);
  });
  img.addEventListener("pointerdown", (e) => {
    if (zoom.z <= 1) return;
    img.setPointerCapture(e.pointerId);
    img.classList.add("sleept");
    const sx = e.clientX - zoom.x, sy = e.clientY - zoom.y;
    const beweeg = (m) => { zoom.x = m.clientX - sx; zoom.y = m.clientY - sy; begrens(); zetZoom(zoom.z, zoom.x, zoom.y, true); };
    const klaar = () => {
      img.classList.remove("sleept");
      img.removeEventListener("pointermove", beweeg); img.removeEventListener("pointerup", klaar); img.removeEventListener("pointercancel", klaar);
    };
    img.addEventListener("pointermove", beweeg); img.addEventListener("pointerup", klaar); img.addEventListener("pointercancel", klaar);
  });
  return img;
}

const tijdTekst = (t) => { t = isFinite(t) ? Math.max(0, Math.floor(t)) : 0; return Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0"); };
const SNELHEDEN = [1, 1.5, 2];
const _volInit = opslag.lees("vol", null);
let volume = _volInit && typeof _volInit.v === "number"
  ? { v: Math.max(0, Math.min(1, _volInit.v)), mute: !!_volInit.mute }
  : { v: 1, mute: false };

function videobalk(v, doos) {
  const play = el("button", { id: "vplay", type: "button", title: "Afspelen / pauzeren (spatie / K)" }, "⏸");
  const tijd = el("span", { id: "vtijd" }, "0:00 / 0:00");
  const buf = el("i", { class: "vbuf" }), speel = el("i", { class: "vspeel" });
  const tip = el("span", { class: "vtip", hidden: true }, "0:00");
  const lijn = el("div", { id: "vlijn", title: "Spoelen" }, buf, speel, tip);
  const herhaal = el("button", { id: "vherhaal", class: "vherhaal", type: "button", "aria-pressed": "false", title: "Herhalen" }, "🔁");
  const mute = el("button", { class: "vmute", type: "button", title: "Dempen (M)" }, volume.mute || volume.v === 0 ? "🔇" : "🔊");
  const vol = el("input", { class: "vvol", type: "range", min: "0", max: "1", step: "0.05", value: String(volume.mute ? 0 : volume.v), "aria-label": "Volume" });
  const snel = el("button", { class: "vsnel", type: "button", title: "Snelheid" }, "1×");
  const scherm = el("button", { class: "vscherm", type: "button", title: "Volledig scherm (F)" }, "⛶");
  const balk = el("div", { id: "vbalk", class: "vbalk" }, play, tijd, lijn, herhaal, mute, vol, snel, scherm);
  v.volume = volume.v; v.muted = volume.mute;
  const wissel = () => { if (v.paused) v.play().catch(() => {}); else v.pause(); };
  const teken = () => {
    const d = v.duration, ok = isFinite(d) && d > 0;
    tijd.textContent = `${tijdTekst(v.currentTime)} / ${tijdTekst(d)}`;
    speel.style.width = ok ? (100 * v.currentTime / d) + "%" : "0";
    let b = 0; try { for (let k = 0; k < v.buffered.length; k++) if (v.buffered.start(k) <= v.currentTime + 0.5) b = Math.max(b, v.buffered.end(k)); } catch (e) { /* nog niets */ }
    buf.style.width = ok ? Math.min(100, 100 * b / d) + "%" : "0";
  };
  let rafId = 0, verberg = 0, sleept = false;
  const stopLus = () => { if (rafId) { cancelAnimationFrame(rafId); rafId = 0; } };
  const startLus = () => {
    stopLus();
    const stap = () => {
      if (v.paused || v.ended || !v.isConnected) { rafId = 0; return; }
      teken();
      rafId = requestAnimationFrame(stap);
    };
    rafId = requestAnimationFrame(stap);
  };
  const toon = () => {
    doos.classList.remove("verberg"); clearTimeout(verberg);
    if (!v.paused && !sleept) verberg = setTimeout(() => { if (!v.paused && !sleept && doos.isConnected) doos.classList.add("verberg"); }, 2000);
  };
  doos.addEventListener("mousemove", toon);
  v.addEventListener("play", () => { play.textContent = "⏸"; toon(); startLus(); });
  v.addEventListener("pause", () => { play.textContent = "▶"; toon(); stopLus(); teken(); });
  v.addEventListener("ended", () => { play.textContent = "▶"; toon(); stopLus(); teken(); });
  for (const n of ["timeupdate", "durationchange", "progress", "loadedmetadata", "seeked"]) v.addEventListener(n, teken);
  v.addEventListener("volumechange", () => {
    volume = { v: v.volume, mute: v.muted };
    opslag.schrijf("vol", volume);
    mute.textContent = v.muted || v.volume === 0 ? "🔇" : "🔊"; vol.value = v.muted ? 0 : v.volume;
  });
  v.addEventListener("click", wissel);
  v.addEventListener("dblclick", schakelVolscherm);
  play.addEventListener("click", wissel);
  herhaal.addEventListener("click", () => {
    v.loop = !v.loop;
    herhaal.setAttribute("aria-pressed", String(v.loop));
  });
  mute.addEventListener("click", () => { v.muted = !v.muted; });
  vol.addEventListener("input", () => { v.volume = +vol.value; v.muted = +vol.value === 0; });
  snel.addEventListener("click", () => {
    const n = SNELHEDEN[(SNELHEDEN.indexOf(v.playbackRate) + 1) % SNELHEDEN.length];
    v.playbackRate = n; snel.textContent = String(n).replace(".", ",") + "×";
  });
  scherm.addEventListener("click", schakelVolscherm);
  const fractie = (e) => {
    const r = lijn.getBoundingClientRect();
    return r.width ? Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) : 0;
  };
  const toonTip = (e) => {
    if (!isFinite(v.duration) || v.duration <= 0) { tip.hidden = true; return; }
    const f = fractie(e);
    tip.textContent = tijdTekst(v.duration * f);
    tip.style.left = (f * 100) + "%";
    tip.hidden = false;
  };
  const spoel = (e) => {
    if (isFinite(v.duration)) v.currentTime = v.duration * fractie(e);
    teken();
  };
  lijn.addEventListener("pointerdown", (e) => { sleept = true; lijn.setPointerCapture(e.pointerId); spoel(e); toonTip(e); });
  lijn.addEventListener("pointermove", (e) => { toonTip(e); if (sleept) spoel(e); });
  lijn.addEventListener("pointerleave", () => { if (!sleept) tip.hidden = true; });
  const los = () => { sleept = false; toon(); };
  lijn.addEventListener("pointerup", los); lijn.addEventListener("pointercancel", los);
  v.addEventListener("loadedmetadata", () => { v.playbackRate = 1; teken(); });
  balk.addEventListener("click", (e) => { e.stopPropagation(); const b = e.target.closest("button"); if (b) b.blur(); });
  toon();
  return balk;
}

function videoToets(e) {      // true als de toets voor de video was
  const v = $("podium").querySelector("video");
  if (!v) return false;
  const k = e.key.toLowerCase();
  if (e.shiftKey && e.key === "ArrowLeft") v.currentTime = Math.max(0, v.currentTime - 5);
  else if (e.shiftKey && e.key === "ArrowRight") v.currentTime = Math.min(v.duration || 1e9, v.currentTime + 5);
  else if (e.shiftKey) return false;
  else if (k === " " || k === "k") { if (v.paused) v.play().catch(() => {}); else v.pause(); }
  else if (k === "j") v.currentTime = Math.max(0, v.currentTime - 10);
  else if (k === "l") v.currentTime = Math.min(v.duration || 1e9, v.currentTime + 10);
  else if (e.key === "ArrowUp") { v.muted = false; v.volume = Math.min(1, v.volume + 0.1); }
  else if (e.key === "ArrowDown") v.volume = Math.max(0, v.volume - 0.1);
  else if (k === "m") v.muted = !v.muted;
  else return false;
  e.preventDefault();
  const d = v.parentElement; if (d) d.dispatchEvent(new MouseEvent("mousemove"));
  return true;
}

function maakVideo(it) {
  const pad = it.pad, token = ++tikken;
  const doos = el("div", { class: "kvideo" });
  let kapot = false;
  const mislukt = () => {
    if (kapot) return; kapot = true;
    const balk = el("i"), meter = el("div", { class: "kbalk", hidden: true }, balk), tekst = el("span", { class: "kpct" });
    const knop = el("button", { id: "omzetten", class: "knop hoofd", type: "button" }, "Omzetten (eenmalig)");
    const regel = el("p", {}, "Deze video kan dit venster niet direct afspelen.");
    const fout = (t) => { regel.textContent = t; knop.hidden = false; meter.hidden = true; };
    knop.addEventListener("click", async () => {
      knop.hidden = true; meter.hidden = false; regel.textContent = "Omzetten…"; balk.style.width = "0%";
      try { await API.post("/api/kijk/omzetten", { pad }); } catch (e) { return fout("Omzetten lukte niet."); }
      const tik = async () => {
        if (token !== tikken) return;                        // ander bestand geopend: stoppen
        try {
          const s = (await API.get("/api/kijk/video?pad=" + encodeURIComponent(pad))).omzet || {};
          if (token !== tikken) return;
          if (s.fase === "klaar") { kapot = false; doos.classList.remove("verberg"); doos.replaceChildren(...maakVideoElement(pad, true)); return; }
          if (s.fase === "fout") return fout("Omzetten lukte niet.");
          balk.style.width = (s.procent || 0) + "%"; regel.textContent = `Omzetten… ${s.procent || 0}%`;
        } catch (e) { /* volgende seconde opnieuw */ }
        setTimeout(tik, 1000);
      };
      setTimeout(tik, 1000);
    });
    doos.replaceChildren(el("div", { class: "kfout" }, regel, knop, meter));
  };
  function maakVideoElement(p, nieuw) {
    const v = el("video", { autoplay: true, preload: "metadata", src: bestandUrl(p) + (nieuw ? "&v=" + Date.now() : "") });
    v.addEventListener("error", () => { zetLader(false); mislukt(); });
    v.addEventListener("waiting", () => zetLader(true));
    v.addEventListener("canplay", () => zetLader(false));
    v.addEventListener("playing", () => zetLader(false));
    v.addEventListener("loadedmetadata", () => { zetLader(false); if (v.videoWidth === 0) mislukt(); else if (infoOpen) tekenInfo(); });
    return [v, videobalk(v, doos)];
  }
  doos.append(...maakVideoElement(pad, false));
  return doos;
}

function toonGroot(i) {
  if (i < 0 || i >= items.length) return;
  index = i; const it = items[i];
  $("groot").hidden = false;
  clearTimeout(zoomBadgeTimer);
  if ($("zoombadge")) $("zoombadge").hidden = true;
  tikken++;
  zoom = { z: 1, x: 0, y: 0 }; rotatie = 0;
  $("draaiknop").hidden = !!it.video;
  const lader = el("div", { class: "klader", "aria-label": "Laden" });
  vul($("podium"), lader, it.video ? maakVideo(it) : maakFoto(it));
  $("teller").textContent = `${i + 1} van ${items.length}`;
  $("mappad").textContent = open || "";
  $("mappad").title = it.naam;
  tekenStrip();
  if (infoOpen) tekenInfo();
  if (diaAan) planVolgendeDia();
  planVoorladen(i);
}

function tekenStrip() {
  const strip = $("strip");
  if (strip.dataset.map !== open || strip.childElementCount !== items.length) {
    strip.dataset.map = open;
    vul(strip, items.map((it, j) => el("button", { type: "button", title: it.naam, onclick: () => toonGroot(j) }, thumb(it.pad, it.naam))));
  }
  const oud = strip.querySelector("button.aan");
  if (oud && oud !== strip.children[index]) oud.classList.remove("aan");
  const b = strip.children[index];
  if (b) {
    b.classList.add("aan");
    strip.scrollLeft = b.offsetLeft - (strip.clientWidth - b.offsetWidth) / 2;
  }
}

function sluitGroot() {
  if (!groot()) return;
  tikken++;
  schakelDia(false);
  rotatie = 0;
  clearTimeout(volStilTimer);
  $("groot").classList.remove("stil", "vol");
  vul($("podium"));
  $("groot").hidden = true;
  if (isVol()) schakelVolscherm(false);
  const k = document.querySelector(`.kfoto[data-pad="${CSS.escape(items[index] ? items[index].pad : "")}"]`);
  if (k) k.focus({ preventScroll: false });
}

$("terug").addEventListener("click", sluitGroot);
$("verkenner").addEventListener("click", async () => {
  if (!items[index]) return;
  const k = $("verkenner"); k.disabled = true;
  try { await API.post("/api/kijk/verkenner", { pad: items[index].pad }); }
  catch (e) { toast(e.message || "Openen in Verkenner lukte niet."); }
  finally { k.disabled = false; }
});
$("zoek").addEventListener("input", tekenMappen);
$("weg").addEventListener("click", () => { if (items[index]) weggooi([items[index].pad]); });
$("infoknop").addEventListener("click", () => schakelInfo());
$("draaiknop").addEventListener("click", draaiBeeld);
$("diaknop").addEventListener("click", () => schakelDia());
$("helpknop").addEventListener("click", schakelHelp);
$("volscherm").addEventListener("click", schakelVolscherm);
document.addEventListener("fullscreenchange", () => zetVolKlasse(isVol()));
$("groot").addEventListener("mousemove", () => { if (isVol()) toonVolChrome(); });
$("groot").addEventListener("pointermove", () => { if (isVol()) toonVolChrome(); });
$("zijbalkknop").addEventListener("click", () => zetZijbalk());
$("ksluier").addEventListener("click", () => zetZijbalk(false));
$("raster").addEventListener("scroll", () => {
  clearTimeout(scrollTimer);
  scrollTimer = setTimeout(() => { if (open) opslag.schrijf("scroll", { map: open, y: $("raster").scrollTop }); }, 150);
}, { passive: true });
window.addEventListener("resize", () => { if (groot()) pasBeeld(); });
if (window.ResizeObserver) new ResizeObserver(() => { if (groot()) pasBeeld(); }).observe($("podium"));

document.addEventListener("keydown", (e) => {
  if (e.target && (e.target.tagName === "INPUT" && e.target.type !== "range")) return;
  if (document.querySelector("dialog[open]")) {
    if (e.key === "?" && $("helpdialoog").open) { e.preventDefault(); $("helpdialoog").close(); }
    return;                                                      // 19 dec: niet weggooien achter een vraag langs
  }
  const k = e.key;
  if (k === "?") { e.preventDefault(); schakelHelp(); return; }
  if ((e.ctrlKey || e.metaKey) && !e.altKey && (k === "z" || k === "Z")) { e.preventDefault(); maakOngedaan(); return; }
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  if (!groot()) {
    if (k === "Escape" && $("kijkapp").classList.contains("mappen-open")) { e.preventDefault(); zetZijbalk(false); return; }
    if (k === "ArrowLeft" || k === "ArrowRight" || k === "ArrowUp" || k === "ArrowDown") {
      if (beweegRasterFocus(k)) e.preventDefault();
      return;
    }
    if (k === "Delete") {                              // raster: gekozen foto's, anders de foto met focus
      let paden = [...sel];
      const f = document.activeElement;
      if (!paden.length && f && f.classList && f.classList.contains("kfoto")) paden = [f.dataset.pad];
      if (paden.length) { e.preventDefault(); weggooi(paden); }
    }
    return;
  }
  if (e.target && e.target.tagName === "INPUT" && (k === "ArrowLeft" || k === "ArrowRight" || k === "ArrowUp" || k === "ArrowDown")) e.target.blur();
  if (e.shiftKey && (k === "ArrowLeft" || k === "ArrowRight")) { videoToets(e); return; }
  if ((k === "ArrowRight" || k === "ArrowLeft" || k === "ArrowUp" || k === "ArrowDown") && panMetPijl(k)) { e.preventDefault(); return; }
  if (k === "ArrowRight") { e.preventDefault(); toonGroot(index + 1); }
  else if (k === "ArrowLeft") { e.preventDefault(); toonGroot(index - 1); }
  else if (k === "Escape") { e.preventDefault(); if (diaAan) schakelDia(false); else if (isVol()) schakelVolscherm(false); else sluitGroot(); }
  else if (k === "+" || k === "=") { e.preventDefault(); zoomOp(zoom.z * 1.25, 0, 0); }   // 19 dec: vergroten met toetsen
  else if (k === "-") { e.preventDefault(); zoomOp(zoom.z * 0.8, 0, 0); }
  else if (k === "0") { e.preventDefault(); zoomOp(1, 0, 0); }
  else if (k === "1") { e.preventDefault(); zoomEchtePixels(); }
  else if (k === "i" || k === "I") { e.preventDefault(); schakelInfo(); }
  else if (k === "r" || k === "R") { e.preventDefault(); draaiBeeld(); }
  else if (k === "s" || k === "S") { e.preventDefault(); schakelDia(); }
  else if (k === "h" || k === "H") { e.preventDefault(); schakelStrip(); }
  else if (k === "Delete") { e.preventDefault(); if (items[index]) weggooi([items[index].pad]); }
  else if (k === "f" || k === "F") { e.preventDefault(); schakelVolscherm(); }
  else videoToets(e);
});

(async () => {
  $("raster").dataset.maat = rasterMaat;
  try { boom = await API.get("/api/bib/boom"); } catch (e) { boom = []; }
  tekenMappen();
  const laatste = opslag.lees("map", null);
  if (laatste && boom.some((b) => b.rel === laatste)) {
    const sc = opslag.lees("scroll", null);
    await openMap(laatste, () => {
      if (sc && sc.map === laatste && sc.y > 0) requestAnimationFrame(() => { $("raster").scrollTop = sc.y; });
    });
  }
})();
