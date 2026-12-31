// Kijkstand ("LTC Foto's"): mappen, raster, groot beeld, video en sneltoetsen.
// POSTs: omzetten, Toon in Verkenner, weggooien (naar quarantaine), map weggooien en Ctrl+Z.
"use strict";

// ---------- hulpmiddelen ----------
const $ = (id) => document.getElementById(id);
const padVersie = new Map();
let versieTeller = 0, globaleVersie = 0;
const versieVraag = (pad) => {
  const v = Math.max(globaleVersie, padVersie.get(pad) || 0);
  return v ? "&v=" + v : "";
};
const bumpVersie = (pad) => { padVersie.set(pad, ++versieTeller); };
const bestandUrl = (pad) => "/api/kijk/bestand?pad=" + encodeURIComponent(pad) + versieVraag(pad);
const thumbGroot = (pad) => "/api/thumb?groot=1&pad=" + encodeURIComponent(pad) + versieVraag(pad);
const kijkThumb = (pad, alt) => {
  const img = thumb(pad, alt);
  const v = versieVraag(pad);
  if (v) img.src += v;
  return img;
};
const beschermd = (rel) => ["albums", "screenshots & app-afbeeldingen"].includes((rel || "").split("/")[0].toLowerCase());
const tijdTekst = (t) => { t = isFinite(t) ? Math.max(0, Math.floor(t)) : 0; return Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0"); };
const DAGVORM = new Intl.DateTimeFormat("nl-NL", { weekday: "long", day: "numeric", month: "long", year: "numeric" });   // één keer maken: scheelt veel bij honderden dagen
const dagTekst = (d) => (d ? DAGVORM.format(new Date(d + "T12:00:00")) : "Zonder datum");
const legeStaat = (naam, tekst, maat = 48) =>
  el("div", { class: "kleegstaat" }, icoon(naam, maat), el("p", {}, tekst));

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

// ---------- status ----------
const SNELHEDEN = [1, 1.5, 2];
const _maatInit = opslag.lees("maat", "m");
const _volInit = opslag.lees("vol", null);
const _jarenInit = opslag.lees("jaren_dicht", []);

let bron = "", voorZoeken = null;   // bron: wat er in het raster staat (map of zoekopdracht)
let boom = [], open = null, items = [], dagen = [], index = -1, sel = new Set(), bezig = false;
let rasterMaat = ["s", "m", "l"].includes(_maatInit) ? _maatInit : "m";
let ingeklapt = new Set(Array.isArray(_jarenInit) ? _jarenInit : []);
let zoom = { z: 1, x: 0, y: 0 }, rotatie = 0, tikken = 0;
let infoOpen = false, stripVerborgen = false, diaAan = false, volAan = false, panelenVerborgen = false;
let volume = _volInit && typeof _volInit.v === "number"
  ? { v: Math.max(0, Math.min(1, _volInit.v)), mute: !!_volInit.mute }
  : { v: 1, mute: false };
let toastTimer = 0, volStilTimer = 0, zoomBadgeTimer = 0, diaTimer = 0, voorlaadTimer = 0, scrollTimer = 0;
let voorlaadRing = [];

const groot = () => !$("groot").hidden;
const pyApi = () => window.pywebview && window.pywebview.api && window.pywebview.api.volscherm ? window.pywebview.api : null;
const isVol = () => volAan || !!document.fullscreenElement;

function toast(t, ms) {
  const d = $("toast"); d.textContent = t; d.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { d.hidden = true; }, ms || 3000);
}

// ---------- 26 dec: bekijken of editor ----------
// Elke start begint in bekijken: alleen kijken en zoeken. Editor zet aanpassen, weggooien, filmstrip en icoontjes aan.
let editor = false, metaVraag = 0;
function zetEditor(aan) {
  editor = !!aan;
  document.body.classList.toggle("editor", editor);
  for (const id of ["editorknop", "editorgroot"]) {
    const k = $(id);
    k.setAttribute("aria-pressed", String(editor));
    k.replaceChildren(icoon(editor ? "check" : "potlood", 18), editor ? "Klaar" : "Editor");
    k.title = editor ? "Editor uit (Esc)" : "Foto's aanpassen, weggooien en nakijken";
  }
  $("terug").title = editor ? "Terug naar raster" : "Terug naar raster (Esc)";
  if (editor) { $("toast").hidden = true; tekenMeta(); if (groot()) tekenStrip(); }
  else {
    if (Bewerk.actief) { Bewerk.verlaat(); toonGroot(index); }
    if (panelenVerborgen) schakelPanelen(false);
    sel = new Set(); $("raster").querySelectorAll(".kfoto.sel").forEach((k) => k.classList.remove("sel"));
    werkAutoKnopBij();
  }
  requestAnimationFrame(() => { if (!groot()) return; if (Bewerk.actief) Bewerk.herschaal(); else pasBeeld(true); });
}
const alleenEditor = () => { if (!editor) toast("Zet eerst Editor aan"); return editor; };

// Klein icoon als het bestand zelf een datum of plaats heeft. Geen icoon = ontbreekt.
async function tekenMeta() {
  if (!editor || !items.length) return;
  const nr = ++metaVraag, lijst = items;
  let zonder;
  try { zonder = await zonderDatum(lijst); } catch (e) { return; }
  if (nr !== metaVraag || lijst !== items) return;
  for (const k of $("raster").querySelectorAll(".kfoto")) {
    const it = items[Number(k.dataset.i)], oud = k.querySelector(".kmeta");
    if (oud) oud.remove();
    if (!it) continue;
    const ic = metaIcoon(!zonder.has(it.pad), !!it.gps);
    if (ic) k.append(ic);
  }
}

// ---------- mappenlijst ----------
function zetZijbalk(open_) {
  const app = $("kijkapp"), knop = $("zijbalkknop"), sluier = $("ksluier");
  const nieuw = open_ === undefined ? !app.classList.contains("mappen-open") : !!open_;
  app.classList.toggle("mappen-open", nieuw);
  knop.setAttribute("aria-expanded", String(nieuw));
  sluier.hidden = !nieuw;
}

function schakelJaar(j) {
  if (ingeklapt.has(j)) ingeklapt.delete(j); else ingeklapt.add(j);
  opslag.schrijf("jaren_dicht", [...ingeklapt]);
  tekenMappen();
}

