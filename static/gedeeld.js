// Logica van de app: API, lampjes, actie-stappen, panelen.
"use strict";
const FB = { status: null, luisteraars: [], acties: [], trips: [], mappen: [] };

const API = {
  async get(p) { const r = await fetch(p); const d = await r.json(); if (!r.ok) throw new Error(d.fout || r.status); return d; },
  async post(p, data) {
    const r = await fetch(p, { method: "POST", headers: { "Content-Type": "application/json", "X-Fotobeheer": "1" }, body: JSON.stringify(data || {}) });
    const d = await r.json(); if (!r.ok) throw new Error(d.fout || r.status); return d;
  },
};

function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, "");
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) e.append(k.nodeType ? k : document.createTextNode(String(k)));
  return e;
}
// 23 dec: icoon uit static/iconen.svg (28 dec: de server zet dat in de pagina, zodat een nieuw icoon er meteen staat); neemt de tekstkleur over. Zonder label is het versiering (tekst staat ernaast).
function icoon(naam, maat = 20, label) {
  const NS = "http://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg"), u = document.createElementNS(NS, "use");
  s.setAttribute("class", "icoon"); s.setAttribute("width", maat); s.setAttribute("height", maat);
  if (label) { s.setAttribute("role", "img"); s.setAttribute("aria-label", label); } else s.setAttribute("aria-hidden", "true");
  u.setAttribute("href", "#i-" + naam); s.append(u);
  return s;
}
// 31 dec: per ongeluk een andere map aangeklikt? Binnen 10 s terug = zelfde plek en zelfde selectie. Onthoudt alleen de map waar je net uit komt.
// wissel(van, naar, plek, sel): bij elke mapwissel aanroepen vóór het tekenen; geeft { plek, sel } terug als `naar` die vorige map is, anders null.
function VorigeMap(duur = 10000) {
  let vorige = null;
  return (van, naar, plek, sel) => {
    if (van === naar) return null;                       // zelfde map opnieuw laden is geen wissel
    const terug = vorige && vorige.map === naar && Date.now() < vorige.tot ? vorige : null;
    vorige = van ? { map: van, plek, sel, tot: Date.now() + duur } : null;
    return terug;
  };
}

// 30 dec: Ctrl+Z. Was de laatste stap in de andere app, dan komt er eerst een vraag terug (r.vraag); binnen 15 s nog een keer = ja.
let _ongedaanStap = null, _ongedaanTot = 0;
async function ongedaanMaken() {
  const r = await API.post("/api/bib/ongedaan", _ongedaanStap && Date.now() < _ongedaanTot ? { stap: _ongedaanStap } : {});
  _ongedaanStap = r.stap || null; _ongedaanTot = Date.now() + 15000;
  return r;
}

// 30 dec: LTC-app en LTC Foto's staan vaak naast elkaar open. Kom je terug in dit venster en is er intussen iets verplaatst of bewerkt,
// dan `ververs`. Geeft die false (nu even niet), dan opnieuw bij de volgende keer. Geeft een functie terug die ermee stopt.
function bijTerugkomst(ververs) {
  let gezien = null;
  const stand = () => API.get("/api/bib/stand").catch(() => null);
  const weg = async () => { if (gezien === null) gezien = await stand(); };
  const terug = async () => { const was = gezien, nu = was === null ? null : await stand(); if (nu === null) return; if (nu === was || (await ververs()) !== false) gezien = null; };
  addEventListener("blur", weg); addEventListener("focus", terug);
  return () => { removeEventListener("blur", weg); removeEventListener("focus", terug); };
}

// 30 dec: na opnieuw tekenen blijven staan waar je was. De hoogte van dagen buiten beeld is een schatting (content-visibility), dus
// alleen scrollTop terugzetten laat je ergens anders landen. Roep dit vóór het tekenen aan, en wat je terugkrijgt erna.
// `niet`: foto's die misschien naar een andere dag verhuizen; daar houden we ons niet aan vast.
function onthoudPlek(bak, blok, foto, niet = []) {
  const top = () => bak.getBoundingClientRect().top, y = bak.scrollTop, begin = top(), eind = begin + bak.clientHeight, over = new Set(niet);
  const hoogte = new Map(), zicht = [];
  for (const b of bak.querySelectorAll(blok)) {
    const r = b.getBoundingClientRect();
    hoogte.set(b.dataset.dag, r.height);
    if (r.bottom <= begin || r.top >= eind) continue;
    for (const f of b.querySelectorAll(foto)) {
      const t = f.getBoundingClientRect();
      if (t.bottom > begin && t.top < eind && !over.has(f.dataset.pad)) zicht.push([f.dataset.pad, t.top - begin]);
    }
  }
  return () => {
    for (const b of bak.querySelectorAll(blok)) if (hoogte.has(b.dataset.dag)) b.style.containIntrinsicHeight = `auto ${Math.round(hoogte.get(b.dataset.dag))}px`;
    bak.scrollTop = y;
    const zet = () => {
      for (const [pad, was] of zicht) {
        const f = bak.querySelector(`${foto}[data-pad="${CSS.escape(pad)}"]`);
        if (f) { bak.scrollTop += f.getBoundingClientRect().top - top() - was; return; }
      }
    };
    zet(); requestAnimationFrame(() => { zet(); requestAnimationFrame(zet); });
  };
}
// Klein icoon als het bestand zelf een datum of plek heeft. Geen icoon = ontbreekt. (LTC Foto's in de editor, en Bibliotheek)
// 31 dec: getekend door de opmaak (gedeeld.css), niet als losse svg: 12.000 svg's in een map van 6000 foto's maakten elke knop traag.
const metaIcoon = (datum, plek) => datum || plek ? el("span", { class: "kmeta" + (datum ? " md" : "") + (plek ? " mp" : ""), title: `In het bestand: ${[datum && "datum", plek && "plaats"].filter(Boolean).join(" en ")}` }) : null;

