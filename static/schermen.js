// Schermen van de LTC-app: Start, Nieuwe foto's, Naar telefoon, Bibliotheek, Trips en Onderhoud.
"use strict";
const main = document.getElementById("scherm");

// ---------- stappen per scherm ----------
const telefoonWerkt = () => lamp("telefoon").kleur === "groen";
const STAPLIJST = {
  importeren: [
    { id: "ophalen",  naam: "Ophalen",  telefoon: true, regel: () => "Van telefoon naar import" },
    { id: "sorteren", naam: "Sorteren", regel: () => lamp("import").aantal ? `${lamp("import").aantal} wachten` : "Import is leeg", werk: () => !!lamp("import").aantal },
    { id: "nakijken", naam: "Nakijken", regel: () => { const t = lamp("twijfel").aantal || 0, d = lamp("datums").aantal; return d == null ? `${t} twijfel` : `${t} twijfel · ${d} datums`; }, werk: () => !!(lamp("twijfel").aantal || lamp("datums").aantal) },
    { id: "klaar",    naam: "Klaar",    regel: () => (!lamp("import").aantal && !lamp("twijfel").aantal) ? "Alles in bibliotheek" : "Nog niet klaar" },
  ],
  exporteren: [
    { id: "bijwerken", naam: "Naar telefoon", telefoon: true, regel: () => "Telefoon gelijk maken" },
    { id: "backup",    naam: "Back-up", regel: () => `Laatste: ${lamp("backup").tekst || "nooit"}`, werk: () => ["rood", "oranje"].includes(lamp("backup").kleur) },
  ],
};
const SCHERM_VAN = { ophalen: "importeren", vernieuwen: "importeren", sorteren: "importeren", nakijken: "importeren", klaar: "importeren", twijfel: "importeren", datums: "importeren", bijwerken: "exporteren", backup: "exporteren" };
const TITELS = { importeren: ["Nieuwe foto's", "Ophalen, sorteren, nakijken en klaar."], exporteren: ["Naar telefoon", "Van je bibliotheek naar je telefoon en je back-up."] };

let huidig = null, openStapId = null, stopStappen = null, herteken = () => {};

// 17 dec: "Laatst opgehaald: ... · Laatst naar telefoon: ..." uit /api/synclog (één keer per scherm)
const kortDatum = (iso) => new Date(iso).toLocaleDateString("nl-NL", { day: "numeric", month: "short", year: "numeric" });
async function syncRegel(p, actief) {
  let d = {};
  try { d = await API.get("/api/synclog"); } catch (e) { /* regel blijft dan leeg */ }
  if (!actief()) return;
  const o = d.ophalen, n = d.naar_telefoon;
  p.textContent = `Laatst opgehaald: ${o ? `${kortDatum(o.wanneer)}, ${o.aantal} bestanden` : "nog nooit"} · Laatst naar telefoon: ${n ? kortDatum(n.wanneer) : "nog nooit"}`;
}

function StappenScherm(naam, kies) {
  const actief = claim(main);
  const lijst = el("ol", { class: "stappenbalk", style: `--n:${STAPLIJST[naam].length}` });
  const werk = el("section", { id: "werk" });
  const [titel, uitleg] = TITELS[naam];
  const knopVernieuwen = naam === "importeren" ? el("button", { class: "knop stil",
    title: "Wat je op je telefoon veranderde ook op de laptop",
    onclick: () => window.openStap("vernieuwen") }, "Vernieuwen") : null;
  const kop = Kop(titel, uitleg, lijst);
  if (knopVernieuwen) kop.prepend(el("div", { class: "kop-rij" }, kop.firstChild, knopVernieuwen));
  const synclog = el("p", { class: "synclog" });
  vul(main, kop, synclog, werk);
  syncRegel(synclog, actief);
  let vorige = "";
  const teken = () => {
    const telOk = telefoonWerkt();
    const regels = STAPLIJST[naam].map((st) => [st.id, st.regel(), st.werk ? st.werk() : false, st.telefoon && !telOk]);
    const sleutel = JSON.stringify([regels, openStapId, telOk]);
    if (sleutel === vorige) return;            // alleen tekenen als er iets veranderde: anders kan een klik wegvallen
    vorige = sleutel;
    if (knopVernieuwen) {
      knopVernieuwen.disabled = !telOk;
      knopVernieuwen.setAttribute("aria-pressed", openStapId === "vernieuwen" ? "true" : "false");
    }
    lijst.replaceChildren(...STAPLIJST[naam].map((st, i) => {
      const wacht = st.telefoon && !telOk;
      const tekst = wacht ? "wacht op telefoon" : st.regel();
      const cls = ["stap", st.werk && st.werk() ? "werk" : "", wacht ? "wacht" : "", st.id === openStapId ? "open" : ""].filter(Boolean).join(" ");
      return el("li", { class: cls, "data-stap": st.id },
        el("button", { class: "stapnaam", disabled: wacht, onclick: () => window.openStap(st.id) },
          el("span", { class: "halte", "aria-hidden": "true" }, i + 1),
          el("span", { class: "st-body" },
            el("span", { class: "st-naam" }, st.naam),
            el("span", { class: "regel", title: tekst }, tekst))));
    }));
  };
  if (stopStappen) stopStappen();
  stopStappen = opStatus(() => (huidig === naam ? teken() : (stopStappen && stopStappen())));
  herteken = teken;
  if (kies) openWerk(kies, werk); else vul(werk, el("p", { class: "leeg" }, "Kies hierboven een stap."));
  teken();
}

// ---------- 25 dec: welke datums vraag je aan in Snapchat? Staat er alleen als er snaps zonder plek of datum zijn. ----------
function snapDag(iso) { return new Date(iso + "T12:00").toLocaleDateString("nl-NL", { day: "numeric", month: "long", year: "numeric" }); }
function snapPeriode(p) { return p.van === p.tot ? snapDag(p.van) : `${snapDag(p.van)} t/m ${snapDag(p.tot)}`; }
function SnapDatums(waar) {
  const vak = el("section", { class: "snapvak", hidden: true, "aria-label": "Snapchat-datums" });
  let vorige = null, bezig = false;
  const laad = async () => {
    if (bezig) return;
    bezig = true;
    let d;
    try { d = await API.get("/api/snapdatums?waar=" + waar); } catch (e) { return; } finally { bezig = false; }
    vak.hidden = !d.aantal && !d.al_gedownload;
    if (vak.hidden) return;
    const n = (x, w) => `${x} ${x === 1 ? "snap" : "snaps"} ${w}`;
    const mist = [d.zonder_plek ? `${d.zonder_plek} zonder plek` : "", d.zonder_datum ? `${d.zonder_datum} zonder datum` : ""].filter(Boolean).join(", ");
    const naarLocaties = waar === "bibliotheek" && huidig !== "locaties"
      ? el("button", { class: "linkknop", type: "button", onclick: () => gaNaar("locaties") }, "Locaties aanvullen") : null;
    vul(vak,
      d.aantal ? [
        el("h3", {}, "Kies deze datums in Snapchat"),
        el("p", { class: "snapdatum" }, snapPeriode(d.totaal)),
        el("p", { class: "leeg" }, `${n(d.aantal, waar === "import" ? "net opgehaald" : "in je bibliotheek")}: ${mist}.`),
        d.perioden.length > 1 ? el("details", {}, el("summary", {}, `Of los aanvragen: ${d.perioden.length} kortere perioden`),
          el("ul", {}, d.perioden.map((p) => el("li", {}, `${snapPeriode(p)} (${p.n})`)))) : null,
        el("details", {}, el("summary", {}, "Hoe werkt dat?"), el("ol", {},
          el("li", {}, "Snapchat: Instellingen > Mijn gegevens (My Data). Zet Export your Memories en Export JSON Files aan."),
          el("li", {}, "Kies de datums hierboven en verstuur. Je krijgt een mail als het klaarstaat."),
          el("li", {}, "Zet de zip in de exportmap. ", el("button", { class: "linkknop", type: "button", onclick: () => API.post("/api/snapdatums/open").catch(() => {}) }, "Map openen")),
          el("li", {}, "Sorteer je import en draai daarna Onderhoud > Locaties aanvullen."))),
      ] : null,
      d.al_gedownload ? el("p", { class: "leeg" }, `${n(d.al_gedownload, d.al_gedownload === 1 ? "valt" : "vallen")} in een periode die je al hebt gedownload. `, naarLocaties) : null);
  };
  const stop = opStatus((s) => {                          // na een actie (ophalen, sorteren, locaties) opnieuw tellen
    if (vorige !== null && !vak.isConnected) return stop && stop();
    const t = s.taak || {}, nu = `${t.id}:${t.fase === "klaar"}`;
    if (nu !== vorige) { vorige = nu; laad(); }
  });
  return vak;
}

