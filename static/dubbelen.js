// 30 dec: scherm Dubbele foto's. Zoeken leest alleen; weggooien gaat naar de quarantaine en van elke foto blijft er altijd één.
async function DubbelenScherm() {
  const actief = claim(main);
  const PER = 40;
  let groepen = [], weg = new Set(), getoond = PER, eerder = false;
  const msg = Statusregel("een-regel");
  const balk = el("div", { class: "balk" }, el("div")), vgTekst = el("div", { class: "uitleg" });
  const vg = el("div", { class: "voortgang", hidden: true }, balk, vgTekst);
  const lijst = el("div", { class: "dub-lijst" }), telt = el("span", { class: "teller" });
  const knop = (tekst, doe, cls = "") => el("button", { class: "knop " + cls, type: "button", onclick: doe }, tekst);
  const zoekKnop = knop("Zoeken", () => zoek(), "hoofd");
  const aan = knop("Alles aan", () => { weg = new Set(groepen.flatMap(mindere)); teken(); }), uit = knop("Alles uit", () => { weg = new Set(); teken(); }, "stil");
  const doen = knop("Naar quarantaine", () => gooiWeg(), "hoofd");
  const acties = el("div", { class: "zone-werkbalk dub-balk", hidden: true }, telt, aan, uit, doen);

  // 'Alles aan': alles behalve de beste. Heeft die geen plek, dan blijft een versie met plek ook staan; en een album blijft met rust.
  const mindere = (g) => g.items.some((x) => x.map.split("/")[0].toLowerCase() === "albums") ? [] : g.items.slice(1).filter((x) => x.weg || !x.gps || g.items[0].gps).map((x) => x.pad);
  const wissel = (g, pad) => {
    if (weg.has(pad)) weg.delete(pad); else weg.add(pad);
    if (g.items.every((x) => weg.has(x.pad))) weg.delete((g.items.find((x) => x.pad !== pad) || g.items[0]).pad);      // er blijft er altijd één
    teken();
  };

  function groot(g, i) {
    const d = el("dialog", { class: "mapdialoog dub-groot", onclick: () => d.close(), onclose: () => d.remove() },
      el("div", {}, g.items.map((x) => el("figure", {}, el("img", { src: "/api/thumb?groot=1&pad=" + encodeURIComponent(x.pad), alt: x.naam }), el("figcaption", {}, feiten(x))))));
    main.append(d); d.showModal();
  }
  const feiten = (x) => [x.map, x.b ? `${x.b} × ${x.h}` : null, grootteNL(x.grootte)].filter(Boolean).join(" · ");

  function kaart(g) {
    return el("section", { class: "dub-groep" },
      el("h3", {}, g.precies ? (g.items[0].video ? "Precies dezelfde video" : "Precies hetzelfde") : "Lijkt hetzelfde"),
      el("div", { class: "dub-rij" }, g.items.map((x, i) => el("div", { class: "dub-foto" + (weg.has(x.pad) ? " weg" : "") },
        el("button", { class: "dub-beeld", type: "button", title: "Groot naast elkaar bekijken", onclick: () => groot(g, i) }, thumb(x.pad, x.naam)),
        el("label", {}, el("input", { type: "checkbox", checked: weg.has(x.pad), onchange: () => wissel(g, x.pad) }), weg.has(x.pad) ? "Gaat weg" : "Blijft"),
        el("strong", { title: x.naam }, x.naam), el("small", {}, feiten(x)),
        el("small", {}, [x.datum ? datumNL(x.datum.slice(0, 10)) + " " + x.datum.slice(11) : "geen datum", x.gps ? "met plek" : "zonder plek"].join(" · "))))));
  }

  function teken() {
    if (!actief()) return;
    const y = main.scrollTop, bytes = groepen.flatMap((g) => g.items).filter((x) => weg.has(x.pad)).reduce((n, x) => n + x.grootte, 0);
    acties.hidden = !groepen.length;
    telt.textContent = weg.size ? `${weg.size} gekozen · ${grootteNL(bytes)}` : "Niets gekozen";
    doen.disabled = !weg.size; doen.textContent = weg.size ? `${weg.size} naar quarantaine` : "Naar quarantaine";
    const meer = groepen.length - getoond;
    vul(lijst, ...groepen.slice(0, getoond).map(kaart), meer > 0 ? knop(`Nog ${meer} tonen`, () => { getoond += PER; teken(); }) : null);
    main.scrollTop = y;
  }

  async function haal() {
    const d = await API.get("/api/dubbelen");
    if (!actief()) return;
    const s = d.stand, bezig = s.fase === "bezig";
    vg.hidden = !bezig; zoekKnop.disabled = bezig;
    zoekKnop.textContent = bezig ? "Bezig met zoeken…" : s.fase === "leeg" ? "Zoeken" : "Opnieuw zoeken";
    zoekKnop.classList.toggle("hoofd", s.fase === "leeg");
    if (bezig) {
      eerder = true;
      balk.firstChild.style.width = (s.totaal ? Math.round(100 * s.n / s.totaal) : 0) + "%";
      vgTekst.textContent = s.totaal && s.n < s.totaal ? `${s.n.toLocaleString("nl-NL")} van ${s.totaal.toLocaleString("nl-NL")} foto's bekeken` : "Foto's en video's vergelijken…";
      return setTimeout(haal, 700);
    }
    if (s.fase === "fout") return msg.zet("fout", "Zoeken lukte niet: " + s.fout);
    groepen = d.groepen;
    weg = new Set(groepen.flatMap((g) => g.items.filter((x) => x.weg).map((x) => x.pad)));
    if (s.fase === "klaar") {
      const p = groepen.filter((g) => g.precies).length;
      if (!msg.vast) msg.zet("info", groepen.length ? `${groepen.length} keer dubbel gevonden. ${p ? `De precieze kopieën (${p}) staan al aangevinkt.` : "Kies zelf wat weg mag."}` : "Geen dubbele foto's of video's gevonden.");
      msg.vast = false;
    }
    teken();
  }
  async function zoek() {
    msg.zet(); getoond = PER; groepen = []; teken();
    try { await API.post("/api/dubbelen/zoek", {}); await haal(); } catch (e) { msg.zet("fout", e.message); }
  }
  async function gooiWeg() {
    doen.disabled = true;
    try {
      const r = await API.post("/api/dubbelen/weg", { paden: [...weg] });
      msg.zet("goed", `${r.gedaan} naar de quarantaine.`, knop("Terugzetten", () => terug())); msg.vast = true;
      await haal();
    } catch (e) { msg.zet("fout", e.message); doen.disabled = false; }
  }
  async function terug() {
    try { const r = await ongedaanMaken(); msg.zet(r.vraag ? "let" : "goed", r.vraag ? r.vraag.replace("Druk nog een keer op Ctrl+Z", "Klik nog een keer op Terugzetten") : `${r.teruggezet} teruggezet.`,
      r.vraag ? knop("Terugzetten", () => terug()) : null); msg.vast = true; if (!r.vraag) await haal(); }
    catch (e) { msg.zet("fout", e.message); }
  }

  vul(main, Kop("Dubbele foto's en video's", "Zoekt in je hele bibliotheek. Jij kiest wat weg mag; dat gaat naar de quarantaine en er blijft er altijd één staan."),
    el("div", { class: "knoppen" }, zoekKnop), msg, vg, acties, lijst);
  await haal();
}