// Van welke bestanden staat er geen datum in het bestand zelf? De mapinhoud weet het al (it.datum); alleen zoekresultaten vraagt hij na.
async function zonderDatum(lijst) {
  const vraag = lijst.filter((it) => it.datum === undefined).map((it) => it.pad), zonder = new Set(lijst.filter((it) => it.datum === false).map((it) => it.pad));
  if (vraag.length) for (const p of (await API.post("/api/kijk/zonder_datum", { paden: vraag })).paden) zonder.add(p);
  return zonder;
}

// Een paneel claimt zijn container; trage antwoorden van een oud paneel tekenen daarna niets meer.
const claim = (c) => { const t = (c.dataset.token = Math.random().toString(36)); return () => c.dataset.token === t; };
// replaceChildren zou null als tekst "null" tonen; vul() laat lege onderdelen weg.
const vul = (c, ...kids) => c.replaceChildren(...kids.flat().filter((k) => k != null && k !== false));
// 18 dec: mislukt laden (server druk) -> tot 3x opnieuw proberen in plaats van een grijs vak te laten staan
const thumbOpnieuw = (img) => { const n = +(img.dataset.poging || 0); if (n >= 3) return; img.dataset.poging = n + 1;
  setTimeout(() => { img.src = img.src.replace(/&r=\d+$/, "") + "&r=" + (n + 1); }, 1500 * (n + 1)); };
const thumb = (pad, alt) => el("img", { class: "duim", src: "/api/thumb?pad=" + encodeURIComponent(pad), alt: alt || "", loading: "lazy", onerror: (e) => thumbOpnieuw(e.target), onload: (e) => e.target.classList.add("geladen"), decoding: "async" });
// Pad zoals jij het kent: vanaf de bibliotheek (2026/2026-09 Kuching/...), altijd met /.
const kort = (p) => {
  const s = (p || "").replace(/\\/g, "/"), i = s.lastIndexOf("/Fotobibliotheek/");
  return i >= 0 ? s.slice(i + "/Fotobibliotheek/".length) : s.split("/").slice(-2).join("/");
};
// 23 dec: leesbare mapnaam (zonder dubbel jaar of YYYY-MM voorvoegsel) en periode-omschrijving voor mappenkoppen.
function mapLabel(rel) {
  if (!rel) return "";
  if (rel === "." || /^\d{4}$/.test(rel)) return "Losse foto's";
  const seg = rel.split("/").pop();
  return seg.replace(/^\d{4}(?:-\d{2})?\s+/, "") || seg;
}
function periodeTekst(dagen, items) {
  const lijst = Array.isArray(items) ? items : [];
  const v = lijst.filter((x) => x.video).length, f = lijst.length - v;
  const aantal = !lijst.length ? "Lege map"
    : (v && f) ? `${lijst.length} foto's en video's`
    : v ? (v === 1 ? "1 video" : `${v} video's`)
    : (f === 1 ? "1 foto" : `${f} foto's`);
  const datums = (Array.isArray(dagen) ? dagen : []).map((d) => d.dag).filter(Boolean).sort();
  if (!datums.length) return aantal;
  const maakD = (s) => new Date(s + "T12:00:00");
  const d1 = maakD(datums[0]), d2 = maakD(datums[datums.length - 1]);
  const maand = (d) => d.toLocaleDateString("nl-NL", { month: "long" });
  const vol = (d) => d.toLocaleDateString("nl-NL", { day: "numeric", month: "long", year: "numeric" });
  if (datums[0] === datums[datums.length - 1]) return `${aantal}, ${vol(d1)}`;
  if (d1.getFullYear() === d2.getFullYear()) {
    if (d1.getMonth() === d2.getMonth()) return `${aantal}, ${d1.getDate()} tot ${d2.getDate()} ${maand(d2)} ${d2.getFullYear()}`;
    return `${aantal}, ${d1.getDate()} ${maand(d1)} tot ${d2.getDate()} ${maand(d2)} ${d2.getFullYear()}`;
  }
  return `${aantal}, ${vol(d1)} tot ${vol(d2)}`;
}

// ---------- vaste zones (17 dec, zie static/UI-LEESMIJ.md) ----------
/** Schermkop: titel + uitleg (max. 2 regels). Direct in <main> blijft hij bovenaan staan bij scrollen.
 *  `onder` (bijv. een stappenbalk) hoort bij de kop en blijft dus ook staan. */
const Kop = (titel, uitleg, ...onder) =>
  el("header", { class: "schermkop" }, el("h2", {}, titel), uitleg ? el("p", { class: "uitleg", title: uitleg }, uitleg) : null, ...onder);

/** Meldingsregel met vaste hoogte: staat er altijd, ook leeg, zodat er niets verschuift.
 *  r.zet(soort, tekst, knop?) met soort info | goed | fout | let; r.zet() maakt hem leeg.
 *  `cls` = extra klassen, bijv. "een-regel" (lager, voor in een werkbalk-scherm). */
function Statusregel(cls = "") {
  const r = el("div", { class: `melding zone-status ${cls}`, role: "status", "aria-live": "polite" });
  r.zet = (soort, tekst, knop) => {
    r.className = `melding zone-status ${cls} ${soort || ""}`;
    r.title = tekst || "";
    vul(r, tekst ? el("span", {}, tekst) : null, knop);
  };
  return r;
}