function openWerk(id, werk) {
  openStapId = id;
  if (id === "ophalen" || id === "sorteren") {
    const doel = el("div");
    werk.dataset.token = "";
    vul(werk, SnapDatums("import"), doel);
    return openPaneel(doel, id);
  }
  if (id === "klaar") {
    const allesKlaar = !lamp("import").aantal && !lamp("twijfel").aantal;
    werk.dataset.token = "";
    return vul(werk,
      SnapDatums("bibliotheek"), Kop("Klaar", allesKlaar ? "Alle nieuwe foto's zijn verwerkt en nagekeken." : "Er wachten nog foto's bij Ophalen, Sorteren of Nakijken."),
      el("p", { class: "leeg" }, allesKlaar ? "Je kunt je bibliotheek bekijken of bijwerken naar je telefoon." : "Werk eerst de openstaande stappen hierboven af."),
      el("div", { class: "knoppen" },
        el("button", { class: "knop hoofd", onclick: () => gaNaar("bibliotheek") }, "Naar bibliotheek"),
        el("button", { class: "knop", onclick: () => gaNaar("exporteren", "bijwerken") }, "Naar telefoon")));
  }
  if (id !== "nakijken" && id !== "twijfel" && id !== "datums") return openPaneel(werk, id);
  const doel = el("div");
  const knoppen = [["twijfel", "Twijfelgevallen"], ["datums", "Datums controleren"], ["datumsLijst", "Voorstellen en zelf kiezen"]].map(([n, t]) =>
    el("button", { class: "knop", "aria-pressed": "false", onclick: (e) => { knoppen.forEach((k) => k.setAttribute("aria-pressed", "false")); e.currentTarget.setAttribute("aria-pressed", "true"); openPaneel(doel, n); } }, t));
  werk.dataset.token = "";
  vul(werk, el("h2", {}, "Nakijken"), el("div", { class: "keuze knoppen" }, knoppen), doel);
  const start = id === "datums" ? 1 : id === "twijfel" ? 0 : lamp("twijfel").aantal ? 0 : (lamp("datums").aantal == null ? 1 : 2);
  knoppen[start].click();
}

// Vanuit een melding of kaart naar een stap springen (ook over schermen heen).
window.openStap = (id) => {
  const s = SCHERM_VAN[id] || "importeren";
  if (huidig !== s) { gaNaar(s, id); return; }
  openWerk(id, document.getElementById("werk"));
  herteken();
};

// ---------- Start ----------
async function StartScherm() {
  const actief = claim(main);
  const titelEl = el("h1", { class: "start-titel" }, "Even kijken wat er klaarstaat…");
  const kaart = el("p", { class: "telkaart geen" },
    el("i", { class: "telpunt", "aria-hidden": "true" }),
    el("span", {}, "Telefoon controleren… Even wachten."));
  const actieVak = el("section", { class: "start-acties", "aria-label": "Acties" });
  const laatstVak = el("section", { class: "laatst-bekeken", "aria-labelledby": "verder-kop", hidden: true });
  const kop = el("header", { class: "start-kop" }, titelEl, kaart);
  const inhoud = el("div", { class: "start-inhoud" }, kop, actieVak, laatstVak);
  vul(main, inhoud);

  const toonWachtBlok = (staat) => {
    const isGeen = staat === "geen" || !staat;
    vul(actieVak, el("div", { class: "start-leeg" },
      icoon(isGeen ? "kabel" : "tel", 36),
      el("p", {}, isGeen
        ? "Daarna zie je hier hoeveel foto's klaarstaan."
        : "Daarna zie je hier hoeveel foto's klaarstaan.")));
  };
  toonWachtBlok("geen");

  // "Laatst bekeken": 5 miniaturen van de laatst geopende map in Bibliotheek (eenmalig per schermbezoek).
  (async () => {
    let rel = null;
    try { rel = localStorage.getItem("ltc_bib_laatste"); } catch (e) { rel = null; }
    if (!rel) return;
    let m;
    try { m = await API.get("/api/bib/map?rel=" + encodeURIComponent(rel)); } catch (e) { return; }
    if (!actief() || huidig !== "start") return;
    const fotos = (m.dagen || []).flatMap((d) => d.items || []).slice(0, 5);
    if (!fotos.length) return;
    laatstVak.hidden = false;
    vul(laatstVak,
      el("div", { class: "laatst-kop" },
        el("h2", { id: "verder-kop" }, `Laatst bekeken: ${mapLabel(rel)}`),
        el("button", { class: "linkknop laatst-link", type: "button", onclick: () => gaNaar("bibliotheek", rel) }, "Map openen")),
      el("div", { class: "laatst-grid" }, fotos.map((f) =>
        el("button", { class: "laatst-foto", type: "button", "aria-label": f.naam, title: f.naam, onclick: () => gaNaar("bibliotheek", rel) },
          thumb(f.pad, f.naam)))));
  })();

  const actieKaart = (id, icoonNaam, getalTekst, label, uitleg, knopTekst, hoofd, onclick) =>
    el("div", { class: "kaart" + (id === "veranderd" ? " let" : ""), "data-kaart": id },
      icoon(icoonNaam, 34),
      el("div", { class: "kaart-titel" }, el("strong", {}, getalTekst), " ", label),
      el("div", { class: "kaart-uitleg" }, uitleg),
      el("div", { class: "kaart-ruimte", "aria-hidden": "true" }),
      el("button", { class: "knop" + (hoofd ? " hoofd" : ""), type: "button", onclick }, knopTekst));

  let vorige = "";
  const ververs = async () => {
    if (!actief() || huidig !== "start") return;
    let o;
    try { o = await API.get("/api/overzicht"); } catch (e) { return setTimeout(ververs, 3000); }
    if (!actief() || huidig !== "start") return;
    const t = o.telefoon, staat = t.staat;
    const sleutel = JSON.stringify([staat, t.model, t.melding, o.nieuw, o.naar_telefoon, o.telefoon_veranderd]);
    if (sleutel !== vorige) {
      vorige = sleutel;
      const statusTekst = {
        geen: "Gebruik de USB-kabel. De app ziet hem vanzelf.",
        toestaan: "Telefoon gevonden. Het gaat om de vraag over USB-foutopsporing.",
        verbonden: `${t.model || "Telefoon"} werkt en is verbonden`,
      }[staat] || (t.melding || "Steek de kabel opnieuw in.");
      kaart.className = "telkaart " + ({ geen: "geen", toestaan: "toestaan", verbonden: "verbonden" }[staat] || "fout");
      vul(kaart, el("i", { class: "telpunt", "aria-hidden": "true" }), el("span", {}, statusTekst));

      if (staat !== "verbonden") {
        titelEl.textContent = {
          geen: "Sluit je telefoon aan",
          toestaan: "Tik op Toestaan op je telefoon",
        }[staat] || "Telefoon reageert niet";
        toonWachtBlok(staat);
      } else {
        const tellen = o.nieuw == null || o.naar_telefoon == null;
        const nieuw = o.nieuw || 0, naar = o.naar_telefoon || 0, veranderd = o.telefoon_veranderd || 0;
        if (tellen) titelEl.textContent = "Even kijken wat er klaarstaat…";
        else if (nieuw > 0) titelEl.textContent = nieuw === 1 ? "Er staat 1 nieuwe foto klaar" : `Er staan ${nieuw} nieuwe foto's klaar`;
        else if (naar > 0) titelEl.textContent = naar === 1 ? "Er staat 1 foto klaar voor je telefoon" : `Er staan ${naar} foto's klaar voor je telefoon`;
        else if (veranderd > 0) titelEl.textContent = "Er is iets veranderd op je telefoon";
        else titelEl.textContent = "Alles staat goed";

        if (!tellen && nieuw === 0 && naar === 0 && veranderd === 0) {
          vul(actieVak, el("div", { class: "start-klaar" },
            icoon("klaar", 96),
            el("p", {}, "Geen nieuwe foto's om op te halen of bij te werken."),
            el("div", { class: "knoppen" },
              el("button", { class: "knop", type: "button", onclick: () => gaNaar("bibliotheek") }, "Bibliotheek"),
              el("button", { class: "knop", type: "button", onclick: () => gaNaar("exporteren", "bijwerken") }, "Naar telefoon"))));
        } else {
          const getal = (v) => (v == null ? "tellen…" : String(v));
          const hoofdNieuw = !tellen && nieuw > 0;
          const hoofdNaar = !tellen && !hoofdNieuw && naar > 0;
          const hoofdVer = !tellen && !hoofdNieuw && !hoofdNaar && veranderd > 0;
          vul(actieVak, el("div", { class: "kaarten" },
            actieKaart("nieuw", "nieuw", getal(o.nieuw), o.nieuw === 1 ? "foto ophalen" : "foto's ophalen",
              "Nieuw op je telefoon, nog niet op je laptop.", "Importeren", hoofdNieuw, () => gaNaar("importeren", "ophalen")),
            actieKaart("naar_telefoon", "tel", getal(o.naar_telefoon), "naar je telefoon",
              "Op je laptop veranderd of toegevoegd.", "Exporteren", hoofdNaar, () => gaNaar("exporteren", "bijwerken")),
            veranderd > 0
              ? actieKaart("veranderd", "wissel", String(veranderd), "op je telefoon veranderd",
                "Op je telefoon aangepast of weggegooid.", "Vernieuwen", hoofdVer, () => gaNaar("importeren", "vernieuwen"))
              : null));
        }
      }
    }
    setTimeout(ververs, o.bezig ? 1000 : 3000);
  };
  ververs();
}

