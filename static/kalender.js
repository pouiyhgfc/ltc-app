// 30 dec: eigen kalender bij datumvelden, in plaats van die van de browser. Het veld zelf blijft een gewoon datumveld: typen kan altijd.
// KalenderBij(veld) kiest één dag, KalenderBij(van, tot) de eerste en de laatste dag achter elkaar.
const KalenderBij = (() => {
  const MND = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober", "november", "december"];
  const DAG = ["ma", "di", "wo", "do", "vr", "za", "zo"];
  const iso = (j, m, d) => { const t = new Date(Date.UTC(j, m, d)); return t.toISOString().slice(0, 10); };
  const uit = (s) => s.split("-").map(Number);
  const zin = (s) => { const [j, m, d] = uit(s); return `${d} ${MND[m - 1]} ${j}`; };
  let vak = null, st = null, foto = {}, gehaald = 0;

  const haalDagen = async () => {                      // dagen met foto's krijgen een stip
    if (Date.now() - gehaald < 60000) return;
    gehaald = Date.now();
    try { foto = await API.get("/api/bib/dagen"); if (st) teken(); } catch (e) { /* zonder stippen werkt hij ook */ }
  };
  const zet = (veld, w) => {
    if (veld.value === w) return;
    veld.value = w;
    veld.dispatchEvent(new Event("input", { bubbles: true })); veld.dispatchEvent(new Event("change", { bubbles: true }));
  };
  const dicht = (terug = true) => { if (!vak) return; const v = vak, veld = st.veld; vak = st = null; v.remove(); if (terug) veld.focus(); };

  function kies(dag) {
    const { van, tot } = st;
    if (!tot) { zet(van, dag); return dicht(); }
    if (st.stap === "van") {
      zet(van, dag);
      if (tot.value && tot.value < dag) zet(tot, "");
      st.stap = "tot"; st.dag = dag; return teken(true);
    }
    if (van.value && dag < van.value) { zet(tot, van.value); zet(van, dag); } else { zet(tot, dag); if (!van.value) zet(van, dag); }
    dicht();
  }
  const heleMaand = () => { zet(st.van, iso(st.j, st.m, 1)); zet(st.tot, iso(st.j, st.m + 1, 0)); dicht(); };
  const leeg = () => { zet(st.van, ""); if (st.tot) zet(st.tot, ""); dicht(); };
  const schuif = (n) => { const t = new Date(Date.UTC(st.j, st.m + n, 1)); st.j = t.getUTCFullYear(); st.m = t.getUTCMonth(); teken(); };

  function reeks(tot = st.tot && st.tot.value) {       // kleurt van, tot en alles ertussen
    const a = st.van.value, b = tot || a;
    const [x, y] = a && b < a ? [b, a] : [a, b];
    vak.querySelectorAll("[data-dag]").forEach((k) => {
      const d = k.dataset.dag, einde = !!d && (d === x || d === y);
      k.classList.toggle("gekozen", einde); k.setAttribute("aria-pressed", String(einde));
      k.classList.toggle("tussen", !!x && d > x && d < y);
      k.classList.toggle("begin", d === x && x !== y); k.classList.toggle("eind", d === y && x !== y);
    });
  }

  function teken(focus = false) {
    const knop = (naam, label, doe) => el("button", { type: "button", class: "kal-pijl", "aria-label": label, title: label, onclick: doe }, icoon(naam, 18));
    const { j, m, maanden, tot, stap } = st;
    const kop = el("div", { class: "kal-kop" },
      knop("terug", maanden ? "Vorig jaar" : "Vorige maand", () => schuif(maanden ? -12 : -1)),
      el("button", { type: "button", class: "kal-titel", "aria-label": maanden ? "Terug naar de dagen" : "Andere maand of ander jaar kiezen",
        onclick: () => { st.maanden = !maanden; teken(); } }, maanden ? String(j) : `${MND[m]} ${j}`, icoon("omlaag", 16)),
      knop("verder", maanden ? "Volgend jaar" : "Volgende maand", () => schuif(maanden ? 12 : 1)));
    let rooster;
    if (maanden) {
      const met = new Set(Object.keys(foto).map((d) => d.slice(0, 7)));
      rooster = el("div", { class: "kal-maanden" }, MND.map((n, i) => el("button", { type: "button",
        class: "kal-maand" + (i === m ? " gekozen" : "") + (met.has(iso(j, i, 1).slice(0, 7)) ? " foto" : ""),
        onclick: () => { st.m = i; st.maanden = false; teken(); } }, n)));
    } else {
      const eerste = (new Date(Date.UTC(j, m, 1)).getUTCDay() + 6) % 7, nu = new Date(), nuIso = iso(nu.getFullYear(), nu.getMonth(), nu.getDate());
      const vakjes = [];
      for (let i = 0; i < 42; i++) {                    // altijd zes weken: de kalender verspringt niet
        const d = iso(j, m, i - eerste + 1), ander = uit(d)[1] !== m + 1, n = foto[d];
        vakjes.push(el("button", { type: "button", "data-dag": d, tabindex: "-1",
          class: "kal-dag" + (ander ? " ander" : "") + (d === nuIso ? " vandaag" : "") + (n ? " foto" : ""),
          "aria-label": zin(d) + (n ? `, ${n} ${n === 1 ? "foto" : "foto's"}` : ""), title: n ? `${n} ${n === 1 ? "foto" : "foto's"}` : null,
          onclick: () => kies(d), onmouseenter: () => { if (st && st.tot && st.stap === "tot" && st.van.value) reeks(d); } }, String(uit(d)[2])));
      }
      rooster = el("div", { class: "kal-dagen", onmouseleave: () => { if (st) reeks(); } }, DAG.map((d) => el("span", { class: "kal-week", "aria-hidden": "true" }, d)), vakjes);
    }
    const link = (tekst, doe) => el("button", { type: "button", class: "linkknop", onclick: doe }, tekst);
    vul(vak,
      tot ? el("div", { class: "kal-stappen" }, [["van", "Van", st.van], ["tot", "Tot en met", tot]].map(([s, n, v]) =>
        el("button", { type: "button", class: "kal-stap", "aria-pressed": String(stap === s), onclick: () => { st.stap = s; teken(); } },
          el("small", {}, n), v.value ? zin(v.value) : "kies een dag"))) : null,
      kop, rooster,
      el("div", { class: "kal-voet" }, tot && !maanden ? link("Hele maand", heleMaand) : link("Vandaag", () => { const n = new Date(); st.j = n.getFullYear(); st.m = n.getMonth(); st.maanden = false; teken(); }),
        link("Leegmaken", leeg)));
    if (!maanden) {
      reeks();
      const doel = vak.querySelector(`[data-dag="${st.dag}"]`) || vak.querySelector(".kal-dag:not(.ander)");
      doel.tabIndex = 0; if (focus) doel.focus();
    }
    plaats();
  }

  function plaats() {                                    // onder het veld, of erboven als daar geen ruimte is
    const r = st.veld.getBoundingClientRect(), b = vak.offsetWidth, h = vak.offsetHeight;
    const onder = r.bottom + 6 + h <= innerHeight - 8;
    vak.style.left = Math.max(8, Math.min(r.left, innerWidth - b - 8)) + "px";
    vak.style.top = Math.max(8, onder ? r.bottom + 6 : r.top - 6 - h > 8 ? r.top - 6 - h : innerHeight - h - 8) + "px";
  }

  function toets(e) {
    const stap = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key], d = e.target.dataset && e.target.dataset.dag;
    if (e.key === "PageUp" || e.key === "PageDown") { e.preventDefault(); schuif(e.key === "PageUp" ? -1 : 1); return; }
    if (!stap || !d) return;
    e.preventDefault();
    const [j, m, dg] = uit(d);
    st.dag = iso(j, m - 1, dg + stap); [st.j, st.m] = [uit(st.dag)[0], uit(st.dag)[1] - 1];
    teken(true);
  }

  function open(veld, van, tot, focus) {
    if (vak && st.veld === veld) return;
    dicht(false);
    const nieuwste = Object.keys(foto).sort().pop();
    const basis = veld.value || van.value || (tot && tot.value) || nieuwste || new Date().toISOString().slice(0, 10);
    const [j, m] = uit(basis);
    st = { veld, van, tot, stap: veld === tot ? "tot" : "van", j, m: m - 1, dag: basis, maanden: false };
    vak = el("div", { class: "kalender", popover: "auto", role: "dialog", "aria-label": tot ? "Kies de eerste en de laatste dag" : "Kies een dag", onkeydown: toets });
    const dit = vak;
    dit.addEventListener("toggle", (e) => { if (e.newState === "closed" && vak === dit) dicht(false); });
    (veld.closest("dialog") || document.body).append(dit);   // binnen een venster moet hij daar ook in staan, anders reageert hij niet
    dit.showPopover();
    teken(focus);
    haalDagen();
  }
  addEventListener("resize", () => dicht(false));
  addEventListener("keydown", (e) => {                   // Escape sluit alleen de kalender, niet het venster eronder
    if (e.key === "Escape" && vak) { e.preventDefault(); e.stopPropagation(); dicht(); }
  }, true);
  addEventListener("scroll", (e) => { if (vak && !vak.contains(e.target)) dicht(false); }, true);

  return (van, tot = null) => [van, tot].filter(Boolean).forEach((veld) => {
    veld.classList.add("kalveld");
    veld.addEventListener("click", () => open(veld, van, tot, false));
    veld.addEventListener("keydown", (e) => {
      if (e.key === "F4" || e.key === " " || (e.altKey && e.key === "ArrowDown")) { e.preventDefault(); open(veld, van, tot, true); }
      else if (e.key === "Tab" && vak) dicht(false);
    });
  });
})();
