// Kijkstand: mappen, raster, groot beeld. Alleen kijken; enige POSTs: omzetten en Toon in Verkenner.
"use strict";
const $ = (id) => document.getElementById(id);
const bestandUrl = (pad) => "/api/kijk/bestand?pad=" + encodeURIComponent(pad);
const dagTekst = (d) => {
  if (!d) return "Zonder datum";
  const t = new Date(d + "T12:00:00");
  return t.toLocaleDateString("nl-NL", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
};

let boom = [], open = null, items = [], index = -1;
let zoom = { z: 1, x: 0, y: 0 }, tikken = 0;

// ---------- mappen ----------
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
  vul($("mappen"), jaren.length ? jaren.flatMap((j) => [
    el("div", { class: "kjaar" }, j),
    ...perJaar.get(j).map((b) => el("button", { class: "kmap" + (b.rel === open ? " aan" : ""), type: "button", title: b.rel, onclick: () => openMap(b.rel) },
      el("span", { style: `padding-left:${Math.max(0, b.rel.split("/").length - 2) * 12}px` },
        b.rel.includes("/") ? b.rel.split("/").pop() : "Losse foto's"), el("span", { class: "n" }, b.n))),
  ]) : [el("p", { class: "leeg" }, "Geen mappen gevonden.")]);
}

async function openMap(rel) {
  open = rel; tekenMappen();
  vul($("raster"), el("p", { class: "leeg" }, "Laden…"));
  const m = await API.get("/api/bib/map?rel=" + encodeURIComponent(rel));
  if (open !== rel) return;
  items = m.dagen.flatMap((d) => d.items);
  vul($("raster"), items.length ? m.dagen.flatMap((d) => [
    el("div", { class: "kdag" }, `${dagTekst(d.dag)} · ${d.items.length}`),
    el("div", { class: "kgrid" }, d.items.map((it) => el("button", { class: "kfoto", type: "button", "data-pad": it.pad, title: it.naam, onclick: () => toonGroot(items.indexOf(it)) },
      thumb(it.pad, it.naam), it.video ? el("span", { class: "kplay", "aria-hidden": "true" }, "▶") : null))),
  ]) : [el("p", { class: "leeg" }, "Deze map is leeg.")]);
}

// ---------- groot beeld ----------
const groot = () => !$("groot").hidden;

function zetZoom(z, x, y) {
  const img = $("podium").querySelector("img.kbeeld");
  zoom = { z, x, y };
  if (!img) return;
  img.style.transform = `translate(${x}px, ${y}px) scale(${z})`;
  img.classList.toggle("zoom", z > 1);
}

function begrens() {
  const img = $("podium").querySelector("img.kbeeld");
  if (!img) return;
  const mx = (img.clientWidth * zoom.z - $("podium").clientWidth) / 2, my = (img.clientHeight * zoom.z - $("podium").clientHeight) / 2;
  zoom.x = mx > 0 ? Math.max(-mx, Math.min(mx, zoom.x)) : 0;
  zoom.y = my > 0 ? Math.max(-my, Math.min(my, zoom.y)) : 0;
}

function zoomOp(nieuw, px, py) {   // px, py: muis t.o.v. midden van het podium
  nieuw = Math.max(1, Math.min(8, nieuw));
  const f = nieuw / zoom.z;
  zoom.x = px - (px - zoom.x) * f; zoom.y = py - (py - zoom.y) * f; zoom.z = nieuw;
  if (nieuw === 1) { zoom.x = 0; zoom.y = 0; }
  begrens(); zetZoom(zoom.z, zoom.x, zoom.y);
}