function sleepSelectie(vak, opties) {
  // slepen = rechthoek (pas na 5 px, zodat een gewone klik een klik blijft).
  // 19 dec: rekent in de inhoud van het raster (niet het scherm), scrollt mee aan de rand, zodat een hele maand kan.
  vak.addEventListener("mousedown", (e) => {
    if (e.button !== 0 || !opties.actief() || e.target.closest(".dag")) return;
    const box = vak.getBoundingClientRect();
    if (e.clientX >= box.left + vak.clientWidth || e.clientY >= box.top + vak.clientHeight) return;
    e.preventDefault();
    const a = document.activeElement;                  // 19 dec: toetsen (Delete, Ctrl+A) horen nu bij het raster
    if (a && a.matches && a.matches("input, select, textarea")) a.blur();
    const sy = () => vak.scrollTop;
    const x0 = e.clientX, y0 = e.clientY + sy(), basis = (e.ctrlKey || e.metaKey) ? opties.basis() : new Set();
    let rh = null, vlag = 0, mx = e.clientX, my = e.clientY, rol = 0;
    const fotos = [...vak.querySelectorAll(".foto")];
    const tel = () => {
      const top = Math.min(y0, my + sy()), bod = Math.max(y0, my + sy()), l = Math.min(x0, mx), r = Math.max(x0, mx);
      const b = vak.getBoundingClientRect();
      Object.assign(rh.style, { left: l + "px", width: r - l + "px",
        top: Math.max(b.top, top - sy()) + "px", height: Math.max(0, Math.min(b.bottom, bod - sy()) - Math.max(b.top, top - sy())) + "px" });
      cancelAnimationFrame(vlag);
      vlag = requestAnimationFrame(() => {
        const nieuw = new Set(basis);
        for (const f of fotos) { const q = f.getBoundingClientRect(); const qt = q.top + sy(), qb = q.bottom + sy();
          if (q.right > l && q.left < r && qb > top && qt < bod) nieuw.add(f.dataset.pad); }
        opties.zet(nieuw);
      });
    };
    const randRol = () => {                            // muis bij de boven- of onderrand: meescrollen
      const b = vak.getBoundingClientRect();
      const v = my > b.bottom - 40 ? Math.min(40, my - (b.bottom - 40)) : my < b.top + 40 ? -Math.min(40, b.top + 40 - my) : 0;
      if (v) { vak.scrollTop += v; tel(); }
      rol = v ? requestAnimationFrame(randRol) : 0;
    };
    const beweeg = (ev) => {
      mx = ev.clientX; my = ev.clientY;
      if (!rh) { if (Math.abs(mx - x0) < 5 && Math.abs(my + sy() - y0) < 5) return; rh = el("div", { class: "sleeprechthoek" }); document.body.append(rh); }
      tel();
      if (!rol) randRol();
    };
    const opScroll = () => { if (rh) tel(); };          // ook scrollen met het wieltje tijdens het slepen
    const los = () => {
      document.removeEventListener("mousemove", beweeg); document.removeEventListener("mouseup", los);
      vak.removeEventListener("scroll", opScroll); cancelAnimationFrame(rol); rol = 0;
      if (rh) { rh.remove(); opties.na(); }
    };
    document.addEventListener("mousemove", beweeg); document.addEventListener("mouseup", los);
    vak.addEventListener("scroll", opScroll);
  });
}

function toonGroot(items, i) {
  // 19 dec: video's spelen af (zelfde adressen als de kijkstand); speelt het venster hem niet, dan eenmalig omzetten.
  let token = 0;
  const sluit = () => { token++; laag.remove(); document.removeEventListener("keydown", toets); };
  const bron = (p, nieuw) => "/api/kijk/bestand?pad=" + encodeURIComponent(p) + (nieuw ? "&v=" + Date.now() : "");
  const speler = (it) => {
    const doos = el("div", { class: "grootvideo" }), mijn = ++token;
    let kapot = false;
    const video = (nieuw) => {
      const v = el("video", { controls: true, autoplay: true, src: bron(it.pad, nieuw) });
      v.addEventListener("error", mislukt);
      v.addEventListener("loadedmetadata", () => { if (v.videoWidth === 0) mislukt(); });
      return v;
    };
    function mislukt() {
      if (kapot || mijn !== token) return; kapot = true;
      const regel = el("p", {}, "Deze video kan dit venster niet direct afspelen.");
      const knop = el("button", { class: "knop hoofd", type: "button" }, "Omzetten (eenmalig)");
      knop.addEventListener("click", async () => {
        knop.hidden = true; regel.textContent = "Omzetten…";
        try { await API.post("/api/kijk/omzetten", { pad: it.pad }); } catch (e) { regel.textContent = "Omzetten lukte niet."; knop.hidden = false; return; }
        const tik = async () => {
          if (mijn !== token) return;                      // ander bestand of gesloten: stoppen met kijken
          try {
            const st = (await API.get("/api/kijk/video?pad=" + encodeURIComponent(it.pad))).omzet || {};
            if (st.fase === "klaar") { kapot = false; doos.replaceChildren(video(true)); return; }
            if (st.fase === "fout") { regel.textContent = "Omzetten lukte niet."; knop.hidden = false; return; }
            regel.textContent = `Omzetten… ${st.procent || 0}%`;
          } catch (e) { /* volgende seconde opnieuw */ }
          setTimeout(tik, 1000);
        };
        setTimeout(tik, 1000);
      });
      doos.replaceChildren(el("div", { class: "grootfout" }, regel, knop));
    }
    doos.append(video(false));
    return doos;
  };
  const toon = () => {
    const it = items[i];
    const hulp = it.video ? "spatie afspelen/pauze · ←/→ bladeren · Esc sluiten" : "←/→ bladeren · Esc sluiten";
    vul(laag, el("div", {}, it.video ? speler(it) : el("img", { src: "/api/thumb?groot=1&pad=" + encodeURIComponent(it.pad), alt: it.naam }),
      el("p", {}, `${it.naam} · ${i + 1} van ${items.length} · ${hulp}`)));
  };
  const toets = (e) => {
    if (e.key === "Escape") sluit();
    else if (e.key === "ArrowRight" && i < items.length - 1) { e.preventDefault(); i++; toon(); }
    else if (e.key === "ArrowLeft" && i > 0) { e.preventDefault(); i--; toon(); }
    else if (e.key === " ") { const v = laag.querySelector("video"); if (v) { e.preventDefault(); v.paused ? v.play() : v.pause(); } }
  };
  const laag = el("div", { class: "groot", onclick: (e) => e.target === laag && sluit() });
  document.body.append(laag); document.addEventListener("keydown", toets); toon();
}

