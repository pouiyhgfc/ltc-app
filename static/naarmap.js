// 30 dec: foto's vanuit LTC Foto's direct in een map zetten: via het venster (M), of slepen naar de mappenlijst.
const NaarMap = (() => {
  let h = null, trips = null;
  const MAX_LAATST = 4;
  const laatst = () => h.opslag.lees("laatste_mappen", []).filter((r) => h.boom().some((b) => b.rel === r));
  const onthoud = (rel) => h.opslag.schrijf("laatste_mappen", [rel, ...laatst().filter((r) => r !== rel)].slice(0, MAX_LAATST));
  const label = (rel) => (rel === "." ? "Hoofdmap" : rel.split("/").slice(1).join(" › ") || rel);

  const volgorde = (a, b) => {                            // nieuwste jaar en nieuwste map eerst, maar een map altijd boven zijn eigen submappen
    const p = a.split("/"), q = b.split("/");
    for (let i = 0; i < Math.max(p.length, q.length); i++) {
      if (p[i] === q[i]) continue;
      if (p[i] === undefined || q[i] === undefined) return p[i] === undefined ? -1 : 1;
      return (p[i] < q[i] ? 1 : -1) * (i < 2 ? 1 : -1);
    }
    return 0;
  };

  // Een tripmap houdt alleen foto's met een datum in die trip; anders zet 'Trips bijwerken' ze later terug.
  async function buitenTrip(rel, lijst) {
    try { trips = trips || await API.get("/api/trips"); } catch (e) { return 0; }
    const t = trips.find((x) => x.map === rel);
    return t ? lijst.filter((it) => it.dag && (it.dag < t.van || it.dag > t.tot)).length : 0;
  }

  async function zet(lijst, doel) {                      // doel: {rel} of {ouder, naam}
    await h.bezig(async () => {
      lijst = lijst.filter(h.inBeeld);                   // stond nog in de rij, maar is intussen al verplaatst
      const n = lijst.length, wat = n === 1 ? "1 bestand" : `${n} bestanden`;
      if (!n) return;
      const r = await API.post("/api/bib/verplaats", { paden: lijst.map((it) => it.pad), doel: doel.rel, nieuw: doel.naam ? doel : null });
      trips = null;
      if (!r.gedaan) return h.toast("Staat al in deze map.");
      await h.klaar(lijst.map((it) => it.pad), r.map);
      onthoud(r.map);
      const buiten = await buitenTrip(r.map, lijst);
      h.toast(`${wat} naar ${label(r.map)} · Ctrl+Z = terug` + (buiten ? `. Let op: ${buiten === n ? "de datum valt" : buiten + " vallen"} buiten deze trip, dus Trips bijwerken zet ${buiten === 1 ? "hem" : "ze"} later terug.` : ""), buiten ? 9000 : 0);
    });
  }

  function open(lijst) {
    if (!lijst.length || document.querySelector("dialog[open]")) return;
    const jaar = ((lijst[0].dag || "").slice(0, 4)) || String(new Date().getFullYear());
    const vanaf = new Set(lijst.map((it) => it.map || h.open())), hier = vanaf.size === 1 ? [...vanaf][0] : null;
    const dlg = el("dialog", { class: "kdialoog knaarmap", "aria-label": "Naar map", onclose: () => dlg.remove(), onclick: (e) => { if (e.target === dlg) dlg.close(); } });
    const zoek = el("input", { type: "text", placeholder: "Zoek een map of typ een nieuwe naam", "aria-label": "Zoek een map of typ een nieuwe naam", autocomplete: "off", spellcheck: "false" });
    const vak = el("div", { class: "kmapkeuze" });
    let aan = 0;
    const kies = (doel) => { dlg.close(); zet(lijst, doel); };
    const regel = (naam, sub, doel, teken = "map") => el("button", { type: "button", class: "kmapregel", onclick: () => kies(doel) },
      icoon(teken, 18), el("span", {}, naam), sub ? el("small", {}, sub) : null);
    const teken = () => {
      const q = zoek.value.trim(), woorden = q.toLowerCase().split(/\s+/).filter(Boolean);
      const alle = h.boom().filter((b) => b.rel !== hier && b.rel !== ".");
      const past = alle.filter((b) => woorden.every((w) => b.rel.toLowerCase().includes(w))).sort((a, b) => volgorde(a.rel, b.rel));
      const kort = q ? [] : laatst().filter((r) => r !== hier);
      const rij = (rel) => regel(label(rel), rel.includes("/") ? rel.split("/")[0] : "losse foto's", { rel });
      const nieuw = q && !alle.some((b) => b.rel.toLowerCase() === `${jaar}/${q}`.toLowerCase()) ? regel(`Nieuwe map “${q}”`, jaar, { ouder: jaar, naam: q }, "plus") : null;
      vul(vak, kort.length ? [el("h4", {}, "Laatst gebruikt"), ...kort.map(rij), el("h4", {}, "Alle mappen")] : null,
        ...past.filter((b) => !kort.includes(b.rel)).map((b) => rij(b.rel)), nieuw);
      aan = 0; wijs(0);
    };
    const regels = () => [...vak.querySelectorAll(".kmapregel")];
    const wijs = (n) => { const r = regels(); if (!r.length) return; aan = Math.max(0, Math.min(r.length - 1, n));
      r.forEach((k, i) => k.classList.toggle("aan", i === aan)); r[aan].scrollIntoView({ block: "nearest" }); };
    zoek.addEventListener("input", teken);
    dlg.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); wijs(aan + (e.key === "ArrowDown" ? 1 : -1)); }
      else if (e.key === "Enter" && e.target === zoek) { e.preventDefault(); const r = regels()[aan]; if (r) r.click(); }
    });
    dlg.append(el("h3", {}, lijst.length === 1 ? "Naar welke map?" : `${lijst.length} bestanden: naar welke map?`), zoek, vak,
      el("div", { class: "kdialoogknoppen" }, el("button", { class: "knop", type: "button", onclick: () => dlg.close() }, "Annuleren")));
    document.body.append(dlg); teken(); dlg.showModal(); zoek.focus();
  }

  function koppelSlepen(raster, mappen) {
    let mee = [];
    raster.addEventListener("dragstart", (e) => {
      const k = e.target.closest && e.target.closest(".kfoto");
      if (!k || !h.magSlepen()) { e.preventDefault(); return; }
      mee = h.bijSlepen(k.dataset.pad);
      e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", `${mee.length}`);
      const plaatje = el("div", { class: "ksleep" }, icoon("map", 18), mee.length === 1 ? "1 bestand" : `${mee.length} bestanden`);
      document.body.append(plaatje); e.dataTransfer.setDragImage(plaatje, 20, 20); setTimeout(() => plaatje.remove());
      document.body.classList.add("sleept-foto");
    });
    raster.addEventListener("dragend", () => { mee = []; document.body.classList.remove("sleept-foto"); mappen.querySelectorAll(".doel").forEach((k) => k.classList.remove("doel")); });
    const doel = (e) => mee.length && e.target.closest && e.target.closest(".kmap");
    mappen.addEventListener("dragover", (e) => {
      const k = doel(e);
      mappen.querySelectorAll(".doel").forEach((x) => { if (x !== k) x.classList.remove("doel"); });
      if (k) { e.preventDefault(); e.dataTransfer.dropEffect = "move"; k.classList.add("doel"); }
    });
    mappen.addEventListener("drop", (e) => { const k = doel(e); if (!k) return; e.preventDefault(); k.classList.remove("doel"); const l = mee; mee = []; zet(l, { rel: k.title }); });
  }

  return { init: (haken) => { h = haken; }, open, koppelSlepen };
})();