async function startPolling() {
  FB.acties = await API.get("/api/acties");
  FB.trips = await API.get("/api/trips");
  const tik = async () => {
    try { FB.status = await API.get("/api/status"); FB.luisteraars.forEach((f) => f(FB.status)); document.body.classList.remove("offline"); }
    catch (e) { document.body.classList.add("offline"); }
  };
  await tik(); setInterval(tik, 2000);
}
const opStatus = (f) => { FB.luisteraars.push(f); if (FB.status) f(FB.status); return () => (FB.luisteraars = FB.luisteraars.filter((x) => x !== f)); };
const actie = (naam) => FB.acties.find((a) => a.naam === naam) || { naam, titel: naam, uitleg: "" };
const lamp = (id) => (FB.status ? FB.status.lampjes.find((l) => l.id === id) : null) || {};

function renderLampjes(c, letop) {
  opStatus((s) => {
    const rij = (l) => el("span", { class: `lamp lamp-${l.kleur}`, title: `${l.naam}: ${l.tekst}` }, el("i", { "aria-hidden": "true" }), el("b", {}, l.naam), " ", l.tekst);
    vul(c, ...s.lampjes.map(rij));
    if (letop) {
      const waarschuwingen = s.lampjes.filter((l) => l.kleur === "rood" || l.kleur === "oranje");
      letop.hidden = !waarschuwingen.length;
      vul(letop, ...waarschuwingen.map((l) => el("span", { class: `lamp-kort lamp-${l.kleur}`, title: `${l.naam}: ${l.tekst}` }, el("i", { "aria-hidden": "true" }), l.naam)));
    }
  });
}

// ---------- actie: controleren, proefdraaien, bevestigen, uitvoeren, nacontrole ----------
const STAPPEN = ["Controleren", "Proefdraaien", "Bevestigen", "Uitvoeren", "Nacontrole"];
const FASE_STAP = { controleren: 0, proef: 1, wacht: 2, uitvoeren: 3, nacontrole: 4, klaar: 5 };