function tekenMappen() {
  const perJaar = new Map();
  for (const b of boom) {
    const jaar = b.rel.split("/")[0];
    if (!perJaar.has(jaar)) perJaar.set(jaar, []);
    perJaar.get(jaar).push(b);
  }
  const jaren = [...perJaar.keys()].sort().reverse();
  if (!jaren.length) { vul($("mappen"), legeStaat("map", "Nog geen mappen.", 36)); return; }
  vul($("mappen"), jaren.flatMap((j) => {
    const dicht = ingeklapt.has(j);
    const kop = el("button", { class: "kjaarknop", type: "button", "aria-expanded": String(!dicht), onclick: () => schakelJaar(j) },
      el("span", { class: "kpijl" }, icoon("omlaag", 14)), el("span", { class: "kjaar" }, j === "." ? "Hoofdmap" : j));
    if (dicht) return [kop];
    return [kop, ...perJaar.get(j).map((b) => el("button", {
      class: "kmap" + (b.rel === open ? " aan" : "") + (b.n === 0 ? " leegmap" : ""),
      type: "button", title: b.rel, onclick: (e) => { if (e.detail < 2) openMap(b.rel); },          // dubbelklik is één keer openen
     
    },
    el("span", { style: `padding-left:${Math.max(0, b.rel.split("/").length - 2) * 12}px` },
      mapLabel(b.rel)),
    el("span", { class: "n" }, String(b.n))))];
  }));
}

const mapWissel = VorigeMap();
let openNr = 0, terugNaar = null;                                      // map waar je net uit kwam: plek en selectie, tot hij getekend is
async function openMap(rel, naTonen) {
  Zoek.sluit(false);
  const zelfde = open === rel, terug = mapWissel(open, rel, terugNaar ? terugNaar.plek : onthoudPlek($("raster"), ".kdagblok", ".kfoto"), sel);
  if (!zelfde) terugNaar = terug;
  open = bron = rel; sel = new Set(terugNaar ? terugNaar.sel : []);
  if (ingeklapt.delete(rel.split("/")[0])) opslag.schrijf("jaren_dicht", [...ingeklapt]);
  tekenMappen();
  opslag.schrijf("map", rel);
  if (window.matchMedia("(max-width: 760px)").matches) zetZijbalk(false);
  vul($("raster"), legeStaat("foto", "Map wordt geladen…", 36));
  const nr = ++openNr, m = await API.get("/api/bib/map?rel=" + encodeURIComponent(rel));
  if (open !== rel || nr !== openNr) return;                           // intussen een andere map, of dezelfde nog eens: alleen de laatste tekent
  dagen = m.dagen.map((d) => ({ ...d, items: d.items.map((it) => ({ ...it, dag: d.dag })) }));
  items = dagen.flatMap((d) => d.items);
  const plek = terugNaar && terugNaar.plek; terugNaar = null;
  if (sel.size) { const er = new Set(items.map((it) => it.pad)); sel = new Set([...sel].filter((p) => er.has(p))); }
  tekenRaster();
  if (naTonen) naTonen(); else if (plek) plek();
}

// ---------- raster ----------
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

let ankerFoto = null;                                                  // begin van een reeks met Shift+klik
function kiesEnkeleFoto(knop, pad) {
  sel = new Set([pad]);
  $("raster").querySelectorAll(".kfoto.sel").forEach((k) => k.classList.remove("sel"));
  knop.classList.add("sel");
  ankerFoto = Number(knop.dataset.i);
  werkAutoKnopBij();
}

function beweegRasterFocus(k) {
  const knoppen = [...$("raster").querySelectorAll(".kfoto")];
  if (!knoppen.length) return false;
  let idx = knoppen.indexOf(document.activeElement);
  if (idx < 0) {
    const eersteSel = knoppen.findIndex((b) => sel.has(b.dataset.pad));
    idx = eersteSel >= 0 ? eersteSel : 0;
  } else if (k === "ArrowRight") idx = Math.min(knoppen.length - 1, idx + 1);
  else if (k === "ArrowLeft") idx = Math.max(0, idx - 1);
  else idx = vindRijBuur(knoppen, idx, k === "ArrowDown" ? 1 : -1);
  const doel = knoppen[idx];
  doel.focus({ preventScroll: true });
  doel.scrollIntoView({ block: "nearest" });
  kiesEnkeleFoto(doel, doel.dataset.pad);
  return true;
}

function vindRijBuur(knoppen, idx, richting) {
  const r = knoppen[idx].getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
  let beste = idx, besteAfstand = Infinity;
  for (let j = 0; j < knoppen.length; j++) {
    if (j === idx) continue;
    const o = knoppen[j].getBoundingClientRect();
    const dy = (o.top + o.height / 2) - cy;
    if (dy * richting <= r.height * 0.4) continue;
    const d = Math.abs(dy) * 3 + Math.abs((o.left + o.width / 2) - cx);
    if (d < besteAfstand) { besteAfstand = d; beste = j; }
  }
  return beste;
}

// 23 dec: zoeken. Zelfde raster en groot beeld als een map; `open` is dan leeg en elke foto weet zijn eigen map.
function toonZoekresultaat(r, naam) {
  const zelfde = bron === naam && items.length === r.aantal && !r.bezig;
  bron = naam; sel = new Set();
  dagen = r.dagen.map((d) => ({ ...d }));                          // elke foto heeft zijn eigen dag: bij 'Beste eerst' is er geen dagkop
  items = dagen.flatMap((d) => d.items);
  tekenRaster();
  if (!zelfde) $("raster").scrollTop = 0;
}

function rasterKop() {
  if (!open && !Zoek.actief) return null;
  const maten = el("div", { class: "kmaten", role: "group", "aria-label": "Grootte van miniaturen" },
    ["s", "m", "l"].map((m) => el("button", {
      class: "knop", type: "button", id: "maat-" + m, "aria-pressed": String(rasterMaat === m),
      title: `Miniaturen ${m.toUpperCase()}`, onclick: () => zetRasterMaat(m),
    }, m.toUpperCase())));
  return el("div", { class: "krasterkop" },
    el("div", { class: "krasterkop-tekst" },
      el("h1", { title: open || "" }, open ? mapLabel(open) : "Zoekresultaat"),
      el("div", { class: "kmapmeta" }, open || items.length ? periodeTekst(dagen, items) : "0 foto's")),
    el("div", { class: "krasterkop-acties" },
      open ? null : el("button", { class: "knop", type: "button", id: "zoekvolgorde", title: "Volgorde omdraaien", onclick: Zoek.andereVolgorde }, icoon("wissel", 18), Zoek.volgordeTekst), maten,
      items.some((it) => !it.video) ? el("button", { class: "knop", type: "button", id: "autogroep", title: "Eerst zie je een proef; Ctrl+klik of Shift+klik kiest losse foto's", onclick: startAutoGroep }, icoon("auto", 18), autoGroepTekst()) : null,
      !open || beschermd(open) ? null : el("button", { class: "knop", type: "button", id: "mapweg",
        "aria-label": "Map weggooien", title: "Deze map weggooien (naar de quarantaine)", onclick: vraagMapWeg }, icoon("weg", 18), "Map weggooien")));
}