// ---------- Bibliotheek ----------
async function BibliotheekScherm(startMap) {
  const actief = claim(main);
  const zoek = el("input", { type: "search", placeholder: "Map zoeken", "aria-label": "Map zoeken" });
  const boomLijst = el("div", { class: "boom-lijst" });
  const naamKop = el("h1", { class: "bibnaam" }, "Kies links een map");
  const metaEl = el("div", { class: "bibmeta" });
  const knopTerug = el("button", { class: "knop stil icoonknop", type: "button", "aria-label": "Ongedaan maken", title: "Ongedaan maken (Ctrl+Z)",
    onclick: () => terug() }, icoon("ongedaan", 20));
  const knopDubbel = el("button", { class: "knop stil icoonknop", type: "button", "aria-label": "Dubbele foto's en video's zoeken", title: "Dubbele foto's en video's zoeken", onclick: () => gaNaar("dubbelen") }, icoon("kopie", 20));
  const knopHernoem = el("button", { class: "knop stil icoonknop", type: "button", "aria-label": "Map hernoemen", title: "Map hernoemen", disabled: true,
    onclick: () => openHernoem() }, icoon("potlood", 20));
  const knopSamen = el("button", { class: "knop stil icoonknop", type: "button", "aria-label": "Mappen samenvoegen", title: "Voeg deze map samen met een andere map", disabled: true,
    onclick: () => openSamen() }, icoon("wissel", 20));
  const knopMapWeg = el("button", { class: "knop stil icoonknop", type: "button", "aria-label": "Map weggooien", title: "Map weggooien (naar de quarantaine)", disabled: true,
    onclick: () => openMapWeg() }, icoon("weg", 20));
  const kopRij = el("header", { class: "bibkop" },
    el("div", { class: "bibtitel" }, naamKop, metaEl),
    el("div", { class: "bibkop-acties" }, knopTerug, knopDubbel, knopHernoem, knopSamen, knopMapWeg));
  const telling = el("strong", { class: "teller" }, "0 gekozen");
  const doel = el("select", { "aria-label": "Doelmap", disabled: true }, el("option", { value: "" }, "Verplaats naar…"));
  const knopVerplaats = el("button", { class: "knop hoofd", type: "button", "aria-label": "Verplaats", title: "Verplaats naar gekozen map", disabled: true,
    onclick: () => verplaatsen() }, icoon("openmap", 18), "Verplaats");
  const knopMeta = el("button", { class: "knop stil", type: "button", id: "bibmeta", "aria-label": "Gegevens", title: "Datum, tijd of plek van de selectie aanpassen", disabled: true,
    onclick: () => openMeta() }, icoon("potlood", 18), "Gegevens");
  const knopWeg = el("button", { class: "knop stil", type: "button", "aria-label": "Weggooien", title: "Weggooien (Delete)", disabled: true,
    onclick: () => weggooien() }, icoon("weg", 18), "Weggooien");
  const knopWis = el("button", { class: "knop stil icoonknop", type: "button", "aria-label": "Keuze wissen", title: "Keuze wissen (Esc)",
    onclick: () => { gekozen = new Set(); laatst = null; teken(); } }, icoon("sluit", 18));
  const balk = el("div", { class: "bibbalk", role: "toolbar", "aria-label": "Gekozen foto's", hidden: true },
    telling, doel, knopVerplaats, knopMeta, knopWeg, knopWis);
  const melding = Statusregel("een-regel");
  const leegVak = (tekst) => el("div", { class: "bibleeg" }, icoon("leeg", 88), el("p", {}, tekst));
  const vak = el("div", { class: "fotovak" }, leegVak("Kies links een map."));
  const dialoog = el("dialog", { class: "mapdialoog", onclick: (e) => { if (e.target === dialoog) dialoog.close(); } });
  const rechts = el("div", { class: "bib-rechts" }, kopRij, melding, vak, balk);
  const zij = el("aside", { class: "boom", "aria-label": "Mappen" },
    el("label", { class: "boom-zoek" }, icoon("zoek", 18), zoek),
    boomLijst);
  vul(main, el("div", { class: "bib" }, zij, rechts, dialoog));

  let boom = [], open = null, gekozen = new Set(), laatst = null, items = [], dagenNu = [], naSleep = false;
  const meld = (soort, tekst) => melding.zet(soort, tekst);
  const isBeschermd = (rel) => !rel || ["albums", "screenshots & app-afbeeldingen"].includes(rel.split("/")[0].toLowerCase());
  const isTripmap = (rel) => !!rel && FB.trips.some((t) => (t.map || "").replace(/\\/g, "/").replace(/^\/|\/$/g, "").toLowerCase() === rel.toLowerCase());
  const updateMapKnoppen = () => {
    const verboden = isBeschermd(open);
    const geenDoel = !boom.some((b) => !isBeschermd(b.rel) && b.rel !== open && !b.rel.startsWith((open || "") + "/"));
    knopHernoem.disabled = verboden;
    knopSamen.disabled = verboden || geenDoel;
    const reden = open && verboden ? "Albums en Screenshots & app-afbeeldingen kun je niet hernoemen of samenvoegen" : "";
    knopMapWeg.disabled = !open || verboden;
    knopHernoem.title = reden || "Map hernoemen";
    knopSamen.title = reden || (geenDoel ? "Geen andere map beschikbaar om mee samen te voegen" : "Voeg deze map samen met een andere map");
  };
  const laadBoom = async () => {
    boom = await API.get("/api/bib/boom");
    FB.mappen = await API.get("/api/mappen");
    FB.trips = await API.get("/api/trips");
    if (actief()) { tekenBoom(); updateMapKnoppen(); }
  };
  const tekenBoom = () => {
    const z = zoek.value.trim().toLowerCase();
    const gefilterd = boom.filter((b) => !z || b.rel.toLowerCase().includes(z) || mapLabel(b.rel).toLowerCase().includes(z));
    const perJaar = new Map(), overig = [];
    for (const b of gefilterd) {
      const m = b.rel.match(/^(\d{4})(?:\/|$)/);
      if (m) {
        if (!perJaar.has(m[1])) perJaar.set(m[1], []);
        perJaar.get(m[1]).push(b);
      } else overig.push(b);
    }
    const jaren = [...perJaar.keys()].sort().reverse();
    const maakKnop = (b, basisDiepte) => {
      const inspring = Math.max(0, b.rel.split("/").length - basisDiepte) * 12;
      return el("button", { class: b.rel === open ? "aan" : "", type: "button", title: b.rel, onclick: (e) => { if (e.detail < 2) openMap(b.rel); } },
        el("span", { class: "boom-label", style: inspring ? `padding-left:${inspring}px` : null }, mapLabel(b.rel)),
        el("small", {}, String(b.n)));
    };
    const knoppen = [
      ...jaren.flatMap((j) => [el("h2", { class: "boom-jaar" }, j), ...perJaar.get(j).map((b) => maakKnop(b, 2))]),
      ...(overig.length ? [el("h2", { class: "boom-jaar" }, "Overig"), ...overig.map((b) => maakKnop(b, 1))] : []),
    ];
    boomLijst.replaceChildren(...(knoppen.length ? knoppen : [el("p", { class: "leeg" }, "Geen mappen gevonden.")]));
  };
  zoek.addEventListener("input", tekenBoom);

  const zetTelling = () => {
    const aantal = gekozen.size;
    telling.textContent = `${aantal} gekozen`;
    balk.hidden = !open || aantal === 0;
    knopMeta.disabled = !aantal;
  };
  const teken = () => {
    vak.querySelectorAll(".foto").forEach((f) => {
      const aan = gekozen.has(f.dataset.pad);
      f.classList.toggle("gekozen", aan);
      f.setAttribute("aria-pressed", String(aan));
    });
    zetTelling();
  };
  const kies = (it, e) => {
    if (naSleep) { naSleep = false; return; }                  // de klik die uit het loslaten van een sleep komt
    const i = items.indexOf(it), ctrl = e.ctrlKey || e.metaKey;
    if (e.shiftKey && laatst != null) {
      const reeks = items.slice(Math.min(laatst, i), Math.max(laatst, i) + 1).map((x) => x.pad);
      gekozen = ctrl ? new Set([...gekozen, ...reeks]) : new Set(reeks);
    } else if (ctrl) { gekozen.has(it.pad) ? gekozen.delete(it.pad) : gekozen.add(it.pad); laatst = i; }
    else { gekozen = new Set([it.pad]); laatst = i; }
    teken();
  };
  const kiesDag = (d, e) => {
    const pads = d.items.map((x) => x.pad);
    const eerste = items.indexOf(d.items[0]), laatste = items.indexOf(d.items[d.items.length - 1]);
    if (e.shiftKey && laatst != null) {               // 19 dec: Shift+klik op een dag = alles t/m die dag (hele maand in 2 klikken)
      const reeks = items.slice(Math.min(laatst, eerste), Math.max(laatst, laatste) + 1).map((x) => x.pad);
      gekozen = (e.ctrlKey || e.metaKey) ? new Set([...gekozen, ...reeks]) : new Set(reeks);
    } else {
      gekozen = (e.ctrlKey || e.metaKey) ? new Set([...gekozen, ...pads]) : new Set(pads);
      laatst = eerste;
    }
    teken();
  };
  const dagNaam = (d) => d ? new Date(d + "T12:00").toLocaleDateString("nl-NL", { weekday: "short", day: "numeric", month: "long", year: "numeric" }) : "Zonder datum";
  const haalWeg = (pads) => {                          // 17 dec: weggegooid/verplaatst -> uit het raster, niets herladen
    const weg = new Set(pads);
    vak.querySelectorAll(".foto").forEach((f) => weg.has(f.dataset.pad) && f.remove());
    vak.querySelectorAll(".raster").forEach((r) => {
      const kop = r.previousElementSibling, n = r.querySelectorAll(".foto").length;
      if (!n) { kop.remove(); r.remove(); } else kop.textContent = kop.textContent.replace(/· \d+$/, `· ${n}`);
    });
    items = items.filter((x) => !weg.has(x.pad));
    dagenNu = dagenNu.map((d) => ({ ...d, items: d.items.filter((x) => !weg.has(x.pad)) })).filter((d) => d.items.length);
    gekozen = new Set(); laatst = null;
    metaEl.textContent = periodeTekst(dagenNu, items);
    if (!items.length) vak.replaceChildren(leegVak("Deze map is leeg."));
    teken();
    tekenMeta();
  };

  sleepSelectie(vak, {
    actief: () => items.length > 0,
    basis: () => new Set(gekozen),
    zet: (nieuw) => { gekozen = nieuw; teken(); },
    na: () => { laatst = null; naSleep = true; setTimeout(() => { naSleep = false; }, 0); },   // alleen deze ene klik
  });

  const tekenMap = (m) => {
    // 17 dec: selecteren als de Windows Verkenner; Delete = naar quarantaine, Ctrl+Z = terug.
    naamKop.textContent = mapLabel(m.rel); naamKop.title = m.rel;
    metaEl.textContent = periodeTekst(m.dagen, items);
    const eerder = doel.value;
    const opties = [...new Set([...FB.mappen, ...boom.map((b) => b.rel)])].filter((r) => r !== open);
    doel.replaceChildren(el("option", { value: "" }, "Verplaats naar…"), ...opties.map((r) => el("option", { value: r }, r)));
    if (opties.includes(eerder)) doel.value = eerder;
    doel.disabled = knopVerplaats.disabled = knopWeg.disabled = false;
    updateMapKnoppen();
    vak.replaceChildren(...(m.dagen.length ? m.dagen.flatMap((d) => [
      el("button", { class: "dag", type: "button", title: "Hele dag selecteren", onclick: (e) => kiesDag(d, e) }, `${dagNaam(d.dag)} · ${d.items.length}`),
      el("div", { class: "raster", "data-dag": d.dag || "zonder-datum" }, d.items.map((it) => el("button", {
        class: "foto", type: "button", "data-pad": it.pad, title: it.naam, "aria-label": it.naam, "aria-pressed": "false", draggable: "false",
        onclick: (e) => kies(it, e), ondblclick: () => toonGroot(items, items.indexOf(it)),
      },
        thumb(it.pad, it.naam),
        el("span", { class: "vink", "aria-hidden": "true" }))) )]) : [leegVak("Deze map is leeg.")]));
    zetTelling();
    tekenMeta();
  };
  // 30 dec: dezelfde icoontjes als in LTC Foto's: zit er een datum en een plek in het bestand zelf?
  const tekenMeta = async () => {
    const lijst = items;
    let zonder;
    if (!lijst.length) return;
    try { zonder = await zonderDatum(lijst); } catch (e) { return; }
    if (!actief() || lijst !== items) return;
    const per = new Map(lijst.map((it) => [it.pad, it]));
    for (const k of vak.querySelectorAll(".foto")) {
      const it = per.get(k.dataset.pad), ic = it && !k.querySelector(".kmeta") && metaIcoon(!zonder.has(it.pad), !!it.gps);
      if (ic) k.append(ic);
    }
  };
  const resetMap = () => {
    open = null; items = []; dagenNu = []; gekozen = new Set(); laatst = null;
    naamKop.textContent = "Kies links een map"; naamKop.title = "";
    metaEl.textContent = "";
    doel.disabled = knopVerplaats.disabled = knopWeg.disabled = true;
    updateMapKnoppen(); zetTelling();
    vak.replaceChildren(leegVak("Kies links een map."));
  };
  const schuiver = () => (getComputedStyle(vak).overflowY === "visible" ? main : vak);      // smal venster: het hele scherm schuift
  const mapWissel = VorigeMap();
  let openNr = 0, terugNaar = null;                      // map waar je net uit kwam: plek en selectie, tot hij getekend is
  const openMap = async (rel) => {
    const zelfde = open === rel, terug = mapWissel(open, rel, terugNaar ? terugNaar.plek : onthoudPlek(schuiver(), ".raster", ".foto"), gekozen);
    if (!zelfde) terugNaar = terug;
    open = rel; gekozen = new Set(terugNaar ? terugNaar.sel : []); laatst = null; items = []; dagenNu = []; tekenBoom(); updateMapKnoppen();
    try { localStorage.setItem("ltc_bib_laatste", rel); } catch (e) { /* opslag niet beschikbaar */ }
    naamKop.textContent = mapLabel(rel); naamKop.title = rel;
    metaEl.textContent = "";
    melding.zet();
    zetTelling();
    vak.replaceChildren(el("p", { class: "leeg" }, "Laden… (eerste keer kan even duren)"));
    const nr = ++openNr, m = await API.get("/api/bib/map?rel=" + encodeURIComponent(rel));
    if (!actief() || open !== rel || nr !== openNr) return;
    dagenNu = m.dagen || [];
    items = dagenNu.flatMap((d) => d.items);
    const plek = terugNaar && terugNaar.plek; terugNaar = null;
    if (gekozen.size) { const er = new Set(items.map((it) => it.pad)); gekozen = new Set([...gekozen].filter((p) => er.has(p))); }
    tekenMap(m);
    if (gekozen.size) teken();
    if (plek) plek();
  };
  const vernieuw = async (veranderd = []) => {      // 17 dec: na Ctrl+Z stil, zonder 'Laden…' en op dezelfde plek
    const rel = open;
    const m = await API.get("/api/bib/map?rel=" + encodeURIComponent(rel));
    if (!actief() || open !== rel) return;
    gekozen = new Set(); laatst = null; dagenNu = m.dagen || []; items = dagenNu.flatMap((d) => d.items);
    const plek = onthoudPlek(schuiver(), ".raster", ".foto", veranderd);
    tekenMap(m); plek();
  };
  const openHernoem = () => {
    if (!open || isBeschermd(open)) return;
    const invoer = el("input", { type: "text", value: open.split("/").pop(), "aria-label": "Nieuwe mapnaam", required: true });
    const fout = el("div", { class: "melding fout", hidden: true });
    const ok = el("button", { type: "submit", class: "knop hoofd" }, "Hernoemen");
    const ann = el("button", { type: "button", class: "knop stil", onclick: () => dialoog.close() }, "Annuleren");
    const vorm = el("form", { onsubmit: async (e) => {
      e.preventDefault(); fout.hidden = true; ok.disabled = true;
      try {
        const r = await API.post("/api/bib/hernoem", { map: open, nieuw: invoer.value });
        dialoog.close();
        await laadBoom();
        await openMap(r.naar);
        meld("goed", `${r.van} hernoemd naar ${r.naar} (${r.gedaan} bestanden). Ctrl+Z zet dit terug.`);
      } catch (err) { fout.textContent = err.message; fout.hidden = false; ok.disabled = false; }
    } },
      el("h3", {}, "Map hernoemen"),
      el("p", { class: "uitleg" }, `Huidige map: ${open}`),
      isTripmap(open) ? el("div", { class: "melding let" }, "Let op: dit is een tripmap. Wil je dat nieuwe foto's van deze trip er ook in komen? Verander dan ook de naam in het scherm Trips.") : null,
      el("label", { class: "veldlabel" }, "Nieuwe naam (alleen laatste mapdeel)", invoer),
      fout,
      el("div", { class: "knoppen" }, ok, ann));
    vul(dialoog, vorm);
    dialoog.showModal();
    invoer.focus(); invoer.select();
  };
  const openSamen = () => {
    if (!open || isBeschermd(open)) return;
    const doelen = boom.map((b) => b.rel).filter((r) => !isBeschermd(r) && r !== open && !r.startsWith(open + "/"));
    if (!doelen.length) return;
    const kiesDoel = el("select", { "aria-label": "Doelmap om mee samen te voegen" }, doelen.map((r) => el("option", { value: r }, r)));
    const fout = el("div", { class: "melding fout", hidden: true });
    const ok = el("button", { type: "submit", class: "knop hoofd" }, "Samenvoegen");
    const ann = el("button", { type: "button", class: "knop stil", onclick: () => dialoog.close() }, "Annuleren");
    const vorm = el("form", { onsubmit: async (e) => {
      e.preventDefault(); fout.hidden = true; ok.disabled = true;
      try {
        const r = await API.post("/api/bib/samenvoegen", { bron: open, doel: kiesDoel.value });
        dialoog.close();
        await laadBoom();
        await openMap(r.naar);
        meld("goed", `${r.gedaan} bestanden uit ${r.van} samengevoegd in ${r.naar}. Ctrl+Z zet dit terug.`);
      } catch (err) { fout.textContent = err.message; fout.hidden = false; ok.disabled = false; }
    } },
      el("h3", {}, "Mappen samenvoegen"),
      el("p", { class: "uitleg" }, `Alle foto's uit ${open} verhuizen naar de gekozen map. Dubbele bestandsnamen blijven allebei bestaan. Ctrl+Z zet alles terug.`),
      isTripmap(open) ? el("div", { class: "melding let" }, "Let op: dit is een tripmap. Pas de trip ook aan in het scherm Trips, anders maakt 'Trips bijwerken' voor nieuwe foto's weer een map met de oude naam.") : null,
      el("label", { class: "veldlabel" }, "Samenvoegen in map", kiesDoel),
      fout,
      el("div", { class: "knoppen" }, ok, ann));
    vul(dialoog, vorm);
    dialoog.showModal();
    kiesDoel.focus();
  };
  const openMapWeg = () => {                         // 19 dec: map weggooien, met bevestiging
    if (!open || isBeschermd(open)) return;
    const n = items.length, sub = boom.filter((b) => b.rel.startsWith(open + "/")).length;
    const fout = el("div", { class: "melding fout", hidden: true });
    const ok = el("button", { type: "submit", class: "knop hoofd" }, "Weggooien");
    const ann = el("button", { type: "button", class: "knop stil", onclick: () => dialoog.close() }, "Annuleren");
    const vorm = el("form", { onsubmit: async (e) => {
      e.preventDefault(); fout.hidden = true; ok.disabled = true;
      try {
        const r = await API.post("/api/bib/map/weggooien", { map: open });
        dialoog.close();
        resetMap(); await laadBoom();
        meld("goed", `Map ${r.map} weggegooid (${r.gedaan} bestanden naar de quarantaine). Ctrl+Z zet dit terug.`);
      } catch (err) { fout.textContent = err.message; fout.hidden = false; ok.disabled = false; }
    } },
      el("h3", {}, "Map weggooien"),
      el("p", { class: "uitleg" }, `${open}: ${n} bestanden${sub ? ` en ${sub} submap${sub > 1 ? "pen" : ""}` : ""} gaan naar de quarantaine. Ctrl+Z zet alles terug.`),
      isTripmap(open) ? el("div", { class: "melding let" }, "Let op: dit is een tripmap. Haal de trip ook weg in het scherm Trips, anders maakt 'Trips bijwerken' hem later opnieuw.") : null,
      fout,
      el("div", { class: "knoppen" }, ok, ann));
    vul(dialoog, vorm);
    dialoog.showModal();
    ok.focus();
  };
  const openMeta = () => {                           // 17 dec: datum/tijd/plek aanpassen. 31 dec: Opslaan doet proef en uitvoeren; alleen bij een waarschuwing eerst vragen
    if (!gekozen.size) return meld("fout", "Kies eerst foto's om aan te passen.");
    const pads = [...gekozen];
    const dlg = el("dialog", { class: "mapdialoog metapaneel", onclick: (e) => { if (e.target === dlg) dlg.close(); }, onclose: () => dlg.remove() });
    const datum = el("input", { type: "date", "aria-label": "Datum" });
    KalenderBij(datum);
    const tijd = el("input", { type: "time", "aria-label": "Tijd" });
    const plek = el("select", { "aria-label": "Plek overnemen van" }, el("option", { value: "" }, "— niet veranderen —"),
      ...items.filter((it) => it.gps).map((it) => el("option", { value: it.gps.join(",") }, it.tijd ? `${it.naam} · ${it.tijd}` : it.naam)));
    // 19 dec: plaats/land met suggesties en een hint bij een mogelijke tikfout
    const dlPlaats = el("datalist", { id: "dl-plaatsen" }), dlLand = el("datalist", { id: "dl-landen" });
    const plaats = el("input", { type: "text", "aria-label": "Plaats", list: "dl-plaatsen", autocomplete: "off" });
    const land = el("input", { type: "text", "aria-label": "Land", list: "dl-landen", autocomplete: "off" });
    const hintPlaats = el("small", { class: "metahint", hidden: true }), hintLand = el("small", { class: "metahint", hidden: true });
    const knop = (tekst, doe) => el("button", { type: "button", class: "linkknop", onclick: doe }, tekst);
    const zet = (veld, w) => { veld.value = w; veld.dispatchEvent(new Event("input")); };
    const toonHint = (h, delen, info) => { h.classList.toggle("info", !!info); h.replaceChildren(...delen); h.hidden = !delen.length; };
    let wacht = null, laatst = null;
    const controleer = () => { clearTimeout(wacht); wacht = setTimeout(async () => {
      const pv = plaats.value.trim(), lv = land.value.trim();
      try {
        const v = await API.get(`/api/bib/plaatsen/check?plaats=${encodeURIComponent(pv)}&land=${encodeURIComponent(lv)}`);
        if (pv !== plaats.value.trim() || lv !== land.value.trim()) return;      // intussen verder getypt
        laatst = v;
        if (v.land_onbekend) toonHint(hintLand, v.land_tip ? ["Bedoel je ", knop(v.land_tip, () => zet(land, v.land_tip)), "?"] : ["Dit land ken ik niet."]);
        else toonHint(hintLand, v.land && v.land !== lv ? ["Wordt: " + v.land] : [], true);
        if (v.plaats_tip) toonHint(hintPlaats, ["Bedoel je ", knop(v.plaats_tip, () => zet(plaats, v.plaats_tip)), "?"]);
        else if (v.ander_land) toonHint(hintPlaats, [`${v.plaats} ligt in ${v.plaats_land}. `, knop("Land aanpassen", () => zet(land, v.plaats_land))]);
        else toonHint(hintPlaats, v.plaats && (v.plaats !== pv || !lv) ? ["Wordt: " + v.plaats + (v.plaats_land ? ` (${v.plaats_land})` : "")] : [], true);
        if (pv.length >= 2) {
          const r = await API.get(`/api/bib/plaatsen/zoek?q=${encodeURIComponent(pv)}&land=${encodeURIComponent(v.land || "")}`);
          dlPlaats.replaceChildren(...r.map((x) => el("option", { value: x.naam, label: x.land || "eerder gebruikt" })));
        }
      } catch (e) { /* alleen hulp; niet erg als het mislukt */ }
    }, 200); };
    // bij verlaten van het veld: standaardnaam overnemen, en het land van de plaats als het land nog leeg is
    plaats.addEventListener("change", () => { const v = laatst; if (!v || v.ander_land || !v.plaats || !plaats.value.trim()) return;
      if (plaats.value.trim() !== v.plaats) zet(plaats, v.plaats);
      if (!land.value.trim() && v.plaats_land) zet(land, v.plaats_land); });
    land.addEventListener("change", () => { const v = laatst; if (v && v.land && land.value.trim() && land.value.trim() !== v.land) zet(land, v.land); });
    plaats.addEventListener("input", controleer);
    land.addEventListener("input", controleer);
    plek.addEventListener("change", async () => {           // plek gekozen: plaats en land uit de GPS invullen
      if (!plek.value) return;
      const [la, lo] = plek.value.split(",");
      try {
        const r = await API.get(`/api/bib/plaatsen/bij?lat=${la}&lon=${lo}`);
        for (const [k, v, w] of [["plaats", plaats, r.plaats], ["land", land, r.land]])
          if (w) { v.value = w; veranderd.add(k); }
        controleer();
      } catch (e) { /* zelf invullen kan altijd */ }
    });
    API.get("/api/bib/plaatsen").then((b) => {
      dlLand.replaceChildren(...b.landen.map((x) => el("option", { value: x }))); }).catch(() => {});
    const fout = el("div", { class: "melding fout", hidden: true });
    const uitkomst = el("div", { class: "metauitkomst" });
    const proefKnop = el("button", { type: "button", class: "knop stil" }, "Voorbeeld");
    const ok = el("button", { type: "button", class: "knop hoofd" }, "Opslaan");
    const ann = el("button", { type: "button", class: "knop stil", onclick: () => dlg.close() }, "Annuleren");
    let plan = false;
    const verouderd = () => { plan = false; ok.textContent = "Opslaan"; };
    // 19 dec: velden tonen wat er nu in zit; alleen wat je zelf verandert wordt meegestuurd
    const nu = el("p", { class: "uitleg metanu" }, "Nu: gegevens laden…");
    const veranderd = new Set(), was = {}; let zonderPlek = false;
    [["datum", datum], ["tijd", tijd], ["plek", plek], ["plaats", plaats], ["land", land]].forEach(([k, v]) =>
      v.addEventListener("input", () => { veranderd.add(k); verouderd(); }));
    const dmj = (d) => d.split("-").reverse().join("-");
    API.post("/api/bib/metadata/huidig", { paden: pads }).then((h) => {
      const vs = new Set(h.verschilt || []); zonderPlek = h.met_gps < h.aantal;
      if (h.datum && !veranderd.has("datum")) datum.value = was.datum = h.datum;
      if (h.tijd && !veranderd.has("tijd")) tijd.value = was.tijd = h.tijd;
      if (h.plaats && !veranderd.has("plaats")) plaats.value = was.plaats = h.plaats;
      if (h.land && !veranderd.has("land")) land.value = was.land = h.land;
      if (vs.has("plaats")) plaats.placeholder = "verschilt per foto";
      if (vs.has("land")) land.placeholder = "verschilt per foto";
      const delen = [h.datum ? dmj(h.datum) + (h.tijd ? " " + h.tijd : "") : (vs.has("datum") ? "verschillende datums" : "geen datum"),
        [h.plaats, h.land].filter(Boolean).join(", ") || (vs.has("plaats") || vs.has("land") ? "verschillende plaatsen" : "geen plaats"),
        h.aantal === 1 ? (h.met_gps ? "met locatie" : "zonder locatie") : `${h.met_gps} van ${h.aantal} met locatie`];
      nu.textContent = "Nu: " + delen.join(" · ");
    }).catch(() => { nu.textContent = "Nu: kon de huidige gegevens niet lezen."; });
    const mee = (k, v) => veranderd.has(k) && v.value !== (was[k] || "") ? v.value : "";
    const toonFout = (t) => { fout.textContent = t; fout.hidden = !t; };
    const proef = async () => {                          // geeft de waarschuwingen terug, of null als het niet kan
      toonFout(""); uitkomst.replaceChildren(); verouderd(); ok.disabled = proefKnop.disabled = true;
      let let_op = null;
      try {
        const [la, lo] = plek.value ? plek.value.split(",").map(Number) : [];
        const t = mee("tijd", tijd), d = mee("datum", datum) || (t ? datum.value : "");
        const ld = mee("land", land);                     // stond de plaats er al, maar nog geen punt op de kaart? Dan alsnog met Opslaan
        const pl = mee("plaats", plaats) || (!d && !plek.value && !ld && zonderPlek ? plaats.value.trim() : "");
        if (!d && !plek.value && !pl && !ld) throw new Error("Je hebt nog niets veranderd.");
        const r = await API.post("/api/bib/metadata/proef", { paden: pads, datum: d, tijd: t,
          plek: plek.value ? { lat: la, lon: lo } : null, plaats: pl, land: ld, land_nu: land.value });
        uitkomst.replaceChildren(el("table", { class: "metatabel" },
          el("thead", {}, el("tr", {}, el("th", {}, "Naam"), el("th", {}, "Nu"), el("th", {}, "Wordt"))),
          el("tbody", {}, r.items.map((x) => el("tr", {}, el("td", {}, x.naam), el("td", {}, x.oud || "—"), el("td", {}, x.nieuw || x.oud || "—"))))),
          el("p", { class: r.waarschuwingen && r.waarschuwingen.length ? "melding let" : "uitleg" }, r.melding));
        plan = true; let_op = r.waarschuwingen || [];
      } catch (e) { toonFout(e.message); }
      ok.disabled = proefKnop.disabled = false;
      return let_op;
    };
    proefKnop.onclick = proef;
    ok.onclick = async () => {
      if (!plan) {
        const let_op = await proef();
        if (!let_op) return;
        if (let_op.length) { ok.textContent = "Toch opslaan"; return; }
      }
      ok.disabled = proefKnop.disabled = true; toonFout("");
      try {
        const r = await API.post("/api/bib/metadata/uitvoeren", {});
        dlg.close();
        meld(r.fouten && r.fouten.length ? "let" : "goed", r.melding + (r.fouten && r.fouten.length ? " " + r.fouten.join("; ") : ""));
        await vernieuw(pads);
      } catch (e) { toonFout(e.message); verouderd(); ok.disabled = proefKnop.disabled = false; }
    };
    vul(dlg, el("h3", {}, "Gegevens aanpassen"),
      el("p", { class: "uitleg" }, `${pads.length} geselecteerd. Er gaat eerst een kopie naar de quarantaine; Ctrl+Z zet terug. Vul je een plaats in, dan komen foto's zonder locatie daar op de kaart.`),
      nu,
      el("label", { class: "veldlabel" }, "Datum", datum),
      el("label", { class: "veldlabel" }, "Tijd (niet veranderen = eigen tijd houden)", tijd),
      el("label", { class: "veldlabel" }, "Plek overnemen van", plek),
      el("label", { class: "veldlabel" }, "Plaats", plaats, hintPlaats),
      el("label", { class: "veldlabel" }, "Land", land, hintLand), dlPlaats, dlLand,
      fout, uitkomst, el("div", { class: "knoppen" }, ok, proefKnop, ann));
    main.appendChild(dlg);
    dlg.showModal();
    datum.focus();
  };
  const verplaatsen = async () => {
    if (!gekozen.size) return meld("fout", "Kies eerst foto's (klik, Ctrl+klik, Shift+klik of slepen).");
    if (!doel.value) return meld("fout", "Kies een map om naartoe te verplaatsen.");
    try { const pads = [...gekozen]; const r = await API.post("/api/bib/verplaats", { paden: pads, doel: doel.value }); haalWeg(pads); laadBoom(); meld("goed", `${r.gedaan} verplaatst naar ${doel.value}. Ctrl+Z zet ze terug.`); }
    catch (e) { meld("fout", e.message); }
  };
  const weggooien = async () => {
    if (!gekozen.size) return meld("fout", "Kies eerst foto's om weg te gooien.");
    try { const pads = [...gekozen]; const r = await API.post("/api/bib/weggooien", { paden: pads }); haalWeg(pads); laadBoom();
      meld("goed", `${r.gedaan} weggegooid (naar de quarantaine). Ctrl+Z zet ze terug.`); }
    catch (e) { meld("fout", e.message); }
  };
  const terug = async () => {
    try {
      const r = await ongedaanMaken();
      if (r.vraag) return meld("let", r.vraag);
      await laadBoom();
      if (open && r.teruggezet) {
        if (boom.some((b) => b.rel === open)) await vernieuw();
        else resetMap();
      }
      meld("goed", r.teruggezet ? `${r.teruggezet} teruggezet.` : "Niets om ongedaan te maken.");
    } catch (e) { meld("fout", e.message); }
  };
  const toetsen = (e) => {
    if (!actief()) return document.removeEventListener("keydown", toetsen);
    if (document.querySelector(".groot, dialog[open]") || e.target.closest("input, textarea")) return;   // 19 dec: een keuzemenu blokkeert Delete niet meer
    const ctrl = e.ctrlKey || e.metaKey;
    if (ctrl && e.key.toLowerCase() === "a" && open) { e.preventDefault(); gekozen = new Set(items.map((x) => x.pad)); teken(); }
    else if (ctrl && e.key.toLowerCase() === "z") { e.preventDefault(); terug(); }
    else if (e.key === "Delete" && gekozen.size) { e.preventDefault(); weggooien(); }
    else if (e.key === "Escape" && gekozen.size) { gekozen = new Set(); laatst = null; teken(); }
  };
  document.addEventListener("keydown", toetsen);
  const stop = bijTerugkomst(async () => {               // intussen iets veranderd in LTC Foto's
    if (!actief()) return stop();
    if (gekozen.size || document.querySelector(".groot, dialog[open]")) return false;   // je bent bezig: straks
    await laadBoom();
    if (open && boom.some((b) => b.rel === open)) await vernieuw(); else if (open) resetMap();
  });
  await laadBoom();
  if (actief() && startMap && boom.some((b) => b.rel === startMap)) await openMap(startMap);
}