function ActieFlow(c, naam, opties = {}) {
  const a = actie(naam);
  const actief = claim(c);
  const ver = el("ul", { class: "vereisten" });
  const stappen = el("ol", { class: "stappen" }, STAPPEN.map((s) => el("li", { title: s }, s)));
  // 31 dec: één hoofdknop op één plek. Alleen kopiëren (a.meteen): één klik doet alles. Anders wordt Proefdraaien daar Uitvoeren.
  // Sorteren en Trips (a.terug): ook één klik, met daarna een knop die precies die ronde terugzet.
  let terug = null;
  const knopTerug = el("button", { class: "knop stil terug", hidden: true, onclick: async () => {
    knopTerug.disabled = knopProef.disabled = true; toon("info", "Bezig met terugzetten…");
    try {
      const r = await API.post("/api/bib/ongedaan", { groep: terug.groep });
      toon(r.overgeslagen || r.in_gebruik ? "let" : "goed", `${r.teruggezet} ${r.teruggezet === 1 ? "bestand staat" : "bestanden staan"} weer waar ${r.teruggezet === 1 ? "het stond" : "ze stonden"}.`
        + (r.overgeslagen ? ` ${r.overgeslagen} niet: intussen verplaatst of veranderd.` : "") + (r.in_gebruik ? ` ${r.in_gebruik} in gebruik door een ander programma; probeer die straks nog eens.` : ""));
    } catch (e) { toon("fout", e.message); }
    knopTerug.disabled = false; laadVereisten(true); await laadTerug();
  } });
  const laadTerug = async () => {
    if (!a.terug) return;
    terug = await API.get("/api/terug/" + naam).catch(() => null);
    if (!actief()) return;
    if (terug) {
      const d = new Date(terug.tijd * 1000), vandaag = d.toDateString() === new Date().toDateString();
      knopTerug.textContent = `Terugdraaien (${terug.n})`;
      knopTerug.title = `Zet ${terug.n} ${terug.n === 1 ? "bestand" : "bestanden"} terug van ${vandaag ? "vandaag" : d.toLocaleDateString("nl-NL", { day: "numeric", month: "long" })} ${d.toLocaleTimeString("nl-NL", { hour: "2-digit", minute: "2-digit" })}`;
    }
    if (FB.status) bij(FB.status);
  };
  const startTekst = a.meteen ? "Starten" : "Proefdraaien";
  const knopProef = el("button", { class: "knop proef hoofd", onclick: async () => { melding.zet(); try { await API.post("/api/proef/" + naam, { door: true }); } catch (e) { toon("fout", e.message); } } }, startTekst);
  const knopUit = el("button", { class: "knop hoofd proef", hidden: true, disabled: true, onclick: async () => { const t = FB.status.taak; try { await API.post("/api/uitvoeren", { plan_id: t.plan_id, ...(vraagBevestig(t) ? { bevestigd: true } : {}) }); } catch (e) { toon("fout", e.message); } } }, "Uitvoeren");
  const knopStop = el("button", { class: "knop stil onzichtbaar", disabled: true, onclick: () => API.post("/api/stop") }, "Stoppen");
  const balk = el("div", { class: "balk" }, el("span"));
  const vgTekst = el("p", { class: "vg-tekst" });
  const voortgang = el("div", { class: "voortgang onzichtbaar" }, balk, vgTekst);
  const tegels = el("div", { class: "getallen" });
  const tabel = el("details", { class: "items", hidden: true });
  const melding = Statusregel();
  const let_op = el("div", { class: "melding let", hidden: true });
  const extra = el("div", { class: "extra" });
  // knop = {actie, tekst}: verwijst naar een andere stap (bijv. eerst vernieuwen). openStap staat in schermen.js.
  // 17 dec: waarschuwing met bevestig:true = eerst "Toch doorgaan" aanvinken; de stand blijft per plan_id bewaard
  const aangevinkt = {};
  const vraagBevestig = (t) => !!(t.waarschuwing && t.waarschuwing.bevestig);
  const vinkNodig = (t) => vraagBevestig(t) && !a.meteen;               // alleen kopiëren: de knop "Toch doorgaan" is genoeg
  const knopNaar = (k) => el("button", { class: "knop", onclick: () => (window.openStap ? window.openStap(k.actie) : openPaneel(c, k.actie)) }, k.tekst);
  const toon = (soort, tekst, knop) => melding.zet(soort, tekst, knop ? knopNaar(knop) : null);

  const verKop = el("h3", {}, "Klaar om te starten?");
  // Melding altijd op dezelfde plek vóór voortgang en bestandslijst, zodat niets verschuift.
  vul(c, Kop(a.titel, a.uitleg),
    stappen, verKop, ver, el("div", { class: "knoppen" }, knopUit, knopProef, knopTerug, knopStop),
    melding, let_op, voortgang, tegels, extra, tabel);

  // Na een gelukte actie is "Import is leeg" geen fout maar het gevolg: dan grijs en een andere kop.
  const laadVereisten = async (naKlaar = false) => {
    const v = await API.get("/api/vereisten/" + naam);
    if (!actief()) return false;
    verKop.textContent = naKlaar ? "Voor een volgende ronde" : "Klaar om te starten?";
    ver.replaceChildren(...v.map((x) => el("li", { class: x.ok ? "ok" : naKlaar ? "rust" : "nee" },
      x.ok ? icoon("check", 16) : naKlaar ? el("span", { class: "ver-streep", "aria-hidden": "true" }, "–") : icoon("sluit", 16),
      el("span", {}, x.tekst))));
    return v.every((x) => x.ok);
  };
  laadVereisten();
  let laatsteFase = null, laatstePlan = null, uitVanaf = 0;

  const bij = (s) => {
    const t = s.taak, mijn = t.actie === naam;
    const bezig = ["controleren", "proef", "uitvoeren", "nacontrole"].includes(t.fase);
    knopProef.disabled = bezig;
    knopTerug.hidden = !terug || bezig;
    const leeg = a.meteen && !t.aantal_items;                 // niets te kopiëren: ook niets uit te voeren
    const klaarVoor = mijn && t.fase === "wacht" && !leeg;
    if (klaarVoor && knopUit.hidden) { uitVanaf = Date.now() + 600; setTimeout(() => actief() && bij(FB.status), 620); }   // dubbelklik op Proefdraaien voert niet meteen uit
    knopUit.hidden = !klaarVoor;
    knopUit.disabled = !klaarVoor || Date.now() < uitVanaf || (vinkNodig(t) && !aangevinkt[t.plan_id]);
    knopUit.textContent = vraagBevestig(t) && a.meteen ? "Toch doorgaan" : "Uitvoeren";
    knopProef.textContent = klaarVoor ? "Opnieuw proefdraaien" : startTekst;
    knopProef.classList.toggle("hoofd", !klaarVoor); knopProef.classList.toggle("stil", klaarVoor);
    const magStop = mijn && t.fase === "uitvoeren";
    knopStop.classList.toggle("onzichtbaar", !magStop);
    knopStop.disabled = !magStop;
    if (!mijn) {
      stappen.querySelectorAll("li").forEach((li) => (li.className = ""));
      if (bezig) toon("info", `Er loopt al een andere actie: ${t.titel}. Wacht tot die klaar is.`);
      return;
    }
    let nu = FASE_STAP[t.fase];
    const fout = ["fout", "geweigerd", "gestopt", "onderbroken"].includes(t.fase);
    if (fout) nu = t.fase === "geweigerd" ? 0 : t.resultaat ? 4 : t.plan_id ? 3 : 1;
    stappen.querySelectorAll("li").forEach((li, i) => (li.className = i < nu ? "klaar" : i === nu ? (fout ? "mis" : "nu") : ""));
    const toonVg = (t.fase === "uitvoeren" || t.fase === "proef") && !!(t.voortgang && t.voortgang.totaal);
    voortgang.classList.toggle("onzichtbaar", !toonVg);
    if (t.voortgang && t.voortgang.totaal) {
      balk.firstChild.style.width = Math.round((100 * t.voortgang.n) / t.voortgang.totaal) + "%";
      vgTekst.textContent = `${t.voortgang.n} van ${t.voortgang.totaal}${t.voortgang.rest ? " · " + t.voortgang.rest : ""}${t.voortgang.tekst ? " · " + t.voortgang.tekst : ""}`;
    }
    if (t.plan_id !== laatstePlan && t.samenvatting) {
      laatstePlan = t.plan_id;
      tegels.replaceChildren(...Object.entries(t.duur ? { ...t.samenvatting, "duurt ongeveer": t.duur } : t.samenvatting).map(([k, v]) => el("div", { class: "getal" }, el("strong", {}, v), el("span", {}, k))));
      const items = t.items || [];
      tabel.hidden = !items.length;
      tabel.replaceChildren(el("summary", {}, `Per bestand (${Math.min(items.length, 200)} van ${t.aantal_items || items.length})`),
        el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Bestand"), el("th", {}, "Uitkomst"), el("th", {}, "Waarom / waarheen"))),
          el("tbody", {}, items.slice(0, 200).map((i) => el("tr", { class: "u-" + (i.uitkomst || i.categorie) },
            el("td", {}, i.naam), el("td", {}, i.uitkomst || i.categorie), el("td", {}, i.doel ? kort(i.doel) + (i.reden ? " — " + i.reden : "") : i.reden || ""))))));
    }
    if (t.id + t.fase !== laatsteFase) {                      // met id: twee snelle rondes na elkaar eindigen allebei op 'klaar'
      laatsteFase = t.id + t.fase;
      const teksten = { proef: a.meteen ? "Kijken wat er nieuw is…" : "Proef loopt: er verandert niets.", wacht: (t.melding || "Proef klaar.") + (leeg || a.meteen ? "" : vinkNodig(t) ? " Lees de waarschuwing hieronder en zet het vinkje aan." : " Klopt dit? Druk dan op Uitvoeren."),
        uitvoeren: "Bezig. Je kunt intussen andere schermen bekijken; de actie loopt door.", nacontrole: "Controleren of alles goed staat…" };
      if (teksten[t.fase]) toon("info", teksten[t.fase]);
      let_op.hidden = !(t.fase === "wacht" && t.waarschuwing);
      if (!let_op.hidden) {
        const vink = vinkNodig(t) ? el("label", { class: "bevestig-rij" }, el("input", { type: "checkbox", class: "bevestig", checked: !!aangevinkt[t.plan_id],
          onchange: (e) => { aangevinkt[t.plan_id] = e.target.checked; knopUit.disabled = !e.target.checked; } }), " Toch doorgaan") : null;
        vul(let_op, t.waarschuwing.tekst, t.waarschuwing.knop ? knopNaar(t.waarschuwing.knop) : null, vink);
      }
      if (t.fase === "klaar") { toon("goed", "Gelukt. " + (t.melding || "") + (a.terug ? " Klopt het niet? Klik op Terugdraaien." : "")); laadVereisten(true); }
      if (t.fase === "klaar" || fout) laadTerug();
      if (fout) toon(t.fase === "geweigerd" ? "let" : "fout", t.melding || "Er ging iets mis.", t.knop);   // geweigerd = uitleg, geen fout
      if (opties.naKlaar && (t.fase === "klaar" || t.fase === "wacht")) opties.naKlaar(extra, t);
    }
  };
  laadTerug();
  const stop = opStatus((s) => (actief() ? bij(s) : stop()));
}