function maakFoto(it) {
  const img = el("img", { class: "kbeeld", alt: it.naam, draggable: "false", src: bestandUrl(it.pad) });
  const rel = (e) => { const r = $("podium").getBoundingClientRect(); return [e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2]; };
  img.addEventListener("wheel", (e) => { e.preventDefault(); const [px, py] = rel(e); zoomOp(zoom.z * (e.deltaY < 0 ? 1.25 : 0.8), px, py); }, { passive: false });
  img.addEventListener("dblclick", (e) => { const [px, py] = rel(e); zoomOp(zoom.z > 1 ? 1 : 3, px, py); });
  img.addEventListener("pointerdown", (e) => {
    if (zoom.z <= 1) return;
    img.setPointerCapture(e.pointerId);
    const sx = e.clientX - zoom.x, sy = e.clientY - zoom.y;
    const beweeg = (m) => { zoom.x = m.clientX - sx; zoom.y = m.clientY - sy; begrens(); zetZoom(zoom.z, zoom.x, zoom.y); };
    const klaar = () => { img.removeEventListener("pointermove", beweeg); img.removeEventListener("pointerup", klaar); img.removeEventListener("pointercancel", klaar); };
    img.addEventListener("pointermove", beweeg); img.addEventListener("pointerup", klaar); img.addEventListener("pointercancel", klaar);
  });
  return img;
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
          if (s.fase === "klaar") { kapot = false; doos.replaceChildren(maakVideoElement(pad, true)); return; }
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
    const v = el("video", { controls: true, autoplay: true, src: bestandUrl(p) + (nieuw ? "&v=" + Date.now() : "") });
    v.addEventListener("error", mislukt);
    v.addEventListener("loadedmetadata", () => { if (v.videoWidth === 0) mislukt(); });
    return v;
  }
  doos.append(maakVideoElement(pad, false));
  return doos;
}

function toonGroot(i) {
  if (i < 0 || i >= items.length) return;
  index = i; const it = items[i];
  $("groot").hidden = false;
  tikken++;
  zoom = { z: 1, x: 0, y: 0 };
  vul($("podium"), it.video ? maakVideo(it) : maakFoto(it));
  $("teller").textContent = `${i + 1} van ${items.length}`;
  $("mappad").textContent = open || "";
  $("mappad").title = it.naam;
  tekenStrip();
  for (const j of [i - 1, i + 1]) if (items[j] && !items[j].video) new Image().src = bestandUrl(items[j].pad);   // alleen ±1 vooraf laden
}

function tekenStrip() {
  const strip = $("strip");
  if (strip.dataset.map !== open || strip.childElementCount !== items.length) {
    strip.dataset.map = open;
    vul(strip, items.map((it, j) => el("button", { type: "button", title: it.naam, onclick: () => toonGroot(j) }, thumb(it.pad, it.naam))));
  }
  [...strip.children].forEach((b, j) => b.classList.toggle("aan", j === index));
  const b = strip.children[index];
  if (b) strip.scrollLeft = b.offsetLeft - (strip.clientWidth - b.offsetWidth) / 2;
}

function sluitGroot() {
  if (!groot()) return;
  tikken++;
  vul($("podium"));
  $("groot").hidden = true;
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  const k = document.querySelector(`.kfoto[data-pad="${CSS.escape(items[index] ? items[index].pad : "")}"]`);
  if (k) k.focus({ preventScroll: false });
}

$("terug").addEventListener("click", sluitGroot);
$("verkenner").addEventListener("click", () => { if (items[index]) API.post("/api/kijk/verkenner", { pad: items[index].pad }).catch(() => {}); });
$("zoek").addEventListener("input", tekenMappen);

document.addEventListener("keydown", (e) => {
  if (!groot() || e.ctrlKey || e.altKey || e.metaKey) return;
  const k = e.key;
  if (k === "ArrowRight") { e.preventDefault(); toonGroot(index + 1); }
  else if (k === "ArrowLeft") { e.preventDefault(); toonGroot(index - 1); }
  else if (k === "Escape") { e.preventDefault(); sluitGroot(); }
  else if (k === "f" || k === "F") {
    e.preventDefault();
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    else $("groot").requestFullscreen().catch(() => {});
  } else if (k === " ") {
    e.preventDefault();
    const v = $("podium").querySelector("video");
    if (v) { if (v.paused) v.play().catch(() => {}); else v.pause(); }
  }
});

(async () => {
  try { boom = await API.get("/api/bib/boom"); } catch (e) { boom = []; }
  tekenMappen();
})();