// ---------- schermregister en navigatie (17 dec, zie static/UI-LEESMIJ.md) ----------
// Eén plek voor zijbalk, geldige hashes en scherm-aanroep; zonder `maak` opent `openPaneel(main, naam)`.
const SCHERMEN = {
  start:        { icoon: "start", label: "Start",               groep: "hoofd",     maak: () => StartScherm() },
  importeren:   { icoon: "nieuw", label: "Nieuwe foto's",       groep: "hoofd",     maak: (stap) => StappenScherm("importeren", stap) },
  bibliotheek:  { icoon: "bib", label: "Bibliotheek",         groep: "hoofd",     maak: (startMap) => BibliotheekScherm(startMap) },
  trips:        { icoon: "trips", label: "Trips",               groep: "hoofd" },
  exporteren:   { icoon: "tel", label: "Naar telefoon",       groep: "hoofd",     maak: (stap) => StappenScherm("exporteren", stap) },
  dubbelen:     { icoon: "kopie", label: "Dubbelen",            groep: "onderhoud", maak: () => DubbelenScherm() },
  datumherstel: { icoon: "datum", label: "Datums herstellen",   groep: "onderhoud" },
  locaties:     { icoon: "locatie", label: "Locaties aanvullen",  groep: "onderhoud", maak: () => { const doel = el("div"); vul(main, doel, SnapDatums("bibliotheek")); return openPaneel(doel, "locaties"); } },
  plat:         { icoon: "map", label: "Alles in jaarmappen", groep: "onderhoud" },
  dagmappen:    { icoon: "samen", label: "Dagmappen opheffen",  groep: "onderhoud" },
  quarantaine:  { icoon: "quar", label: "Quarantaine",         groep: "onderhoud" },
  logboek:      { icoon: "lijst", label: "Logboek",             groep: "onderhoud" },
};