// ---------- datums & trips: voorstellen en zelf kiezen ----------
async function DatumsPaneel(c) {
  const actief = claim(c);
  const opnieuw = () => setTimeout(() => actief() && DatumsPaneel(c), 900);
  const d = await API.get("/api/datums");
  FB.trips = await API.get("/api/trips");
  if (!actief()) return;
  const s = d.samenvatting || {};
  const voorstel = d.items.filter((i) => i.categorie === "voorstel");
  const hand = d.items.filter((i) => i.categorie === "handmatig");
  const auto = d.items.filter((i) => i.categorie.startsWith("auto"));
  const kaart = (i, aan) => el("label", { class: "fotokaart" }, el("input", { type: "checkbox", checked: aan, value: i.bestand }), thumb(i.bestand, i.naam),
    el("span", { class: "fk-naam" }, i.naam), el("span", { class: "fk-reden" }, i.reden));
  const raster = (lijst, aan) => el("div", { class: "fotoraster" }, lijst.slice(0, 120).map((i) => kaart(i, aan)));
  const gekozen = (r) => [...r.querySelectorAll("input:checked")].map((x) => x.value);
  const msg = Statusregel();

  if (!d.items.length && !s.klopt) {
    vul(c, Kop("Datums & trips"), el("p", { class: "leeg" }, "Je bibliotheek is nog niet nagelopen."),
      el("div", { class: "knoppen" }, el("button", { class: "knop hoofd", onclick: () => openPaneel(c, "datums") }, "Nu controleren")));
    return;
  }
  const rv = raster(voorstel, true), rh = raster(hand, false);
  const tripKeuze = el("select", { "aria-label": "Trip" }, FB.trips.slice().sort((x, y) => (x.van < y.van ? 1 : -1)).map((t) => el("option", { value: t.map }, t.map.split("/").pop())));
  const datumKeuze = el("select", { "aria-label": "Datum" }, el("option", { value: "laatste_dag" }, "Datum: laatste dag van de trip"),
    el("option", { value: "eerste_dag" }, "Datum: eerste dag van de trip"), el("option", { value: "behoud" }, "Datum laten staan"));
  const nietGelukt = (f) => (f.length ? ` ${f.length} niet gelukt: ${f.slice(0, 3).join("; ")}.` : "");
  const neemOver = async () => {
    const ok = new Set(gekozen(rv)); const groepen = {};
    voorstel.filter((i) => ok.has(i.bestand)).forEach((i) => { const k = (i.trip || "") + "|" + (i.datum_modus || "behoud"); (groepen[k] = groepen[k] || []).push(i.bestand); });
    let n = 0; const mis = [];
    try { for (const [k, b] of Object.entries(groepen)) { const [trip, modus] = k.split("|"); const r = await API.post("/api/toewijzen", { bestanden: b, trip: trip || null, datum_modus: modus }); n += r.gedaan; mis.push(...r.fouten); }
      msg.zet(mis.length ? "let" : "goed", `${n} voorstellen overgenomen.${nietGelukt(mis)}`); opnieuw();
    } catch (e) { msg.zet("fout", e.message); }
  };
  const wijsToe = async () => {
    const b = gekozen(rh); if (!b.length) return msg.zet("fout", "Vink eerst foto's aan.");
    try { const r = await API.post("/api/toewijzen", { bestanden: b, trip: tripKeuze.value, datum_modus: datumKeuze.value });
      msg.zet(r.fouten.length ? "let" : "goed", `${r.gedaan} foto's naar ${tripKeuze.value.split("/").pop()}.${nietGelukt(r.fouten)}`); opnieuw();
    } catch (e) { msg.zet("fout", e.message); }
  };
  vul(c,
    Kop("Datums & trips", `${s.klopt || 0} kloppen. ${auto.length} kan de app zelf herstellen, ${voorstel.length} ${voorstel.length === 1 ? "voorstel wacht" : "voorstellen wachten"} op je akkoord, ${hand.length} moet je zelf kiezen.`),
    msg,
    auto.length ? el("section", { class: "blok" }, el("h3", {}, `Zelf te herstellen (${auto.length})`),
      el("p", {}, "Zekere datum (camera of bestandsnaam) maar verkeerde map of ontbrekende datum. Druk bij Datums & trips controleren op Uitvoeren om deze te herstellen.")) : null,
    el("section", { class: "blok" }, el("h3", {}, `Voorstellen (${voorstel.length})`),
      voorstel.length ? [el("p", {}, "Waarschijnlijke trip op basis van de WhatsApp-ontvangstdatum of de bestandsdatum. Vink uit wat niet klopt."), rv,
        el("div", { class: "knoppen" }, el("button", { class: "knop hoofd", onclick: neemOver }, "Aangevinkte voorstellen overnemen"))] : el("p", { class: "leeg" }, "Geen voorstellen.")),
    el("section", { class: "blok" }, el("h3", {}, `Zelf kiezen (${hand.length})`),
      hand.length ? [el("p", {}, "Geen bruikbare datum. Vink foto's aan die bij dezelfde reis horen en kies de trip."), rh,
        el("div", { class: "knoppen" }, tripKeuze, datumKeuze, el("button", { class: "knop hoofd", onclick: wijsToe }, "Toewijzen aan trip"))] : el("p", { class: "leeg" }, "Niets om zelf te kiezen.")));
}