// 27 dec: Auto op veel foto's. Twee of meer gekozen: alleen die, anders alles wat in het raster staat.
const gekozen = () => (sel.size > 1 ? items.filter((it) => sel.has(it.pad)) : items);
const autoGroepTekst = () => (sel.size > 1 ? `Auto op ${sel.size} gekozen` : open ? "Auto op deze map" : "Auto op alles hier");
function startAutoGroep() {
  AutoGroep.open(gekozen(), sel.size > 1 ? `${sel.size} gekozen` : open ? mapLabel(open) : "zoekresultaat");
}
function werkAutoKnopBij() {
  const k = $("autogroep");
  if (k) k.replaceChildren(icoon("auto", 18), autoGroepTekst());
}

function tekenRaster() {
  $("raster").dataset.maat = rasterMaat;
  let pos = 0;
  vul($("raster"), rasterKop(), ...(Zoek.actief ? Zoek.kop(items.length) : []), ...(items.length ? dagen.map((d) => el("section", { class: "kdagblok", "data-dag": d.kop || d.dag || "" },
    el("div", { class: "kdag" }, `${d.kop || dagTekst(d.dag)} · ${d.items.length}`),
    el("div", { class: "kgrid" }, d.items.map((it) => {
      const i = pos++;
      return el("button", { class: "kfoto" + (it.video ? " video" : "") + (it.vermoed ? " vermoed" : "") + (sel.has(it.pad) ? " sel" : ""), type: "button", "data-pad": it.pad, "data-i": String(i), draggable: "true", title: it.plek ? `${it.naam} · ${it.plek}` : it.naam },
        kijkThumb(it.pad, it.naam),             // het afspeelteken zit al in de miniatuur
        it.waarom ? el("span", { class: "kwaarom", title: it.waarom }, it.waarom) : null);
    }))))
    : Zoek.actief ? [] : [legeStaat("leeg", "Deze map is leeg.", 88)]));
  tekenMeta();
}

function klikRasterFoto(e) {
  const knop = e.target.closest(".kfoto");
  if (!knop) return;
  const i = Number(knop.dataset.i), it = items[i];
  if (!it) return;
  if (editor && e.shiftKey && ankerFoto !== null && ankerFoto < items.length) {
    e.preventDefault();
    const [a, b] = ankerFoto < i ? [ankerFoto, i] : [i, ankerFoto];
    sel = new Set(items.slice(a, b + 1).map((x) => x.pad));
    $("raster").querySelectorAll(".kfoto").forEach((k) => k.classList.toggle("sel", sel.has(k.dataset.pad)));
    werkAutoKnopBij();
    return;
  }
  if (editor && (e.ctrlKey || e.metaKey)) {
    ankerFoto = i;
    if (sel.has(it.pad)) sel.delete(it.pad); else sel.add(it.pad);
    knop.classList.toggle("sel", sel.has(it.pad));
    werkAutoKnopBij();
    return;
  }
  kiesEnkeleFoto(knop, it.pad);
  Zoek.onthoud();
  toonGroot(i);
}

// ---------- weggooien & ongedaan ----------
function zetActieBezig(aan) {
  bezig = !!aan;
  for (const id of ["weg", "mapweg", "naarmap"]) { const b = $(id); if (b) b.disabled = bezig; }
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
      tekenMappen(); vul($("raster"), legeStaat("leeg", "Kies links een map om te beginnen.", 88));
      toast(`Map weggegooid (${r.gedaan} bestanden) · Ctrl+Z = terug`);
    } catch (e) { dlg.close(); toast(e.message || "Weggooien lukte niet."); }
  } }, "Weggooien");
  dlg.append(el("h3", {}, "Map weggooien?"),
    el("p", {}, `${rel}: ${items.length} bestanden${sub ? ` en ${sub} submap${sub > 1 ? "pen" : ""}` : ""} gaan naar de quarantaine. Ctrl+Z zet alles terug.`),
    el("div", { class: "kdialoogknoppen" }, ja, el("button", { class: "knop", type: "button", onclick: () => dlg.close() }, "Annuleren")));
  document.body.append(dlg); dlg.showModal(); ja.focus();
}

// 31 dec: alleen de weggehaalde foto's eruit. Alles opnieuw tekenen duurde in een map van 6000 foto's seconden, bij elke Delete.
function haalUitRaster(weg) {
  const raster = $("raster"), blokken = [...raster.querySelectorAll(".kdagblok")];
  let pos = 0;
  for (const b of blokken) {
    let n = 0, eruit = false;
    for (const k of b.querySelectorAll(".kfoto")) {
      if (weg.has(k.dataset.pad)) { k.remove(); eruit = true; continue; }
      if (k.dataset.i !== String(pos)) k.dataset.i = String(pos);
      pos++; n++;
    }
    if (!n) b.remove();
    else if (eruit) { const kop = b.querySelector(".kdag"); kop.textContent = kop.textContent.replace(/\d+$/, String(n)); }
  }
  while (raster.firstChild && !raster.firstChild.classList.contains("kdagblok")) raster.firstChild.remove();
  raster.prepend(...[rasterKop(), ...(Zoek.actief ? Zoek.kop(items.length) : [])].filter(Boolean));
}

function haalUitBeeld(paden) {                          // uit het raster en de filmstrip; de volgende foto komt in beeld
  const weg = new Set(paden), oud = index, plek = onthoudPlek($("raster"), ".kdagblok", ".kfoto", paden);
  for (const p of paden) { Bewerk.vergeet(p); sel.delete(p); }
  dagen = dagen.map((d) => ({ ...d, items: d.items.filter((it) => !weg.has(it.pad)) })).filter((d) => d.items.length);
  items = dagen.flatMap((d) => d.items);
  tekenMappen();
  if (items.length) haalUitRaster(weg); else tekenRaster();
  plek();
  delete $("strip").dataset.map;
  if (groot()) { if (items.length) toonGroot(Math.min(oud, items.length - 1)); else sluitGroot(); }
}

async function weggooi(paden) {
  if (bezig || !paden.length) return;
  clearTimeout(voorlaadTimer);
  zetActieBezig(true);
  try {
    const r = await API.post("/api/bib/weggooien", { paden });
    if (!r.gedaan) { toast("Niets weggegooid."); return; }
    const weg = new Set(paden);
    for (const it of items) if (weg.has(it.pad)) { const b = boom.find((x) => x.rel === (it.map || open)); if (b) b.n = Math.max(0, b.n - 1); }
    haalUitBeeld(paden);
    toast("Weggegooid · Ctrl+Z = terug");
  } catch (e) { toast(e.message || "Weggooien lukte niet."); }
  finally { zetActieBezig(false); }
}

