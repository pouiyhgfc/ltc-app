// 23 dec: zoeken in de hele bibliotheek (LTC Foto's). Eén zoekbalk; daaronder hoe je opdracht begrepen is, met kruisjes.
// kijken.js geeft via Zoek.init door hoe het raster werkt; dit bestand tekent alleen de zoekbalk, snelkeuzes en resultaatkop.
"use strict";

const Zoek = (() => {
  const ICOON = { plaats: "locatie", locatie: "locatie", dag: "datum", jaar: "datum", maand: "datum", weekdag: "datum", periode: "datum",
    dagdeel: "datum", soort: "speel", app: "tel", toestel: "foto", map: "map", naam: "lijst", beeld: "beeld", getal: "lijst", tekst: "lijst" };
  const veld = document.getElementById("zoek"), paneel = document.getElementById("zoekpaneel"), wis = document.getElementById("zoekwis");
  let api = null, actief = false, stand = null, ruim = false, beurt = 0, typTimer = 0, bezigTimer = 0, volgorde = "best";

  const aantalTekst = (n) => n.toLocaleString("nl-NL");
  const chip = (attrs, ...kinderen) => el("button", { class: "kchip", type: "button", ...attrs }, ...kinderen);

  // ---------- opdracht uitvoeren ----------
  async function haal(naTonen) {
    const q = veld.value, mijn = ++beurt;
    clearTimeout(bezigTimer);
    let r;
    try {
      r = await API.get("/api/zoek?q=" + encodeURIComponent(q) + (ruim ? "&ruim=1" : "") + "&volgorde=" + volgorde);
    } catch (e) { if (mijn === beurt) api.toast(e.message || "Zoeken lukte niet."); return; }
    if (mijn !== beurt || !actief) return;                         // er is intussen verder getypt of een map geopend
    stand = r;
    api.toonResultaat(r, `zoek:${q}|${ruim}|${volgorde}`);
    if (naTonen) naTonen();
    if (r.bezig) bezigTimer = setTimeout(() => { if (actief && !api.isGroot()) haal(); }, 3000);
  }

  function start() {
    wis.hidden = !veld.value;
    toonPaneel(!veld.value.trim() && document.activeElement === veld);
    clearTimeout(typTimer);
    if (!veld.value.trim()) { if (actief) sluit(true); return; }
    if (!actief) { actief = true; ruim = false; volgorde = "best"; api.begint(); }
    typTimer = setTimeout(() => haal(), 280);
  }

  function zet(tekst) {
    veld.value = tekst; ruim = false;
    start();
    veld.focus();
  }

  function sluit(terug) {                                           // terug = de map van voor het zoeken weer openen
    clearTimeout(typTimer); clearTimeout(bezigTimer);
    beurt++; stand = null; ruim = false;
    const was = actief;
    actief = false; veld.value = ""; wis.hidden = true;
    if (was && terug) api.terug();
  }

  function onthoud() {
    const q = veld.value.trim();
    if (!actief || q.length < 2 || !stand || !stand.aantal) return;
    const oud = api.opslag.lees("zoek_recent", []);
    api.opslag.schrijf("zoek_recent", [q, ...(Array.isArray(oud) ? oud : []).filter((x) => x.toLowerCase() !== q.toLowerCase())].slice(0, 6));
  }

  const knip = (van, tot, nieuw = "") => (stand.q.slice(0, van) + nieuw + stand.q.slice(tot)).replace(/\s+/g, " ").trim();

  // ---------- resultaatkop ----------
  function kop(aantal) {
    if (!stand) return [];
    const t = stand.termen.map((x) => chip({ class: "kchip aan" + (x.niet ? " niet" : ""), "data-soort": x.soort, title: "Weghalen",
      "aria-label": `${x.niet ? "Niet: " : ""}${x.label} weghalen`, onclick: () => zet(knip(x.van, x.tot)) },
    icoon(x.soort === "soort" && x.label.startsWith("foto") ? "beeld" : ICOON[x.soort] || "zoek", 16), (x.niet ? "Niet: " : "") + x.label, icoon("sluit", 14)));
    const onbekend = stand.rest.map((x) => chip({ class: "kchip onbekend", title: "Weghalen", "aria-label": `${x.woord} weghalen`,
      onclick: () => zet(knip(x.van, x.tot)) }, x.woord, icoon("sluit", 14)));
    const regels = [];
    const alt = stand.termen.flatMap((x) => x.alt);
    if (alt.length) regels.push(el("p", { class: "kzoekregel" }, "Of bedoel je ", alt.flatMap((a, i) => [i ? ", " : "", link(a.tekst, () => zet(knip(a.van, a.tot, a.tekst)))]), "?"));
    for (const x of stand.rest) {
      if (x.tel) { regels.push(el("p", { class: "kzoekregel" }, "Tellen lukt niet betrouwbaar, dus het aantal telt niet mee.")); continue; }
      if (x.getal) {
        regels.push(el("p", { class: "kzoekregel" }, `‘${x.woord}’ staat niet in een bestandsnaam${stand.ziet ? " of in tekst op een foto" : ""}.`,
          x.tip ? [" Zoek je de dag, typ dan ", link(x.tip, () => zet(knip(x.van, x.tot, x.tip))), "."] : ""));
        continue;
      }
      regels.push(el("p", { class: "kzoekregel" }, x.plaats ? `Je hebt geen foto's met een locatie in ${x.woord}.` : `‘${x.woord}’ ${stand.ziet ? "vind ik nergens, ook niet op de foto's zelf." : "vind ik niet bij plaats, datum, map of naam."}`,
        x.tip ? [" Bedoel je ", link(x.tip, () => zet(knip(x.van, x.tot, x.tip))), "?"] : ""));
    }
    if (stand.ruim) {
      regels.push(el("p", { class: "kzoekregel", id: "zoekruim" },
        ruim ? `${aantalTekst(stand.ruim)} zonder locatie ${stand.ruim === 1 ? "staat" : "staan"} er ook bij (stippellijn): gemaakt of ontvangen op dezelfde dagen. `
          : `Nog ${aantalTekst(stand.ruim)} zonder locatie, van dezelfde dagen. `,
        link(ruim ? "Verbergen" : "Ook tonen", () => { ruim = !ruim; haal(); })));
    }
    if (stand.bezig) regels.push(el("p", { class: "kzoekregel", id: "zoekbezig" }, `Je foto's worden nog ingelezen: ${Math.floor(100 * stand.bezig.klaar / stand.bezig.totaal)}%.`));
    if (stand.beeld && (stand.best || stand.rest.length)) regels.push(beeldRegel(stand.beeld));
    return [el("div", { class: "kchips", id: "zoektermen" }, t, onbekend), ...regels,
      aantal ? null : el("div", { class: "kleegstaat" }, icoon("zoek", 48), el("p", {}, stand.bezig ? "Nog niets gevonden." : "Niets gevonden. Haal een woord weg of probeer iets anders."))];
  }

  // 23 dec: hoe ver is het bekijken van de foto's, met pauze
  function beeldRegel(b) {
    const doel = b.fase === "tekst" ? "Tekst op je foto's lezen" : "Je foto's bekijken";
    const p = el("p", { class: "kzoekregel", id: "zoekbeeld" }, `${doel}: ${aantalTekst(b.klaar)} van ${aantalTekst(b.totaal)}`,
      b.pauze ? " (gepauzeerd). " : b.accu ? " (wacht tot de laptop aan de lader zit). " : ". ",
      link(b.pauze ? "Verder" : "Pauze", async () => {
        const r = await API.post("/api/zoek/pauze", { aan: !b.pauze });
        if (r.beeld) p.replaceWith(beeldRegel(r.beeld));
      }));
    return p;
  }

  function andereVolgorde() {
    const rij = stand && stand.best ? ["best", "nieuw", "oud"] : ["nieuw", "oud"];
    const nu = rij.includes(volgorde) ? volgorde : "nieuw";
    volgorde = rij[(rij.indexOf(nu) + 1) % rij.length];
    haal();
  }

  const link = (tekst, doe) => el("button", { class: "klink", type: "button", onclick: doe }, tekst);

  // ---------- snelkeuzes (leeg zoekveld) ----------
  async function toonPaneel(aan) {
    paneel.hidden = !aan;
    veld.setAttribute("aria-expanded", String(!!aan));
    if (!aan) return;
    let b;
    try { b = await API.get("/api/zoek/begin"); } catch (e) { paneel.hidden = true; return; }
    if (paneel.hidden) return;
    const rij = (titel, waarden, icoonNaam) => waarden.length ? el("section", {}, el("h2", {}, titel),
      el("div", { class: "kchips" }, waarden.map(([w, n]) => chip({ onclick: () => zet(w + " ") }, icoonNaam ? icoon(icoonNaam, 16) : null, w,
        n === undefined ? null : el("span", { class: "n" }, aantalTekst(n)))))) : null;
    const recent = api.opslag.lees("zoek_recent", []);
    const landen = b.landen.slice(0, 8), al = new Set(landen.map((x) => x[0].toLowerCase()));
    vul(paneel,
      el("p", { class: "kzoekregel" }, "Combineer gerust: ", b.ziet ? link("strand japan", () => zet("strand japan ")) : link("japan video", () => zet("japan video ")), ", ", link("vorige maand", () => zet("vorige maand ")), " of ",
        link("taiwan zonder whatsapp", () => zet("taiwan zonder whatsapp ")), "."),
      rij("Laatst gezocht", (Array.isArray(recent) ? recent : []).map((x) => [x]), "zoek"),
      rij("Landen", landen), rij("Plaatsen", b.plaatsen.filter((x) => !al.has(x[0].toLowerCase())).slice(0, 12)),
      rij("Jaren", b.jaren), rij("Soort", [...b.soorten.filter((x) => x[1]), ["zonder locatie", b.zonder_locatie]].filter((x) => x[1])),
      rij("Toestel", b.toestellen.slice(0, 5)),
      b.beeld ? beeldRegel(b.beeld) : null,
      b.bezig ? el("p", { class: "kzoekregel" }, `Je foto's worden nog ingelezen: ${Math.floor(100 * b.bezig.klaar / b.bezig.totaal)}%.`) : null);
  }

  // ---------- koppelingen ----------
  veld.addEventListener("input", start);
  veld.addEventListener("focus", () => toonPaneel(!veld.value.trim()));
  veld.addEventListener("blur", () => { paneel.hidden = true; veld.setAttribute("aria-expanded", "false"); });
  paneel.addEventListener("pointerdown", (e) => { if (e.target.closest("button")) e.preventDefault(); });   // klik houdt het veld actief
  wis.addEventListener("click", () => { sluit(true); veld.focus(); });
  veld.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { e.preventDefault(); if (veld.value) sluit(true); else veld.blur(); }
    else if (e.key === "Enter") { e.preventDefault(); if (veld.value.trim()) { clearTimeout(typTimer); haal(onthoud); } }
    else if (e.key === "ArrowDown") { const f = document.querySelector("#raster .kfoto"); if (f) { e.preventDefault(); f.focus(); } }
  });

  return {
    init(a) { api = a; },
    get actief() { return actief; },
    focus() { veld.focus(); veld.select(); },
    andereVolgorde,
    get volgordeTekst() { return volgorde === "oud" ? "Oudste eerst" : volgorde === "best" && stand && stand.best ? "Beste eerst" : "Nieuwste eerst"; },
    herlaad: haal, sluit, kop, onthoud,
  };
})();