// ---------- twijfelgevallen ----------
// 15 dec: één geval tegelijk, groot naast elkaar, knoppen die zeggen wat er gebeurt (1/2/3, pijltjes, spatie = wissel groot).
const mb = (n) => (n / 1e6).toLocaleString("nl-NL", { maximumFractionDigits: 1 }) + " MB";
const datumNL = (d) => (d ? d.slice(8, 10) + "-" + d.slice(5, 7) + "-" + d.slice(0, 4) + (d.slice(11, 16) && d.slice(11, 16) !== "00:00" ? " " + d.slice(11, 16) : "") : "onbekend");
async function TwijfelPaneel(c) {
  const actief = claim(c);
  let lijst = await API.get("/api/twijfel");
  const mappen = await API.get("/api/mappen");
  if (!actief()) return;
  const leeg = (t) => vul(c, el("h2", {}, "Twijfelgevallen"), el("p", { class: "leeg" }, t));
  if (!lijst.length) return leeg("Geen twijfelgevallen. Na het sorteren verschijnen ze hier.");
  const totaal = lijst.length;
  let i = 0, groot = null;                                  // groot: null | "nieuw" | "oud"
  const kaart = (i0, wie) => {
    const x = wie === "nieuw" ? i0.nieuw || {} : i0.oud || {};
    const pad = wie === "nieuw" ? i0.bestand : i0.lijkt_op;
    const rij = (k, v) => v ? el("tr", {}, el("td", {}, k), el("td", {}, v)) : null;
    return el("div", { class: "tw-kant " + wie },
      el("div", { class: "tw-label" }, wie === "nieuw" ? "Nieuw · uit je telefoon" : "Al in je bibliotheek"),
      pad ? el("img", { class: "tw-foto", src: "/api/thumb?groot=1&pad=" + encodeURIComponent(pad), alt: x.naam || "", title: "Klik voor groot",
        onclick: () => { groot = wie; teken(); } }) : el("div", { class: "tw-foto leeg" }, "Geen foto om mee te vergelijken"),
      el("table", { class: "tw-info" }, rij("Naam", x.naam), rij("Datum", datumNL(x.datum)),
        rij("Formaat", [x.breedte ? `${x.breedte} × ${x.hoogte}` : null, x.grootte ? mb(x.grootte) : null].filter(Boolean).join(" · ")),
        wie === "nieuw" ? rij("Bron", x.bron) : rij("Map", x.map)));
  };
  const kies = async (k, map) => {
    const g = lijst[i];
    if (k !== "later") {
      try { await API.post("/api/twijfel", { naam: g.naam, keuze: k, map }); }
      catch (e) { return alert(e.message); }
      lijst.splice(i, 1);
      if (!lijst.length) return leeg(`Alle ${totaal} gevallen gekozen. Mooi.`);
      if (i >= lijst.length) i = 0;
    } else i = (i + 1) % lijst.length;                     // later: komt aan het eind terug
    groot = null; teken();
  };
  function teken() {
    if (!actief()) return;
    const g = lijst[i];
    if (groot) {
      const pad = groot === "nieuw" ? g.bestand : g.lijkt_op;
      return vul(c, el("div", { class: "tw-groot" },
        el("div", { class: "tw-label" }, (groot === "nieuw" ? "Nieuw · uit je telefoon" : "Al in je bibliotheek") + " — spatie wisselt, Esc of klik sluit"),
        el("img", { src: "/api/thumb?groot=1&pad=" + encodeURIComponent(pad), alt: "", onclick: () => { groot = null; teken(); } })));
    }
    const map = el("select", { "aria-label": "Map voor de nieuwe foto" },
      (g.voorstel && !mappen.includes(g.voorstel) ? [g.voorstel, ...mappen] : mappen).map((m) => el("option", { value: m, selected: m === g.voorstel }, m)));
    const knop = (n, titel, uitleg, k, extra) => el("div", { class: "tw-keuze" + (k === "later" ? " stil" : "") },
      el("button", { class: "knop", onclick: () => kies(k, map.value) }, el("span", { class: "toets" }, n), titel),
      el("p", {}, uitleg), extra || null);
    vul(c, el("div", { class: "tw" },
      el("header", { class: "tw-kop" }, el("h2", {}, `Nakijken · geval ${totaal - lijst.length + 1} van ${totaal}`),
        el("div", { class: "knoppen" }, el("button", { class: "knop stil icoonknop", type: "button", "aria-label": "Vorige", title: "Vorige (←)", onclick: () => { i = (i - 1 + lijst.length) % lijst.length; teken(); } }, icoon("terug", 18)),
          el("button", { class: "knop stil icoonknop", type: "button", "aria-label": "Volgende", title: "Volgende (→)", onclick: () => { i = (i + 1) % lijst.length; teken(); } }, icoon("verder", 18)))),
      el("div", { class: "tw-balk" }, el("div", { style: `width:${Math.round(100 * (totaal - lijst.length) / totaal)}%` })),
      el("div", { class: "tw-waarom" }, g.waarom || g.reden),
      el("div", { class: "tw-paar" }, kaart(g, "nieuw"), kaart(g, "oud")),
      el("p", { class: "uitleg" }, "Klik op een foto voor groot; daar wisselt de spatie tussen de twee. Toetsen 1, 2 en 3 kiezen."),
      el("div", { class: "tw-keuzes" },
        knop("1", "Andere foto", "Allebei bewaren. De nieuwe gaat naar:", "bibliotheek", map),
        knop("2", "Zelfde foto", "De nieuwe gaat naar de quarantaine. Je bibliotheek blijft zoals hij is.", "dubbel"),
        knop("3", "Weet ik niet", "Overslaan; komt later terug.", "later"))));
  }
  const toets = (e) => {
    if (!actief() || !document.contains(c)) return document.removeEventListener("keydown", toets);
    if (e.target.closest && e.target.closest("select, input, textarea")) return;
    if (groot) {
      if (e.key === " ") { e.preventDefault(); groot = groot === "nieuw" ? (lijst[i].lijkt_op ? "oud" : "nieuw") : "nieuw"; teken(); }
      else if (e.key === "Escape") { groot = null; teken(); }
      return;
    }
    if (e.key === "1") kies("bibliotheek", c.querySelector(".tw-keuze select").value);
    else if (e.key === "2") kies("dubbel");
    else if (e.key === "3") kies("later");
    else if (e.key === "ArrowRight") { i = (i + 1) % lijst.length; teken(); }
    else if (e.key === "ArrowLeft") { i = (i - 1 + lijst.length) % lijst.length; teken(); }
  };
  document.addEventListener("keydown", toets);
  teken();
}