async function maakOngedaan() {
  if (bezig) return;
  clearTimeout(voorlaadTimer);
  zetActieBezig(true);
  try {
    const r = await ongedaanMaken();
    if (r.vraag) { toast(r.vraag, 9000); return; }
    AutoGroep.peil(false);
    if (r.geannuleerd) { toast("Bewerking geannuleerd"); Bewerk.peilStand(); if (groot()) toonGroot(index); return; }
    toast(`${r.teruggezet || 0} teruggezet`);
    if (!r.teruggezet) return;
    globaleVersie = ++versieTeller;
    tikken++;
    const wasGroot = groot(), oud = index, plek = onthoudPlek($("raster"), ".kdagblok", ".kfoto");
    try { boom = await API.get("/api/bib/boom"); } catch (e) { /* oude aantallen laten staan */ }
    delete $("strip").dataset.map;
    const weer = () => { plek(); if (wasGroot && !groot()) return; if (wasGroot && items.length) toonGroot(Math.min(oud, items.length - 1)); else if (wasGroot) sluitGroot(); };
    if (open) await openMap(open, weer);
    else { tekenMappen(); if (Zoek.actief) await Zoek.herlaad(weer); }
  } catch (e) { toast(e.message || "Terugzetten lukte niet."); }
  finally { zetActieBezig(false); }
}

function verversPlaatje(pad, oudPad) {
  bumpVersie(pad);
  const nieuwNaam = pad.split(/[\\/]/).pop();
  if (oudPad && oudPad !== pad) {
    for (const d of dagen) {
      for (const it of d.items) {
        if (it.pad === oudPad) { it.pad = pad; it.naam = nieuwNaam; }
      }
    }
    if (sel.delete(oudPad)) sel.add(pad);
    const rk = document.querySelector(`.kfoto[data-pad="${CSS.escape(oudPad)}"]`);
    if (rk) { rk.dataset.pad = pad; rk.title = nieuwNaam; }
    const sk = document.querySelector(`#strip button[data-pad="${CSS.escape(oudPad)}"]`);
    if (sk) { sk.dataset.pad = pad; sk.title = nieuwNaam; }
  }
  const rk = document.querySelector(`.kfoto[data-pad="${CSS.escape(pad)}"] img`);
  if (rk) rk.src = "/api/thumb?pad=" + encodeURIComponent(pad) + versieVraag(pad);
  const sk = document.querySelector(`#strip button[data-pad="${CSS.escape(pad)}"] img`);
  if (sk) sk.src = "/api/thumb?pad=" + encodeURIComponent(pad) + versieVraag(pad);
  if (groot() && items[index] && items[index].pad === pad && !Bewerk.actief) {
    const img = $("podium").querySelector("img.kbeeld");
    if (img) { img.dataset.pad = pad; img.src = bestandUrl(pad); }
    else if (items[index].video) toonGroot(index);
  }
}

// ---------- volledig scherm ----------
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
  k.setAttribute("aria-pressed", String(!!aan));
  k.title = aan ? "Volledig scherm verlaten (F / Esc)" : "Volledig scherm (F)";
  k.replaceChildren(icoon(aan ? "volterug" : "vol", 20));
  if (aan) toonVolChrome();
  else { clearTimeout(volStilTimer); g.classList.remove("stil"); }
  requestAnimationFrame(() => pasBeeld(true));
}

function schakelPanelen(aan) {
  panelenVerborgen = aan === undefined ? !panelenVerborgen : !!aan;
  $("groot").classList.toggle("panelen-weg", panelenVerborgen);
  const k = $("panelenknop");
  if (k) {
    k.setAttribute("aria-pressed", String(panelenVerborgen));
    k.textContent = panelenVerborgen ? "Panelen tonen" : "Panelen verbergen";
    k.setAttribute("aria-label", k.textContent);
  }
  requestAnimationFrame(() => { if (Bewerk.actief) Bewerk.herschaal(); else pasBeeld(true); });
}

function schakelVolscherm(aan) {
  const nieuw = aan === undefined ? !isVol() : !!aan;
  const api = pyApi();
  if (api) { api.volscherm(nieuw).then((v) => { volAan = !!v; zetVolKlasse(volAan); }).catch(() => {}); return; }
  if (!nieuw) { if (document.fullscreenElement) document.exitFullscreen().catch(() => {}); else zetVolKlasse(false); }
  else document.documentElement.requestFullscreen().catch(() => {});
}

// ---------- zoom & weergave ----------
function toonZoomBadge(tekst) {
  const b = $("zoombadge");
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

function zoomOp(nieuw, px, py, stil = false) {
  nieuw = Math.max(1, Math.min(8, nieuw));
  if (nieuw > 1) { const b = $("podium").querySelector("img.kbeeld"); if (b && b.wissel) b.wissel(); }
  if (nieuw <= 1.001) { zetZoom(1, 0, 0, stil); return; }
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

// ---------- extra's: info, draaien, strip, diavoorstelling, help ----------
const overFoto = new Map();
function tekenInfo() {
  const paneel = $("info");
  paneel.hidden = !infoOpen;
  if (!infoOpen) return;
  const it = items[index];
  if (!it) { vul(paneel, legeStaat("info", "Geen bestand gekozen.", 32)); return; }
  const over = overFoto.get(it.pad) || {};
  if (!overFoto.has(it.pad)) {                                        // plaats en toestel uit het zoekbestand; één keer per foto
    overFoto.set(it.pad, {});
    API.get("/api/zoek/over?pad=" + encodeURIComponent(it.pad)).then((d) => { overFoto.set(it.pad, d); if (infoOpen && items[index] === it) tekenInfo(); }).catch(() => {});
  }
  const img = $("podium").querySelector("img.kbeeld"), vid = $("podium").querySelector("video");
  const afm = img && img.naturalWidth ? `${img.naturalWidth} × ${img.naturalHeight} px`
    : (vid && vid.videoWidth ? `${vid.videoWidth} × ${vid.videoHeight} px` : "Bezig met laden…");
  const rijen = [
    ["Naam", it.naam],
    ["Datum", dagTekst(it.dag) + (it.tijd ? ` · ${it.tijd}` : "")],
    ["Map", it.map || open || "–"],
    ["Plaats", over.plek || null], ["Tekst", over.tekst || null], ["Toestel", over.toestel || null],
    it.gps && it.gps.length === 2 ? ["GPS", `${Number(it.gps[0]).toFixed(5)}, ${Number(it.gps[1]).toFixed(5)}`] : null,
    ["Afmeting", afm],
    ["Video", it.video ? "Ja" : "Nee"],
  ].filter((x) => x && x[1] != null);
  vul(paneel,
    el("div", { class: "kinfo-kop" }, el("h3", {}, "Gegevens"),
      el("button", { class: "knop stil krond", type: "button", "aria-label": "Sluiten", title: "Sluiten (I)", onclick: () => schakelInfo(false) }, icoon("sluit", 18))),
    el("dl", { class: "kinfo-rij" }, rijen.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])));
}

