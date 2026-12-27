// Auto op veel foto's (27 dec): eerst een proef met voor en na, dan pas opslaan op de achtergrond, en in één keer terug.
"use strict";

window.AutoGroep = (() => {
  const NAMEN = { belichting: "licht", contrast: "contrast", schaduwen: "schaduw", lichte_delen: "lichte delen", warmte: "warmte" };
  const MAAT = 520;
  let api = null, scherm = null, ronde = 0, werk = new Map(), standTimer = 0, verborgenId = null;

  const n = (aantal, een, meer) => `${aantal} ${aantal === 1 ? een : meer}`;
  const fotos = (a) => n(a, "foto", "foto's");
  const gb = (b) => (b >= 1e9 ? `${(b / 1e9).toFixed(1).replace(".", ",")} GB` : `${Math.max(1, Math.round(b / 1e6))} MB`);
  const uitleg = (r) => Object.entries(NAMEN).filter(([k]) => r[k])
    .map(([k, w]) => `${w} ${r[k] > 0 ? "+" : "−"}${Math.abs(r[k]).toFixed(2).replace(".", ",")}`).join(" · ");
  const bron = (pad) => "/api/kijk/bewerk/bron?pad=" + encodeURIComponent(pad);

  async function laad(pad) {
    const img = new Image();
    img.src = bron(pad);
    await img.decode();
    return img;
  }

  function klein(img, maat) {
    const s = Math.min(1, maat / Math.max(img.naturalWidth, img.naturalHeight)), c = document.createElement("canvas");
    c.width = Math.max(1, Math.round(img.naturalWidth * s));
    c.height = Math.max(1, Math.round(img.naturalHeight * s));
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    return c;
  }

  // ---------- proef ----------
  async function open(items, titel) {
    if (scherm || !items.length) return;
    const nr = ++ronde;
    werk = new Map();
    const teller = el("p", { class: "kautostand", role: "status" }, "Foto's worden bekeken…");
    const ruimte = el("p", { class: "kautoruimte" });
    const vorige = el("p", { class: "kautoruimte" });
    const lijst = el("div", { class: "kautolijst" });
    const doen = el("button", { class: "knop hoofd", type: "button", id: "autodoen", disabled: true, onclick: () => voerUit(doen, teller) }, "Uitvoeren");
    const alles = el("button", { class: "knop", type: "button", id: "autoalles", disabled: true, onclick: () => {
      const aan = ![...werk.values()].every((w) => w.vink.checked);
      for (const w of werk.values()) w.vink.checked = aan;
      telBij();
    } }, "Alles uit");
    const telBij = () => {
      const aan = [...werk.values()].filter((w) => w.vink.checked);
      doen.disabled = !aan.length;
      doen.textContent = aan.length ? `Uitvoeren (${aan.length})` : "Uitvoeren";
      alles.disabled = !werk.size;
      alles.textContent = werk.size && aan.length === werk.size ? "Alles uit" : "Alles aan";
      ruimte.textContent = aan.length ? `De originelen blijven bewaard in de quarantaine (ongeveer ${gb(aan.reduce((s, w) => s + w.bytes, 0))}).` : "";
    };
    const dlg = el("dialog", { class: "kautoscherm", id: "autoscherm", "aria-label": "Auto op veel foto's", onclose: () => {
      if (scherm === dlg) scherm = null;
      ronde++;
      dlg.remove();
    } },
    el("header", {}, el("div", { class: "kautotitel" }, el("h2", {}, "Auto: " + titel), teller, ruimte, vorige),
      el("div", { class: "kautoknoppen" }, alles, doen, el("button", { class: "knop", type: "button", id: "autoweg", onclick: () => dlg.close() }, "Annuleren"))),
    lijst);
    scherm = dlg;
    lijst.addEventListener("change", telBij);
    document.body.append(dlg);
    dlg.showModal();
    API.get("/api/kijk/auto/stand").then((s) => {                      // ook na opnieuw opstarten kan de vorige groep nog terug
      if (s.bezig || !s.laatste || !s.laatste.tijd) return;
      const dag = new Date(s.laatste.tijd * 1000).toLocaleDateString("nl-NL", { day: "numeric", month: "long" });
      vul(vorige, `Vorige keer: ${fotos(s.laatste.aantal)} op ${dag}. `, el("button", { class: "klink", type: "button", id: "autovorige", onclick: () => { dlg.close(); zetTerug(s.laatste); } }, "Terugzetten"));
    }).catch(() => {});

    let v;
    try { v = await API.post("/api/kijk/auto/vooraf", { paden: items.map((it) => it.pad) }); }
    catch (e) { teller.textContent = e.message || "Bekijken lukte niet."; return; }
    const naam = new Map(items.map((it) => [it.pad, it.naam]));
    const rij = v.foto.map((f, i) => ({ ...f, i }));
    let bekeken = 0, goed = 0, stuk = 0;
    const meld = () => {
      const klaar = bekeken === v.foto.length;
      const extra = [goed && `${goed} al goed`, v.bewerkt && `${v.bewerkt} al bewerkt`, v.video && n(v.video, "video", "video's") + " overgeslagen", (stuk + v.anders) && `${stuk + v.anders} niet te bewerken`].filter(Boolean).join(" · ");
      teller.textContent = `${klaar ? "" : `${bekeken} van ${v.foto.length} bekeken · `}${n(werk.size, "foto verandert", "foto's veranderen")}${extra ? " · " + extra : ""}`;
      if (klaar && !werk.size) lijst.replaceChildren(el("p", { class: "kautoleeg" }, "Hier valt niets te verbeteren."));
    };
    meld();
    const loper = async () => {
      while (rij.length && nr === ronde) {
        const f = rij.shift();
        try {
          const img = await laad(f.pad);
          if (nr !== ronde) return;
          const recept = Bewerk.berekenAutoVoorBeeld(img);
          if (recept && Object.values(recept).some((x) => x)) {
            const c = klein(img, MAAT), voor = c.toDataURL("image/jpeg", 0.85), na = Bewerk.tekenOpCanvas(c, recept, true).toDataURL("image/jpeg", 0.85);
            const vink = el("input", { type: "checkbox", checked: true });
            const kaart = kaartVan(f.pad, naam.get(f.pad) || "", recept, voor, na, vink);
            werk.set(f.pad, { recept, vink, bytes: f.bytes });
            kaart.dataset.i = f.i;                                     // twee tegelijk: toch de volgorde van de map houden
            lijst.insertBefore(kaart, [...lijst.children].find((k) => Number(k.dataset.i) > f.i) || null);
            telBij();
          } else goed++;
        } catch (e) { stuk++; }
        if (nr !== ronde) return;
        bekeken++;
        meld();
        await new Promise((r) => setTimeout(r));                       // het scherm blijft reageren
      }
    };
    await Promise.all([loper(), loper()]);
  }

  function kaartVan(pad, naam, recept, voor, na, vink) {
    const id = "auto" + Math.random().toString(36).slice(2);
    vink.id = id;
    return el("article", { class: "kautokaart", "data-pad": pad },
      el("button", { class: "kautobeeld", type: "button", title: "Groter bekijken", onclick: () => toonGroter(pad, naam, recept) },
        el("figure", {}, el("img", { src: voor, alt: "" }), el("figcaption", {}, "Nu")),
        el("figure", {}, el("img", { src: na, alt: "" }), el("figcaption", {}, "Auto"))),
      el("label", { for: id }, vink, el("span", { class: "kautonaam" }, naam), el("span", { class: "kautouitleg" }, uitleg(recept))));
  }

  async function toonGroter(pad, naam, recept) {
    const vak = el("div", { class: "kgroter-beelden" }, el("p", {}, "Laden…"));
    const dlg = el("dialog", { class: "kautoscherm kgroter", "aria-label": naam, onclose: () => dlg.remove(), onclick: () => dlg.close() },
      el("header", {}, el("h2", {}, naam), el("button", { class: "knop", type: "button" }, "Sluiten")), vak);
    document.body.append(dlg);
    dlg.showModal();
    try {
      const c = klein(await laad(pad), 1400);
      vul(vak, el("figure", {}, c, el("figcaption", {}, "Nu")), el("figure", {}, Bewerk.tekenOpCanvas(c, recept), el("figcaption", {}, "Auto")));
    } catch (e) { vul(vak, el("p", {}, "Deze foto kon niet worden geladen.")); }
  }

  // ---------- uitvoeren ----------
  async function voerUit(knop, teller) {
    const lijst = [...werk].filter(([, w]) => w.vink.checked).map(([pad, w]) => ({ pad, recept: w.recept }));
    if (!lijst.length) return;
    knop.disabled = true;
    ronde++;                                                           // nog niet bekeken foto's vallen af
    try {
      await API.post("/api/kijk/auto/start", { werk: lijst });
      if (scherm) scherm.close();
      verborgenId = null;
      peil(true);
    } catch (e) { teller.textContent = e.message || "Uitvoeren lukte niet."; knop.disabled = false; }
  }

  // ---------- balk onderin: voortgang en terugzetten ----------
  function balk(...inhoud) {
    const b = $("autobalk");
    b.hidden = !inhoud.length;
    vul(b, ...inhoud);
  }

  async function peil(liep) {
    clearTimeout(standTimer);
    let s;
    try { s = await API.get("/api/kijk/auto/stand"); } catch (e) { standTimer = setTimeout(() => peil(liep), 1500); return; }
    if (s.bezig) {
      balk(el("span", { role: "status" }, `Auto: ${s.klaar + s.fout} van ${s.totaal} opgeslagen`),
        el("button", { class: "knop", type: "button", id: "autostop", onclick: async (e) => { e.currentTarget.disabled = true; try { await API.post("/api/kijk/auto/stop", {}); } catch (f) { /* stand volgt */ } peil(true); } }, "Stoppen"));
      standTimer = setTimeout(() => peil(true), 700);
      return;
    }
    if (liep) await api.ververs();
    if (liep && s.fout) api.toast(`${fotos(s.fout)} niet gelukt; die ${s.fout === 1 ? "is" : "zijn"} onveranderd`);
    const l = s.laatste;
    if (!l || l.id === verborgenId || !(liep || l.id === s.id)) { balk(); return; }
    balk(el("span", { role: "status" }, `${fotos(l.aantal)} met Auto aangepast${s.gestopt ? " (gestopt)" : ""}`),
      el("button", { class: "knop", type: "button", id: "autoterug", onclick: () => zetTerug(l) }, icoon("ongedaan", 18), "Alles terugzetten"),
      el("button", { class: "knop stil krond", type: "button", "aria-label": "Sluiten", title: "Sluiten", onclick: () => { verborgenId = l.id; balk(); } }, icoon("sluit", 18)));
  }

  async function zetTerug(l) {
    balk(el("span", { role: "status" }, `${fotos(l.aantal)} terugzetten…`));
    try {
      const r = await API.post("/api/bib/ongedaan", { groep: l.id });
      await api.ververs();
      api.toast([`${r.teruggezet} teruggezet`, r.overgeslagen && `${r.overgeslagen} later door jou veranderd en zo gelaten`, r.in_gebruik && `${r.in_gebruik} in gebruik, probeer die straks nog eens`].filter(Boolean).join(" · "));
    } catch (e) { api.toast(e.message || "Terugzetten lukte niet."); }
    peil(false);
  }

  return { init(a) { api = a; peil(false); }, open, peil, get open_() { return !!scherm; } };
})();