// ---------- trips ----------
async function TripsPaneel(c) {
  // 16 dec: alleen naam, van en tot. Opslaan bewaart de lijst; verplaatsen gaat via "Trips bijwerken" (proef -> uitvoeren).
  const actief = claim(c);
  let trips = await API.get("/api/trips");
  if (!actief()) return;
  const msg = Statusregel("trips-melding een-regel");
  const flow = el("div", { class: "trips-flow" });
  const veld = (t, k, type) => el("input", { value: t[k] || "", "data-k": k, "aria-label": k, type, placeholder: k === "naam" ? "Nieuwe trip…" : null });
  const rij = (t) => {
    const tr = el("tr", { "data-was": t.map || null },
      el("td", {}, veld(t, "naam", "text"), t.map ? el("small", { class: "trips-map" }, t.map) : null),
      el("td", {}, veld(t, "van", "date")), el("td", {}, veld(t, "tot", "date")),
      el("td", { class: "getal" }, t.map ? String(t.foto_s) : ""),
      el("td", {}, t.map ? el("button", { class: "knop stil weghalen", type: "button", "aria-label": "Weghalen", title: "Weghalen uit de lijst", onclick: () => { tr.remove(); msg.zet("info", "Weggehaald uit de lijst. Druk op Opslaan om het te bewaren. De map en de foto's blijven staan."); } },
        el("span", { class: "lang" }, "Weghalen"), el("span", { class: "kort", "aria-hidden": "true" }, icoon("sluit", 16))) : null));
    KalenderBij(tr.querySelector('[data-k="van"]'), tr.querySelector('[data-k="tot"]'));
    return tr;
  };
  const body = el("tbody");
  const teken = () => body.replaceChildren(...trips.map(rij), rij({}));
  teken();
  const lees = () => [...body.rows].map((r) => ({ ...Object.fromEntries([...r.querySelectorAll("input")].map((x) => [x.dataset.k, x.value.trim()])), was: r.dataset.was }));
  vul(c, Kop("Trips", "Vul naam, van en tot in en sla op. Starten zet losse foto's in de goede map; wat al in een map staat, blijft daar. Met Terugdraaien staat alles weer waar het stond."),
    el("div", { class: "breed" }, el("table", { class: "trips" }, el("thead", {}, el("tr", {}, ["Naam", "Van", "Tot", "Foto's", ""].map((h) => el("th", {}, h)))), body)),
    el("div", { class: "knoppen trips-acties" }, el("button", { class: "knop hoofd", onclick: async () => {
      try {
        await API.post("/api/trips", lees());
        trips = await API.get("/api/trips"); teken();
        msg.zet("goed", "Opgeslagen.");
        ActieFlow(flow, "trips");
      } catch (e) { msg.zet("fout", e.message); } } }, "Opslaan"), msg), flow);
  ActieFlow(flow, "trips");
}

async function LogboekPaneel(c) {
  const actief = claim(c);
  const l = await API.get("/api/logboek");
  if (!actief()) return;
  const nl = { klaar: "gelukt", fout: "mislukt", gestopt: "gestopt", geweigerd: "niet gestart", onderbroken: "onderbroken", wacht: "proef, niet uitgevoerd" };
  vul(c, Kop("Logboek", "Alle eerdere acties. Elke verplaatsing staat ook in verplaatsingen.tsv."),
    l.length ? el("table", { class: "logboek" }, el("thead", {}, el("tr", {}, ["Wanneer", "Actie", "Uitkomst", "Melding"].map((h) => el("th", {}, h)))),
      el("tbody", {}, l.map((r) => el("tr", { class: "f-" + r.fase }, el("td", {}, (r.start || "").replace("T", " ").slice(0, 16)), el("td", {}, r.titel), el("td", {}, nl[r.fase] || r.fase), el("td", {}, r.melding || ""))))) :
      el("p", { class: "leeg" }, "Nog geen acties gedaan."));
}