function schakelInfo(aan) {
  infoOpen = aan === undefined ? !infoOpen : !!aan;
  $("infoknop").setAttribute("aria-pressed", String(infoOpen));
  tekenInfo();
  requestAnimationFrame(() => pasBeeld(true));
}

function draaiBeeld() {
  if (!$("podium").querySelector("img.kbeeld")) return;
  rotatie = (rotatie + 90) % 360;
  pasBeeld(true);
  zetZoom(zoom.z, zoom.x, zoom.y, true);
}

function schakelStrip(aan) {
  stripVerborgen = aan === undefined ? !stripVerborgen : !!aan;
  $("strip").hidden = stripVerborgen;
  $("groot").classList.toggle("zonder-strip", stripVerborgen);
  if (groot()) tekenStrip();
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
  k.setAttribute("aria-pressed", String(diaAan));
  k.replaceChildren(icoon(diaAan ? "pauze" : "dia", 20));
  clearTimeout(diaTimer);
  if (diaAan && groot()) { toast("Diavoorstelling gestart · S of Esc stopt"); planVolgendeDia(); }
  else if (!diaAan && aan === undefined) toast("Diavoorstelling gestopt");
}

function schakelHelp() {
  const dlg = $("helpdialoog");
  if (dlg.open) dlg.close(); else dlg.showModal();
}

function zetLader(aan) {
  const l = $("podium").querySelector(".klader");
  if (l) l.hidden = !aan;
}