const navGroep = { hoofd: document.getElementById("nav-hoofd"), onderhoud: document.getElementById("nav-onderhoud") };
for (const [naam, info] of Object.entries(SCHERMEN)) {
  navGroep[info.groep].append(el("button", { "data-scherm": naam, onclick: () => gaNaar(naam) }, icoon(info.icoon, 22), info.label));
}

function gaNaar(naam, stap) {
  const info = SCHERMEN[naam];
  if (!info) return gaNaar("start");
  huidig = naam;
  if (location.hash !== "#" + naam) history.replaceState(null, "", "#" + naam);
  document.querySelectorAll("[data-scherm]").forEach((b) => b.classList.toggle("aan", b.dataset.scherm === naam));
  if (info.groep === "onderhoud") document.getElementById("onderhoud").open = true;
  main.dataset.token = "";
  main.scrollTop = 0;
  openStapId = null;
  if (stopStappen) { stopStappen(); stopStappen = null; }
  Promise.resolve(info.maak ? info.maak(stap) : openPaneel(main, naam))
    .catch((e) => vul(main, el("div", { class: "melding fout" }, "Dit scherm kon niet laden: " + e.message)));
}
startPolling().then(() => {
  renderLampjes(document.getElementById("lampen"), document.getElementById("lampen-letop"));
  const hash = (location.hash || "").slice(1);
  gaNaar(SCHERMEN[hash] ? hash : "start");
});

// ---------- App herstarten (de bewaker start de app opnieuw; deze pagina wacht en laadt dan vers) ----------
document.getElementById("herstart").addEventListener("click", async (e) => {
  const b = e.currentTarget, lbl = b.querySelector("span") || b, tekst = lbl.textContent;
  const terug = (t) => { lbl.textContent = t; setTimeout(() => { lbl.textContent = tekst; b.disabled = false; }, 6000); };
  b.disabled = true; lbl.textContent = "Herstarten…";
  try { await API.post("/api/herstart"); } catch (err) { return terug("Kan niet: " + err.message); }
  const eind = Date.now() + 30000;
  await new Promise((r) => setTimeout(r, 1500));
  while (Date.now() < eind) {
    try { await API.get("/api/status"); return location.reload(); } catch (_) { await new Promise((r) => setTimeout(r, 700)); }
  }
  terug("Geen antwoord: start de app opnieuw met de start-bat");
});