const grootteNL = (b) => b < 1e3 ? `${b} B`
  : b < 1e6 ? `${(b / 1e3).toLocaleString("nl-NL", { maximumFractionDigits: 1 })} KB`
  : b < 1e9 ? `${(b / 1e6).toLocaleString("nl-NL", { maximumFractionDigits: 1 })} MB`
  : `${(b / 1e9).toLocaleString("nl-NL", { maximumFractionDigits: 2 })} GB`;

async function QuarantainePaneel(c) {
  const actief = claim(c);
  const msg = Statusregel("een-regel");
  const d = await API.get("/api/quarantaine");
  if (!actief()) return;
  const openMap = async (rel, label) => {
    try { await API.post("/api/quarantaine/open", { rel }); msg.zet("goed", `${label} geopend in de Verkenner.`); }
    catch (e) { msg.zet("fout", e.message); }
  };
  const rijen = d.mappen.map((m) => el("tr", {},
    el("td", { "data-label": "Map" }, m.naam),
    el("td", { class: "getal", "data-label": "Bestanden" }, m.aantal.toLocaleString("nl-NL")),
    el("td", { class: "getal", "data-label": "Grootte" }, grootteNL(m.bytes)),
    el("td", { class: "datum", "data-label": "Oudste" }, m.oudste ? datumNL(m.oudste) : "—"),
    el("td", { class: "datum", "data-label": "Nieuwste" }, m.nieuwste ? datumNL(m.nieuwste) : "—"),
    el("td", { class: "actie", "data-label": "" }, el("button", { class: "knop stil", onclick: () => openMap(m.rel, m.naam) }, "Openen in Verkenner"))));
  vul(c,
    Kop("Quarantaine", "Alleen bekijken: hier staan weggegooide en dubbele bestanden. Zelf opruimen doe je in de Verkenner."),
    msg,
    el("div", { class: "getallen" },
      el("div", { class: "getal" }, el("strong", {}, d.totaal_bestanden.toLocaleString("nl-NL")), el("span", {}, "bestanden")),
      el("div", { class: "getal" }, el("strong", {}, grootteNL(d.totaal_bytes)), el("span", {}, "totale grootte"))),
    el("div", { class: "knoppen" },
      el("button", { class: "knop hoofd", disabled: !d.bestaat, onclick: () => openMap("", "Quarantainemap") }, "Quarantainemap openen in Verkenner")),
    d.mappen.length
      ? el("div", { class: "breed" }, el("table", { class: "quarantaine" },
          el("thead", {}, el("tr", {}, ["Map", "Bestanden", "Grootte", "Oudste", "Nieuwste", ""].map((h) => el("th", {}, h)))),
          el("tbody", {}, rijen)))
      : el("p", { class: "leeg" }, d.bestaat ? "De quarantaine is leeg." : "De quarantainemap bestaat nog niet."));
}

function openPaneel(c, naam) {
  c.dataset.token = "";
  const vang = (pr) => pr && pr.catch && pr.catch((e) => vul(c, el("div", { class: "melding fout" }, "Dit scherm kon niet laden: " + e.message + ". Draait app.py nog?")));
  return vang(_openPaneel(c, naam));
}
function _openPaneel(c, naam) {
  if (naam === "twijfel") return TwijfelPaneel(c);
  if (naam === "datumsLijst") return DatumsPaneel(c);
  if (naam === "trips") return TripsPaneel(c);
  if (naam === "logboek") return LogboekPaneel(c);
  if (naam === "quarantaine") return QuarantainePaneel(c);
  return ActieFlow(c, naam, naam === "datums" ? { naKlaar: (x) => x.replaceChildren(el("button", { class: "knop", onclick: () => DatumsPaneel(c) }, "Voorstellen en zelf kiezen bekijken")) } : {});
}

// ---------- 25 dec: nieuwe versie (alleen bij een geïnstalleerde app; de server kijkt hooguit één keer per dag) ----------
async function kijkNieuweVersie() {
  let v;
  try { v = await API.get("/api/versie"); } catch (e) { return; }
  if (!v.nieuw || document.getElementById("versiebalk")) return;
  try { if (localStorage.getItem("versie_later") === `${v.nieuw.versie}|${new Date().toDateString()}`) return; } catch (e) { /* geen opslag */ }
  const tekst = el("span", { role: "status" }, `Versie ${v.nieuw.versie} staat klaar (${v.nieuw.mb} MB).`);
  const nu = el("button", { class: "knop hoofd", type: "button", onclick: async () => {
    nu.disabled = later.disabled = true;
    try { await API.post("/api/versie/installeer"); } catch (e) { tekst.textContent = e.message; nu.disabled = later.disabled = false; return; }
    const volg = setInterval(async () => {
      try {
        const s = await API.get("/api/versie");
        if (s.fout) { clearInterval(volg); tekst.textContent = s.fout; nu.disabled = later.disabled = false; return; }
        tekst.textContent = s.deel < 100 ? `Downloaden: ${s.deel}%` : "Installeren. De app opent zo vanzelf opnieuw.";
      } catch (e) { clearInterval(volg); }                       // de app is dicht: de installer is bezig
    }, 700);
  } }, "Bijwerken");
  const later = el("button", { class: "knop", type: "button", onclick: () => {
    try { localStorage.setItem("versie_later", `${v.nieuw.versie}|${new Date().toDateString()}`); } catch (e) { /* geen opslag */ }
    balk.remove();
  } }, "Later");
  const balk = el("div", { id: "versiebalk", class: "versiebalk" }, tekst, nu, later);
  document.body.append(balk);
}
setTimeout(kijkNieuweVersie, 2500);