function planVoorladen(i) {
  clearTimeout(voorlaadTimer);
  const tok = tikken;
  voorlaadTimer = setTimeout(() => {
    if (tok !== tikken) return;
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

// ---------- media: foto & video ----------
function bindFotoInteractie(img) {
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
}

function maakFoto(it) {
  const img = el("img", { class: "kbeeld", alt: it.naam, "data-pad": it.pad, draggable: "false", src: thumbGroot(it.pad) });
  img.addEventListener("load", () => { zetLader(false); pasBeeld(true); if (infoOpen) tekenInfo(); });
  img.addEventListener("error", () => zetLader(false));
  const tok = tikken;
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
    n.src = bestandUrl(img.dataset.pad || it.pad);
  };
  setTimeout(() => { if (img.isConnected && tok === tikken) img.wissel(); }, 400);
  bindFotoInteractie(img);
  return img;
}

function tekenVoortgang(v, tijd, speel, buf) {
  const d = v.duration, ok = isFinite(d) && d > 0;
  tijd.textContent = `${tijdTekst(v.currentTime)} / ${tijdTekst(d)}`;
  speel.style.width = ok ? (100 * v.currentTime / d) + "%" : "0";
  let b = 0;
  try { for (let k = 0; k < v.buffered.length; k++) if (v.buffered.start(k) <= v.currentTime + 0.5) b = Math.max(b, v.buffered.end(k)); }
  catch (e) { /* nog niets gebufferd */ }
  buf.style.width = ok ? Math.min(100, 100 * b / d) + "%" : "0";
}

function videobalk(v, doos) {
  const play = el("button", { id: "vplay", type: "button", "aria-label": "Afspelen of pauzeren", title: "Afspelen / pauzeren (spatie / K)" }, icoon("pauze", 20));
  const tijd = el("span", { id: "vtijd" }, "0:00 / 0:00");
  const buf = el("i", { class: "vbuf" }), speel = el("i", { class: "vspeel" });
  const tip = el("span", { class: "vtip", hidden: true }, "0:00");
  const lijn = el("div", { id: "vlijn", title: "Spoelen" }, buf, speel, tip);
  const herhaal = el("button", { id: "vherhaal", class: "vherhaal", type: "button", "aria-label": "Herhalen", "aria-pressed": "false", title: "Herhalen" }, icoon("herhaal", 18));
  const mute = el("button", { class: "vmute", type: "button", "aria-label": "Dempen", title: "Dempen (M)" }, icoon(volume.mute || volume.v === 0 ? "stil" : "geluid", 18));
  const vol = el("input", { class: "vvol", type: "range", min: "0", max: "1", step: "0.05", value: String(volume.mute ? 0 : volume.v), "aria-label": "Volume" });
  const snel = el("button", { class: "vsnel", type: "button", title: "Snelheid" }, "1×");
  const scherm = el("button", { class: "vscherm", type: "button", "aria-label": "Volledig scherm", title: "Volledig scherm (F)" }, icoon("vol", 18));
  const balk = el("div", { id: "vbalk", class: "vbalk" }, play, tijd, lijn, herhaal, mute, vol, snel, scherm);
  v.volume = volume.v; v.muted = volume.mute;

  let rafId = 0, verberg = 0, sleept = false;
  const teken = () => tekenVoortgang(v, tijd, speel, buf);
  const wissel = () => { if (v.paused) v.play().catch(() => {}); else v.pause(); };
  const stopLus = () => { if (rafId) { cancelAnimationFrame(rafId); rafId = 0; } };
  const startLus = () => {
    stopLus();
    const stap = () => { if (v.paused || v.ended || !v.isConnected) { rafId = 0; return; } teken(); rafId = requestAnimationFrame(stap); };
    rafId = requestAnimationFrame(stap);
  };
  const toon = () => {
    doos.classList.remove("verberg"); clearTimeout(verberg);
    if (!v.paused && !sleept) verberg = setTimeout(() => { if (!v.paused && !sleept && doos.isConnected) doos.classList.add("verberg"); }, 2000);
  };

  doos.addEventListener("mousemove", toon);
  v.addEventListener("play", () => { play.replaceChildren(icoon("pauze", 20)); toon(); startLus(); });
  v.addEventListener("pause", () => { play.replaceChildren(icoon("speel", 20)); toon(); stopLus(); teken(); });
  v.addEventListener("ended", () => { play.replaceChildren(icoon("speel", 20)); toon(); stopLus(); teken(); });
  for (const n of ["timeupdate", "durationchange", "progress", "loadedmetadata", "seeked"]) v.addEventListener(n, teken);
  v.addEventListener("volumechange", () => {
    volume = { v: v.volume, mute: v.muted };
    opslag.schrijf("vol", volume);
    mute.replaceChildren(icoon(v.muted || v.volume === 0 ? "stil" : "geluid", 18)); vol.value = v.muted ? 0 : v.volume;
  });
  v.addEventListener("click", wissel);
  v.addEventListener("dblclick", schakelVolscherm);
  v.addEventListener("loadedmetadata", () => { v.playbackRate = 1; teken(); });

  play.addEventListener("click", wissel);
  herhaal.addEventListener("click", () => { v.loop = !v.loop; herhaal.setAttribute("aria-pressed", String(v.loop)); });
  mute.addEventListener("click", () => { v.muted = !v.muted; });
  vol.addEventListener("input", () => { v.volume = +vol.value; v.muted = +vol.value === 0; });
  snel.addEventListener("click", () => {
    const n = SNELHEDEN[(SNELHEDEN.indexOf(v.playbackRate) + 1) % SNELHEDEN.length];
    v.playbackRate = n; snel.textContent = String(n).replace(".", ",") + "×";
  });
  scherm.addEventListener("click", schakelVolscherm);

  const fractie = (e) => { const r = lijn.getBoundingClientRect(); return r.width ? Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) : 0; };
  const toonTip = (e) => {
    if (!isFinite(v.duration) || v.duration <= 0) { tip.hidden = true; return; }
    const f = fractie(e);
    tip.textContent = tijdTekst(v.duration * f); tip.style.left = (f * 100) + "%"; tip.hidden = false;
  };
  const spoel = (e) => { if (isFinite(v.duration)) v.currentTime = v.duration * fractie(e); teken(); };
  lijn.addEventListener("pointerdown", (e) => { sleept = true; lijn.setPointerCapture(e.pointerId); spoel(e); toonTip(e); });
  lijn.addEventListener("pointermove", (e) => { toonTip(e); if (sleept) spoel(e); });
  lijn.addEventListener("pointerleave", () => { if (!sleept) tip.hidden = true; });
  const los = () => { sleept = false; toon(); };
  lijn.addEventListener("pointerup", los); lijn.addEventListener("pointercancel", los);
  balk.addEventListener("click", (e) => { e.stopPropagation(); const b = e.target.closest("button"); if (b) b.blur(); });
  toon();
  return balk;
}

function videoToets(e) {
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
  const maakVideoElement = (p, nieuw) => {
    const v = el("video", { autoplay: true, preload: "metadata", src: bestandUrl(p) + (nieuw ? "&v=" + Date.now() : "") });
    v.addEventListener("error", () => { zetLader(false); mislukt(); });
    v.addEventListener("waiting", () => zetLader(true));
    v.addEventListener("canplay", () => zetLader(false));
    v.addEventListener("playing", () => zetLader(false));
    v.addEventListener("loadedmetadata", () => { zetLader(false); if (v.videoWidth === 0) mislukt(); else if (infoOpen) tekenInfo(); });
    return [v, videobalk(v, doos)];
  };
  const mislukt = () => {
    if (kapot) return; kapot = true;
    const balk = el("i"), meter = el("div", { class: "kbalk", hidden: true }, balk);
    const knop = el("button", { id: "omzetten", class: "knop hoofd", type: "button" }, "Omzetten (eenmalig)");
    const regel = el("p", {}, "Deze video kan dit venster niet direct afspelen.");
    const fout = (t) => { regel.textContent = t; knop.hidden = false; meter.hidden = true; };
    knop.addEventListener("click", async () => {
      knop.hidden = true; meter.hidden = false; regel.textContent = "Omzetten…"; balk.style.width = "0%";
      try { await API.post("/api/kijk/omzetten", { pad }); } catch (e) { return fout("Omzetten lukte niet."); }
      const tik = async () => {
        if (token !== tikken) return;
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
  doos.append(...maakVideoElement(pad, false));
  return doos;
}

// ---------- grote weergave ----------
function toonGroot(i) {
  if (i < 0 || i >= items.length) return;
  const wasBewerk = Bewerk.actief;
  if (wasBewerk) Bewerk.verlaat();
  index = i; const it = items[i];
  if (!(overFoto.get(it.pad) || {}).af) overFoto.delete(it.pad);        // toestel was nog niet ingelezen: opnieuw vragen
  $("groot").hidden = false;
  clearTimeout(zoomBadgeTimer); $("zoombadge").hidden = true;
  tikken++;
  zoom = { z: 1, x: 0, y: 0 }; rotatie = 0;
  $("draaiknop").hidden = !!it.video || wasBewerk;
  vul($("podium"), el("div", { class: "klader", "aria-label": "Laden" }), it.video ? maakVideo(it) : maakFoto(it));
  $("teller").textContent = `${i + 1} van ${items.length}`;
  const inMap = it.map || open || "";
  $("mappad").textContent = inMap.includes("/") ? mapLabel(inMap) : inMap;
  $("mappad").title = inMap ? `${inMap} — ${it.naam}` : it.naam;
  tekenStrip();
  if (infoOpen) tekenInfo();
  if (diaAan) planVolgendeDia();
  planVoorladen(i);
  if (wasBewerk) Bewerk.open(it);
}

// 31 dec: alleen de plaatjes die in beeld zijn (plus een randje). Een map van 6000 foto's maakte er anders 6000 bij elke eerste klik: seconden wachten.
const strook = { maat: 54, vak: null, knoppen: new Map(), wacht: 0 };       // 48 breed + 6 ertussen, zie .kstrook
function vulStrip() {
  const strip = $("strip"), marge = 12;
  const van = Math.max(0, Math.floor(strip.scrollLeft / strook.maat) - marge), tot = Math.min(items.length, Math.ceil((strip.scrollLeft + strip.clientWidth) / strook.maat) + marge);
  for (const [j, k] of strook.knoppen) if (j < van || j >= tot) { k.remove(); strook.knoppen.delete(j); }
  for (let j = van; j < tot; j++) {
    if (strook.knoppen.has(j)) continue;
    const it = items[j], k = el("button", { type: "button", "data-i": String(j), "data-pad": it.pad, title: it.naam, style: `left:${j * strook.maat}px` }, kijkThumb(it.pad, it.naam));
    strook.knoppen.set(j, k); strook.vak.append(k);
  }
  for (const [j, k] of strook.knoppen) k.classList.toggle("aan", j === index);
}
function tekenStrip() {
  const strip = $("strip");
  if (!editor || strip.hidden) return;                                 // niet te zien: ook niet maken
  let vloeiend = strook.knoppen.has(index) && !document.hidden && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!strook.vak || strip.dataset.map !== bron || Number(strip.dataset.n) !== items.length) {
    strip.dataset.map = bron; strip.dataset.n = String(items.length);
    vloeiend = false;                                                  // nieuwe map: meteen op de goede plek
    strook.knoppen.clear();
    strook.vak = el("div", { class: "kstrook", style: `width:${items.length * strook.maat - 6}px` });
    vul(strip, strook.vak);
  }
  strip.scrollTo({ left: strook.vak.offsetLeft + index * strook.maat - (strip.clientWidth - 48) / 2, behavior: vloeiend ? "smooth" : "instant" });
  vulStrip();
}
$("strip").addEventListener("scroll", () => { if (!strook.wacht && strook.vak) strook.wacht = requestAnimationFrame(() => { strook.wacht = 0; vulStrip(); }); }, { passive: true });
new ResizeObserver(() => { if (strook.vak && editor && !$("strip").hidden) vulStrip(); }).observe($("strip"));
function sluitGroot() {
  if (!groot()) return;
  if (Bewerk.actief) Bewerk.verlaat();
  tikken++;
  schakelDia(false);
  rotatie = 0;
  clearTimeout(volStilTimer);
  $("groot").classList.remove("stil", "vol");
  vul($("podium"));
  $("groot").hidden = true;
  if (isVol()) schakelVolscherm(false);
  const k = items[index] ? document.querySelector(`.kfoto[data-pad="${CSS.escape(items[index].pad)}"]`) : null;
  if (k) k.focus({ preventScroll: false });
}

// ---------- koppelingen & toetsenbord ----------
function verwerkToets(e) {
  if (!groot() && !document.querySelector("dialog[open]") && ((e.key === "/" && !(e.target && e.target.tagName === "INPUT")) || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f"))) {
    e.preventDefault(); Zoek.focus(); return;
  }
  if (e.target && e.target.tagName === "INPUT" && e.target.type !== "range") return;
  if (document.querySelector("dialog[open]")) {
    if (e.key === "?" && $("helpdialoog").open) { e.preventDefault(); $("helpdialoog").close(); }
    return;
  }
  const k = e.key;
  if (k === "?") { e.preventDefault(); schakelHelp(); return; }
  if (k === "Tab" && groot() && editor) { e.preventDefault(); schakelPanelen(); return; }
  if (groot() && Bewerk.actief && Bewerk.toets(e)) return;
  if ((e.ctrlKey || e.metaKey) && !e.altKey && (k === "z" || k === "Z")) { e.preventDefault(); maakOngedaan(); return; }
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  if (!groot()) {
    if (k.toLowerCase() === "m" && sel.size) { e.preventDefault(); if (alleenEditor()) NaarMap.open(items.filter((it) => sel.has(it.pad))); return; }
    if (k === "Escape" && $("kijkapp").classList.contains("mappen-open")) { e.preventDefault(); zetZijbalk(false); return; }
    if (k === "Escape" && editor) { e.preventDefault(); zetEditor(false); return; }         // 30 dec: Esc zet de editor uit
    if (k === "Escape" && Zoek.actief) { e.preventDefault(); Zoek.sluit(true); return; }
    if ((k === "ArrowLeft" || k === "ArrowRight" || k === "ArrowUp" || k === "ArrowDown") && beweegRasterFocus(k)) { e.preventDefault(); return; }
    if (k === "Delete") {
      let paden = [...sel];
      const f = document.activeElement;
      if (!paden.length && f && f.classList && f.classList.contains("kfoto")) paden = [f.dataset.pad];
      if (paden.length) { e.preventDefault(); if (alleenEditor()) weggooi(paden); }
    }
    return;
  }
  if (e.target && e.target.tagName === "INPUT" && k.startsWith("Arrow")) e.target.blur();
  if (e.shiftKey && (k === "ArrowLeft" || k === "ArrowRight")) { videoToets(e); return; }
  if (k.startsWith("Arrow") && panMetPijl(k)) { e.preventDefault(); return; }
  const acties = {
    ArrowRight: () => toonGroot(index + 1),
    ArrowLeft: () => toonGroot(index - 1),
    Escape: () => { if (diaAan) schakelDia(false); else if (isVol()) schakelVolscherm(false); else if (editor) zetEditor(false); else sluitGroot(); },
    "+": () => zoomOp(zoom.z * 1.25, 0, 0),
    "=": () => zoomOp(zoom.z * 1.25, 0, 0),
    "-": () => zoomOp(zoom.z * 0.8, 0, 0),
    0: () => zoomOp(1, 0, 0),
    1: zoomEchtePixels,
    i: () => schakelInfo(),
    r: draaiBeeld,
    s: () => schakelDia(),
    h: () => { if (editor) schakelStrip(); },
    f: () => schakelVolscherm(),
    e: () => { if (items[index]) { if (!editor) zetEditor(true); if (panelenVerborgen) schakelPanelen(false); $("draaiknop").hidden = true; Bewerk.open(items[index]); } },
    Delete: () => { if (items[index] && alleenEditor()) weggooi([items[index].pad]); },
    m: () => { if (items[index] && !items[index].video && alleenEditor()) NaarMap.open([items[index]]); else if (items[index] && items[index].video) videoToets(e); },
  };
  const fn = acties[k] || acties[k.toLowerCase()];
  if (fn) { e.preventDefault(); fn(); }
  else videoToets(e);
}

$("raster").addEventListener("click", klikRasterFoto);
$("strip").addEventListener("click", (e) => { const b = e.target.closest("button[data-i]"); if (b) toonGroot(Number(b.dataset.i)); });
$("terug").addEventListener("click", sluitGroot);
for (const id of ["editorknop", "editorgroot"]) $(id).addEventListener("click", () => zetEditor(!editor));
$("verkenner").addEventListener("click", async () => {
  if (!items[index]) return;
  const k = $("verkenner"); k.disabled = true;
  try { await API.post("/api/kijk/verkenner", { pad: items[index].pad }); }
  catch (e) { toast(e.message || "Openen in Verkenner lukte niet."); }
  finally { k.disabled = false; }
});
$("weg").addEventListener("click", () => { if (items[index]) weggooi([items[index].pad]); });
$("naarmap").addEventListener("click", () => { if (items[index]) NaarMap.open([items[index]]); });
$("infoknop").addEventListener("click", () => schakelInfo());
$("bewerkknop").addEventListener("click", () => {
  if (!items[index]) return;
  if (Bewerk.actief) { Bewerk.verlaat(); toonGroot(index); }
  else { if (panelenVerborgen) schakelPanelen(false); $("draaiknop").hidden = true; Bewerk.open(items[index]); }
});
$("b-ongedaan").addEventListener("click", () => Bewerk.ongedaan());
$("b-opnieuw").addEventListener("click", () => Bewerk.opnieuw());
$("b-annuleer").addEventListener("click", () => Bewerk.annuleer());
$("b-klaar").addEventListener("click", () => Bewerk.klaar());
$("draaiknop").addEventListener("click", draaiBeeld);
$("diaknop").addEventListener("click", () => schakelDia());
$("helpknop").addEventListener("click", schakelHelp);
$("volscherm").addEventListener("click", () => schakelVolscherm());
$("panelenknop").addEventListener("click", () => schakelPanelen());
$("zijbalkknop").addEventListener("click", () => zetZijbalk());
$("ksluier").addEventListener("click", () => zetZijbalk(false));
document.addEventListener("fullscreenchange", () => zetVolKlasse(isVol()));
$("groot").addEventListener("mousemove", () => { if (isVol()) toonVolChrome(); });
$("groot").addEventListener("pointermove", () => { if (isVol()) toonVolChrome(); });
$("raster").addEventListener("scroll", () => {
  clearTimeout(scrollTimer);
  scrollTimer = setTimeout(() => { if (open) opslag.schrijf("scroll", { map: open, y: $("raster").scrollTop }); }, 150);
}, { passive: true });
window.addEventListener("resize", () => { if (groot()) { if (Bewerk.actief) Bewerk.herschaal(); else pasBeeld(); } });
if (window.ResizeObserver) new ResizeObserver(() => { if (groot()) { if (Bewerk.actief) Bewerk.herschaal(); else pasBeeld(); } }).observe($("podium"));
document.addEventListener("keydown", verwerkToets);
// 27 dec: na een klik met de muis houdt de knop de focus niet vast. Anders krijgt hij bij de eerste pijltoets een oranje ring,
// en drukt de spatiebalk hem nog een keer in. Met Tab en Enter (detail 0) blijft de focus wel staan.
document.addEventListener("click", (e) => {
  const k = e.detail && e.target.closest ? e.target.closest("button") : null;
  if (k && k === document.activeElement && !k.classList.contains("kfoto") && !k.closest("dialog")) k.blur();
});

Zoek.init({
  toast, opslag,
  isGroot: groot,
  toonResultaat: toonZoekresultaat,
  begint: () => { if (open) voorZoeken = { map: open, y: $("raster").scrollTop }; mapWissel(open, null, open && onthoudPlek($("raster"), ".kdagblok", ".kfoto"), sel); open = null; sel = new Set(); tekenMappen(); },
  terug: () => {                                                       // Esc of leeg veld: terug naar de map en plek van voor het zoeken
    const v = voorZoeken; voorZoeken = null;
    if (v && boom.some((b) => b.rel === v.map)) { openMap(v.map, () => { $("raster").scrollTop = v.y; }); return; }
    bron = ""; items = []; dagen = [];
    vul($("raster"), legeStaat("leeg", "Kies links een map of zoek hierboven.", 88));
  },
});

Bewerk.init({
  groot: () => $("groot"),
  podium: () => $("podium"),
  paneel: () => $("bewerkpaneel"),
  gereedschap: () => $("b-gereedschap"),
  knop: () => $("bewerkknop"),
  stand: () => $("b-stand"),
  toast,
  verversPlaatje,
  versieVraag,
  huidigItem: () => items[index],
  volgendItem: () => items[index + 1],
  heropenGroot: () => { if (groot() && items[index]) toonGroot(index); },
  herlaadMap: async (behoudPad) => {
    if (!open && !Zoek.actief) return;
    globaleVersie = ++versieTeller;
    delete $("strip").dataset.map;
    await (open ? (f) => openMap(open, f) : Zoek.herlaad)(() => {
      const idx = behoudPad ? items.findIndex((it) => it.pad === behoudPad) : -1;
      if (idx >= 0) index = idx;
      if (groot() && items[index]) {
        $("teller").textContent = `${index + 1} van ${items.length}`;
        tekenStrip();
      }
    });
  },
  pasBeeld,
  zetLader,
  volume: () => volume,
  zetVolume: (v) => { volume = v; opslag.schrijf("vol", volume); },
});

let mapRij = Promise.resolve();
NaarMap.init({
  toast, opslag,
  boom: () => boom,
  open: () => open,
  magSlepen: () => editor && !bezig,
  bijSlepen: (pad) => (sel.size > 1 && sel.has(pad) ? gekozen() : items.filter((it) => it.pad === pad)),
  bezig: (doe) => (mapRij = mapRij.then(async () => {                    // snel achter elkaar M, Enter: op volgorde, nooit stil overslaan
    while (bezig) await new Promise((r) => setTimeout(r, 40));
    clearTimeout(voorlaadTimer); zetActieBezig(true);
    try { await doe(); } catch (e) { toast(e.message || "In een map zetten lukte niet."); }
    finally { zetActieBezig(false); }
  })),
  inBeeld: (it) => items.some((x) => x.pad === it.pad),
  klaar: async (paden, map) => {
    try { boom = await API.get("/api/bib/boom"); } catch (e) { /* aantallen later */ }
    if (open) { if (map !== open) haalUitBeeld(paden); else await openMap(open); }
    else { if (groot()) sluitGroot(); await Zoek.herlaad(() => {}); tekenMappen(); }
  },
});
NaarMap.koppelSlepen($("raster"), $("mappen"));

async function ververs() {                                              // nieuwe miniaturen, en je blijft op dezelfde plek
  globaleVersie = ++versieTeller;
  delete $("strip").dataset.map;
  const plek = onthoudPlek($("raster"), ".kdagblok", ".kfoto"), pad = groot() && items[index] ? items[index].pad : null;
  const weer = () => {
    plek();
    if (!pad || Bewerk.actief) return;
    const i = items.findIndex((it) => it.pad === pad);
    if (i >= 0) toonGroot(i); else if (items.length) toonGroot(Math.min(index, items.length - 1)); else sluitGroot();
  };
  if (open) await openMap(open, weer);
  else if (Zoek.actief) await Zoek.herlaad(weer);
}
AutoGroep.init({ toast, ververs });
bijTerugkomst(async () => {                                              // intussen iets veranderd in de LTC-app
  if (bezig || sel.size || Bewerk.actief || diaAan || (groot() && items[index] && items[index].video) || document.querySelector("dialog[open]")) return false;
  try { boom = await API.get("/api/bib/boom"); } catch (e) { return false; }
  if (open && !boom.some((b) => b.rel === open)) { if (groot()) sluitGroot(); open = null; items = []; dagen = []; vul($("raster"), legeStaat("map", "Deze map is er niet meer. Kies links een andere.")); tekenMappen(); return; }
  await ververs(); tekenMappen();
});

// ---------- start ----------
(async () => {
  zetEditor(false);
  $("raster").dataset.maat = rasterMaat;
  try { boom = await API.get("/api/bib/boom"); } catch (e) { boom = []; }
  tekenMappen();
  const laatste = opslag.lees("map", null);
  if (laatste && boom.some((b) => b.rel === laatste)) {
    const sc = opslag.lees("scroll", null);
    await openMap(laatste, () => {
      if (sc && sc.map === laatste && sc.y > 0) requestAnimationFrame(() => { $("raster").scrollTop = sc.y; });
    });
  } else {                                               // 25 dec: eerste keer: nieuwste jaar met foto's, anders de hoofdmap of de volste map
    const vol = boom.filter((b) => b.n > 0);
    const jaren = vol.filter((b) => /^\d{4}(\/|$)/.test(b.rel)).sort((a, b) => (a.rel < b.rel ? 1 : -1));
    const eerste = jaren[0] || vol.find((b) => b.rel === ".") || vol.sort((a, b) => b.n - a.n)[0];
    if (eerste) await openMap(eerste.rel);
  }
})();
