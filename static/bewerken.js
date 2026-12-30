// Bewerkmodus voor LTC Foto's (Taak 5: foto's met WebGL2/2D-canvas, wachtrij en geschiedenis).
// Rekent met dezelfde volgorde en formules als kern/render.py.
"use strict";

window.Bewerk = (() => {
  const NEUTRAAL_FOTO = {
    draai: 0,
    hoek: 0,
    uitsnede: null,
    belichting: 0,
    contrast: 0,
    schaduwen: 0,
    lichte_delen: 0,
    verzadiging: 0,
    warmte: 0,
  };
  const NEUTRAAL_VIDEO = { draai: 0, van: null, tot: null, stil: false };
  const AUTO_VELDEN = ["belichting", "contrast", "schaduwen", "lichte_delen", "warmte"];

  const SCHUIVEN = [
    { id: "b-belichting", sleutel: "belichting", label: "Belichting", min: -2, max: 2, stap: 0.05, fmt: (v) => (v > 0 ? "+" : "") + v.toFixed(2).replace(".", ",") },
    { id: "b-contrast", sleutel: "contrast", label: "Contrast", min: -1, max: 1, stap: 0.02, fmt: (v) => (v > 0 ? "+" : "") + v.toFixed(2).replace(".", ",") },
    { id: "b-schaduwen", sleutel: "schaduwen", label: "Schaduwen", min: -1, max: 1, stap: 0.02, fmt: (v) => (v > 0 ? "+" : "") + v.toFixed(2).replace(".", ",") },
    { id: "b-lichte-delen", sleutel: "lichte_delen", label: "Lichte delen", min: -1, max: 1, stap: 0.02, fmt: (v) => (v > 0 ? "+" : "") + v.toFixed(2).replace(".", ",") },
    { id: "b-verzadiging", sleutel: "verzadiging", label: "Verzadiging", min: -1, max: 1, stap: 0.02, fmt: (v) => (v > 0 ? "+" : "") + v.toFixed(2).replace(".", ",") },
    { id: "b-warmte", sleutel: "warmte", label: "Warmte", min: -1, max: 1, stap: 0.02, fmt: (v) => (v > 0 ? "+" : "") + v.toFixed(2).replace(".", ",") },
    { id: "b-hoek", sleutel: "hoek", label: "Rechtzetten", min: -45, max: 45, stap: 0.5, fmt: (v) => (v > 0 ? "+" : "") + v.toFixed(1).replace(".", ",") + "°" },
  ];

  let api = null;
  let actief = false;
  let soort = null; // "foto" | "video"
  let actiefPad = null;
  let recept = null;
  let geladenRecept = null;
  let kanTerug = false;
  let origineelWeg = false;
  let toonOrigineel = false;
  let sessieId = 0;

  let autoStaat = { aan: false, sterkte: 100, basis: null, doel: null };
  let stapel = [];
  let herstelStapel = [];
  let sleepBegin = null;

  // Bronbeelden & renderer
  let bronImg = null;
  let doek = null;
  let doekBox = null;
  let kaderLaag = null;
  let kaderEl = null;
  let origLabel = null;
  let gl = null;
  let glProg = null;
  let glTex = null;
  let glLoc = null;
  let glKapot = false;
  let offCanvas = null;
  let rafTeken = 0;
  const voorlaadCache = new Map(); // pad -> HTMLImageElement

  // Bijsnijden (Taak 6)
  const RATIOS = [
    { key: "vrij", label: "Vrij" },
    { key: "origineel", label: "Orig." },
    { key: "1:1", label: "1:1" },
    { key: "4:3", label: "4:3" },
    { key: "16:9", label: "16:9" },
  ];
  let snijAan = false;
  let snijKader = null;
  let snijBegin = null;
  let snijRatio = "vrij";

  // Video bewerken (Taak 7)
  let videoEl = null;
  let videoKnipTekst = "";
  let videoRaf = 0;
  let knipTok = 0;

  function tijdTiende(t) {
    t = isFinite(t) ? Math.max(0, t) : 0;
    const tienden = Math.round(t * 10);
    const m = Math.floor(tienden / 600);
    const s = Math.floor((tienden % 600) / 10);
    const d = tienden % 10;
    return `${m}:${String(s).padStart(2, "0")},${d}`;
  }

  // Wachtrij-status
  let hoogsteNr = 0;
  let inVlucht = 0;
  let laatstWacht = 0;
  let standTimer = 0;

  // Tussenstand naar de server, zodat het venster sluiten midden in een bewerking niets kost
  let berichtNr = Date.now();
  let conceptTimer = 0;
  let conceptLaatst = null;
  function planConcept() {
    if (conceptTimer || !actief || !recept || !geladenRecept) return;
    conceptTimer = setTimeout(() => {
      conceptTimer = 0;
      if (!actief || !recept || !geladenRecept) return;
      const nieuw = gelijk(recept, geladenRecept) ? null : JSON.stringify(recept);
      if (nieuw === conceptLaatst) return;
      conceptLaatst = nieuw;
      stuurConcept(actiefPad, nieuw && kloon(recept));
    }, 400);
  }
  function stuurConcept(pad, r) {
    API.post("/api/kijk/bewerk/concept", { pad, recept: r, nr: ++berichtNr }).catch(() => {});
  }

  const kloon = (r) => {
    if (!r) return null;
    const k = { ...r };
    if ("uitsnede" in k) k.uitsnede = k.uitsnede ? { ...k.uitsnede } : null;
    return k;
  };
  const kloonAuto = (a) => ({
    aan: !!(a && a.aan),
    sterkte: a && typeof a.sterkte === "number" ? a.sterkte : 100,
    basis: a && a.basis ? { ...a.basis } : null,
    doel: a && a.doel ? { ...a.doel } : null,
  });
  const leegAuto = () => ({ aan: false, sterkte: 100, basis: null, doel: null });
  const maakSnapshot = () => ({ recept: kloon(recept), auto: kloonAuto(autoStaat) });
  const gelijk = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const neutraal = (s) => kloon(s === "video" ? NEUTRAAL_VIDEO : NEUTRAAL_FOTO);
  const isNeutraal = (r, s) => gelijk(r, neutraal(s));

  function kader(b, h, r) {
    const u = r.uitsnede;
    if (u) {
      const x = Math.round(u.x * b), y = Math.round(u.y * h);
      return {
        x, y,
        w: Math.max(1, Math.min(b - x, Math.round(u.w * b))),
        h: Math.max(1, Math.min(h - y, Math.round(u.h * h))),
      };
    }
    if (!r.hoek) return { x: 0, y: 0, w: b, h };
    const a = Math.abs(r.hoek) * Math.PI / 180;
    const s = 1 / (Math.cos(a) + Math.max(b / h, h / b) * Math.sin(a));
    const w2 = Math.max(1, Math.trunc(b * s) - 4);
    const h2 = Math.max(1, Math.trunc(h * s) - 4);
    return { x: Math.floor((b - w2) / 2), y: Math.floor((h - h2) / 2), w: w2, h: h2 };
  }

  function draaiUitsnede(u) {
    if (!u) return null;
    return { x: Math.max(0, 1 - u.y - u.h), y: u.x, w: u.h, h: u.w };
  }

  function veiligKader(rotB, rotH, hoek) {
    const g = kader(rotB, rotH, { uitsnede: null, hoek });
    return { x: g.x / rotB, y: g.y / rotH, w: g.w / rotB, h: g.h / rotH };
  }

  // Bestaande uitsnede binnen het rechtgezette beeld houden: nooit zwarte hoeken
  function klemUitsnede(u, hoek) {
    if (!u || !bronImg) return u;
    const { rotB, rotH } = doelMaten({ ...recept, hoek }, false);
    return klemKader(u, veiligKader(rotB, rotH, hoek));
  }

  function klemKader(u, grens) {
    const minM = 0.02;
    let w = Math.max(minM, Math.min(grens.w, u.w));
    let h = Math.max(minM, Math.min(grens.h, u.h));
    let x = Math.max(grens.x, Math.min(grens.x + grens.w - w, u.x));
    let y = Math.max(grens.y, Math.min(grens.y + grens.h - h, u.y));
    return { x, y, w, h };
  }

  function ratioGetal(key, rotB, rotH) {
    if (key === "origineel") return rotB / rotH;
    if (key === "1:1") return 1;
    if (key === "4:3") return 4 / 3;
    if (key === "16:9") return 16 / 9;
    return null;
  }

  function kaderMetRatio(key, rotB, rotH, grens) {
    const R = ratioGetal(key, rotB, rotH);
    if (!R) return { ...grens };
    const gpw = grens.w * rotB, gph = grens.h * rotH;
    let nw, nh;
    if (gpw / gph > R) { nh = grens.h; nw = (gph * R) / rotB; }
    else { nw = grens.w; nh = (gpw / R) / rotH; }
    return { x: grens.x + (grens.w - nw) / 2, y: grens.y + (grens.h - nh) / 2, w: nw, h: nh };
  }

  function tekenKaderEl() {
    if (!kaderLaag || !kaderEl) return;
    const toon = snijAan && !toonOrigineel && !!snijKader;
    kaderLaag.hidden = !toon;
    if (!toon) return;
    kaderEl.style.left = (snijKader.x * 100) + "%";
    kaderEl.style.top = (snijKader.y * 100) + "%";
    kaderEl.style.width = (snijKader.w * 100) + "%";
    kaderEl.style.height = (snijKader.h * 100) + "%";
  }

  function bronUrl(pad) {
    return "/api/kijk/bewerk/bron?pad=" + encodeURIComponent(pad);
  }

  function laadBronAfbeelding(pad) {
    if (voorlaadCache.has(pad)) {
      const cached = voorlaadCache.get(pad);
      if (cached.complete && cached.naturalWidth > 0) return Promise.resolve(cached);
    }
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.decoding = "async";
      img.onload = () => {
        voorlaadCache.set(pad, img);
        if (voorlaadCache.size > 3) {
          const oudste = voorlaadCache.keys().next().value;
          voorlaadCache.delete(oudste);
        }
        resolve(img);
      };
      img.onerror = () => reject(new Error("Kon voorbeeld niet laden"));
      img.src = bronUrl(pad);
    });
  }

  function laadVolgendeVooruit() {
    const v = api && api.volgendItem ? api.volgendItem() : null;
    if (!v || v.video || voorlaadCache.has(v.pad)) return;
    laadBronAfbeelding(v.pad).catch(() => {});
  }

  // ---------- WebGL2 & 2D-canvas fallback ----------
  const VS_SRC = `#version 300 es
in vec2 a_pos;
out vec2 v_uv;
void main() {
  v_uv = vec2((a_pos.x + 1.0) * 0.5, (1.0 - a_pos.y) * 0.5);
  gl_Position = vec4(a_pos, 0.0, 1.0);
}`;

  const FS_SRC = `#version 300 es
precision highp float;
in vec2 v_uv;
out vec4 fragColor;
uniform sampler2D u_tex;
uniform float u_bel;
uniform float u_con;
uniform float u_sch;
uniform float u_lic;
uniform float u_ver;
uniform float u_war;
uniform float u_hoek;
uniform float u_draai;
uniform vec4 u_kader;
uniform vec2 u_maat;
uniform int u_orig;

void main() {
  if (u_orig == 1) {
    fragColor = vec4(texture(u_tex, v_uv).rgb, 1.0);
    return;
  }
  vec2 d = u_kader.xy + v_uv * u_kader.zw;
  vec2 pc = (d - 0.5) * u_maat;
  float ca = cos(u_hoek);
  float sa = sin(u_hoek);
  vec2 pr = vec2(pc.x * ca + pc.y * sa, -pc.x * sa + pc.y * ca);
  vec2 g = pr / u_maat + 0.5;
  if (g.x < 0.0 || g.x > 1.0 || g.y < 0.0 || g.y > 1.0) {
    fragColor = vec4(0.0, 0.0, 0.0, 1.0);
    return;
  }
  vec2 s = g;
  if (u_draai > 45.0 && u_draai < 135.0) {
    s = vec2(g.y, 1.0 - g.x);
  } else if (u_draai > 135.0 && u_draai < 225.0) {
    s = vec2(1.0 - g.x, 1.0 - g.y);
  } else if (u_draai > 225.0) {
    s = vec2(1.0 - g.y, g.x);
  }
  vec3 c = texture(u_tex, s).rgb;
  c *= vec3(1.0 + 0.18 * u_war, 1.0, 1.0 - 0.18 * u_war) * u_bel;
  if (u_sch != 0.0 || u_lic != 0.0) {
    float x = clamp(dot(c, vec3(0.2126, 0.7152, 0.0722)), 0.0, 1.0);
    float g = exp2(1.4 * u_sch * (1.0 - x) * (1.0 - x) + 0.65 * u_lic * x * x);
    c *= g;
  }
  c = (c - 0.5) * u_con + 0.5;
  float lum = dot(c, vec3(0.2126, 0.7152, 0.0722));
  c = lum + (c - lum) * u_ver;
  fragColor = vec4(clamp(c, 0.0, 1.0), 1.0);
}`;

  function compileerShader(ctx, type, bron) {
    const sh = ctx.createShader(type);
    ctx.shaderSource(sh, bron);
    ctx.compileShader(sh);
    if (!ctx.getShaderParameter(sh, ctx.COMPILE_STATUS)) {
      ctx.deleteShader(sh);
      return null;
    }
    return sh;
  }

  function initGL(canvas) {
    if (glKapot) return false;
    try {
      const ctx = canvas.getContext("webgl2", { preserveDrawingBuffer: true, premultipliedAlpha: false, antialias: false });
      if (!ctx) return false;
      const vs = compileerShader(ctx, ctx.VERTEX_SHADER, VS_SRC);
      const fs = compileerShader(ctx, ctx.FRAGMENT_SHADER, FS_SRC);
      if (!vs || !fs) return false;
      const prog = ctx.createProgram();
      ctx.attachShader(prog, vs);
      ctx.attachShader(prog, fs);
      ctx.linkProgram(prog);
      if (!ctx.getProgramParameter(prog, ctx.LINK_STATUS)) return false;

      const buf = ctx.createBuffer();
      ctx.bindBuffer(ctx.ARRAY_BUFFER, buf);
      ctx.bufferData(ctx.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), ctx.STATIC_DRAW);
      const posLoc = ctx.getAttribLocation(prog, "a_pos");
      ctx.enableVertexAttribArray(posLoc);
      ctx.vertexAttribPointer(posLoc, 2, ctx.FLOAT, false, 0, 0);

      const tex = ctx.createTexture();
      ctx.bindTexture(ctx.TEXTURE_2D, tex);
      ctx.texParameteri(ctx.TEXTURE_2D, ctx.TEXTURE_WRAP_S, ctx.CLAMP_TO_EDGE);
      ctx.texParameteri(ctx.TEXTURE_2D, ctx.TEXTURE_WRAP_T, ctx.CLAMP_TO_EDGE);
      ctx.texParameteri(ctx.TEXTURE_2D, ctx.TEXTURE_MIN_FILTER, ctx.LINEAR);
      ctx.texParameteri(ctx.TEXTURE_2D, ctx.TEXTURE_MAG_FILTER, ctx.LINEAR);

      gl = ctx;
      glProg = prog;
      glTex = tex;
      glLoc = {
        tex: ctx.getUniformLocation(prog, "u_tex"),
        bel: ctx.getUniformLocation(prog, "u_bel"),
        con: ctx.getUniformLocation(prog, "u_con"),
        sch: ctx.getUniformLocation(prog, "u_sch"),
        lic: ctx.getUniformLocation(prog, "u_lic"),
        ver: ctx.getUniformLocation(prog, "u_ver"),
        war: ctx.getUniformLocation(prog, "u_war"),
        hoek: ctx.getUniformLocation(prog, "u_hoek"),
        draai: ctx.getUniformLocation(prog, "u_draai"),
        kader: ctx.getUniformLocation(prog, "u_kader"),
        maat: ctx.getUniformLocation(prog, "u_maat"),
        orig: ctx.getUniformLocation(prog, "u_orig"),
      };
      return true;
    } catch (e) {
      gl = null;
      return false;
    }
  }

  function uploadBronNaarGL() {
    if (!gl || !glTex || !bronImg) return;
    gl.bindTexture(gl.TEXTURE_2D, glTex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, bronImg);
  }

  function doelMaten(r, orig) {
    const bw = bronImg.naturalWidth, bh = bronImg.naturalHeight;
    if (orig) return { rotB: bw, rotH: bh, k: { x: 0, y: 0, w: bw, h: bh } };
    const draai = ((r.draai % 360) + 360) % 360;
    const rotB = draai % 180 ? bh : bw;
    const rotH = draai % 180 ? bw : bh;
    const k = snijAan ? { x: 0, y: 0, w: rotB, h: rotH } : kader(rotB, rotH, r);
    return { rotB, rotH, k };
  }

  function pasDoekMaat(w, h) {
    const podium = api.podium();
    const pw = Math.max(1, podium.clientWidth);
    const ph = Math.max(1, podium.clientHeight);
    const s = Math.min(pw / w, ph / h);
    const dw = Math.max(1, Math.round(w * s)) + "px";
    const dh = Math.max(1, Math.round(h * s)) + "px";
    if (doekBox) {
      doekBox.style.width = dw;
      doekBox.style.height = dh;
    }
    doek.style.width = dw;
    doek.style.height = dh;
  }

  function pasKleur2D(d, rec) {
    const belV = rec.belichting || 0;
    const conV = rec.contrast || 0;
    const schV = rec.schaduwen || 0;
    const licV = rec.lichte_delen || 0;
    const verV = rec.verzadiging || 0;
    const warV = rec.warmte || 0;
    if (!(belV || conV || schV || licV || verV || warV)) return;
    const bel = Math.pow(2, belV);
    const mr = (1 + 0.18 * warV) * bel;
    const mg = bel;
    const mb = (1 - 0.18 * warV) * bel;
    const con = 1 + conV;
    const ver = 1 + verV;
    const heeftSch = schV !== 0 || licV !== 0;
    for (let i = 0; i < d.length; i += 4) {
      let r = (d[i] / 255) * mr;
      let g = (d[i + 1] / 255) * mg;
      let b = (d[i + 2] / 255) * mb;
      if (heeftSch) {
        const x = Math.max(0, Math.min(1, r * 0.2126 + g * 0.7152 + b * 0.0722));
        const gf = Math.pow(2, 1.4 * schV * (1 - x) * (1 - x) + 0.65 * licV * x * x);
        r *= gf;
        g *= gf;
        b *= gf;
      }
      r = (r - 0.5) * con + 0.5;
      g = (g - 0.5) * con + 0.5;
      b = (b - 0.5) * con + 0.5;
      const lum = r * 0.2126 + g * 0.7152 + b * 0.0722;
      r = lum + (r - lum) * ver;
      g = lum + (g - lum) * ver;
      b = lum + (b - lum) * ver;
      d[i] = Math.round(Math.max(0, Math.min(1, r)) * 255);
      d[i + 1] = Math.round(Math.max(0, Math.min(1, g)) * 255);
      d[i + 2] = Math.round(Math.max(0, Math.min(1, b)) * 255);
    }
  }

  function teken2D(rotB, rotH, k) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const pw = Math.max(1, api.podium().clientWidth);
    const ph = Math.max(1, api.podium().clientHeight);
    const s = Math.min(pw / k.w, ph / k.h, 1);
    const cw = Math.max(1, Math.min(k.w, Math.round(k.w * s * dpr)));
    const ch = Math.max(1, Math.min(k.h, Math.round(k.h * s * dpr)));
    if (doek.width !== cw || doek.height !== ch) {
      doek.width = cw;
      doek.height = ch;
    }
    const ctx = doek.getContext("2d", { willReadFrequently: true });
    if (!ctx) return;
    if (!offCanvas) offCanvas = document.createElement("canvas");
    offCanvas.width = rotB;
    offCanvas.height = rotH;
    const octx = offCanvas.getContext("2d");
    octx.fillStyle = "#000";
    octx.fillRect(0, 0, rotB, rotH);
    octx.save();
    octx.translate(rotB / 2, rotH / 2);
    if (!toonOrigineel) {
      if (recept.hoek) octx.rotate(recept.hoek * Math.PI / 180);
      if (recept.draai) octx.rotate(recept.draai * Math.PI / 180);
    }
    octx.drawImage(bronImg, -bronImg.naturalWidth / 2, -bronImg.naturalHeight / 2);
    octx.restore();
    ctx.drawImage(offCanvas, k.x, k.y, k.w, k.h, 0, 0, cw, ch);
    if (!toonOrigineel && (recept.belichting || recept.contrast || recept.schaduwen || recept.lichte_delen || recept.verzadiging || recept.warmte)) {
      const id = ctx.getImageData(0, 0, cw, ch);
      pasKleur2D(id.data, recept);
      ctx.putImageData(id, 0, 0);
    }
  }

  // Test- en verificatiehulp: past de echte WebGL2-shader of echte pasKleur2D toe op een afbeelding.
  function tekenOpCanvas(img, rec, zonderGL = false) {
    const w = img.naturalWidth || img.width;
    const h = img.naturalHeight || img.height;
    const r = { ...NEUTRAAL_FOTO, ...(rec || {}) };
    const uit = document.createElement("canvas");
    uit.width = w;
    uit.height = h;
    if (!zonderGL) {
      const gc = document.createElement("canvas");
      gc.width = w;
      gc.height = h;
      const ctx = gc.getContext("webgl2", { preserveDrawingBuffer: true, premultipliedAlpha: false, antialias: false });
      if (ctx) {
        const vs = compileerShader(ctx, ctx.VERTEX_SHADER, VS_SRC);
        const fs = compileerShader(ctx, ctx.FRAGMENT_SHADER, FS_SRC);
        const prog = vs && fs ? ctx.createProgram() : null;
        if (prog) {
          ctx.attachShader(prog, vs);
          ctx.attachShader(prog, fs);
          ctx.linkProgram(prog);
          if (ctx.getProgramParameter(prog, ctx.LINK_STATUS)) {
            const buf = ctx.createBuffer();
            ctx.bindBuffer(ctx.ARRAY_BUFFER, buf);
            ctx.bufferData(ctx.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), ctx.STATIC_DRAW);
            const posLoc = ctx.getAttribLocation(prog, "a_pos");
            ctx.enableVertexAttribArray(posLoc);
            ctx.vertexAttribPointer(posLoc, 2, ctx.FLOAT, false, 0, 0);
            const tex = ctx.createTexture();
            ctx.bindTexture(ctx.TEXTURE_2D, tex);
            ctx.texParameteri(ctx.TEXTURE_2D, ctx.TEXTURE_WRAP_S, ctx.CLAMP_TO_EDGE);
            ctx.texParameteri(ctx.TEXTURE_2D, ctx.TEXTURE_WRAP_T, ctx.CLAMP_TO_EDGE);
            ctx.texParameteri(ctx.TEXTURE_2D, ctx.TEXTURE_MIN_FILTER, ctx.LINEAR);
            ctx.texParameteri(ctx.TEXTURE_2D, ctx.TEXTURE_MAG_FILTER, ctx.LINEAR);
            ctx.pixelStorei(ctx.UNPACK_FLIP_Y_WEBGL, false);
            ctx.texImage2D(ctx.TEXTURE_2D, 0, ctx.RGBA, ctx.RGBA, ctx.UNSIGNED_BYTE, img);
            ctx.viewport(0, 0, w, h);
            ctx.useProgram(prog);
            ctx.activeTexture(ctx.TEXTURE0);
            ctx.bindTexture(ctx.TEXTURE_2D, tex);
            ctx.uniform1i(ctx.getUniformLocation(prog, "u_tex"), 0);
            ctx.uniform1f(ctx.getUniformLocation(prog, "u_bel"), Math.pow(2, r.belichting || 0));
            ctx.uniform1f(ctx.getUniformLocation(prog, "u_con"), 1 + (r.contrast || 0));
            ctx.uniform1f(ctx.getUniformLocation(prog, "u_sch"), r.schaduwen || 0);
            ctx.uniform1f(ctx.getUniformLocation(prog, "u_lic"), r.lichte_delen || 0);
            ctx.uniform1f(ctx.getUniformLocation(prog, "u_ver"), 1 + (r.verzadiging || 0));
            ctx.uniform1f(ctx.getUniformLocation(prog, "u_war"), r.warmte || 0);
            ctx.uniform1f(ctx.getUniformLocation(prog, "u_hoek"), (r.hoek || 0) * Math.PI / 180);
            ctx.uniform1f(ctx.getUniformLocation(prog, "u_draai"), r.draai || 0);
            ctx.uniform4f(ctx.getUniformLocation(prog, "u_kader"), 0, 0, 1, 1);
            ctx.uniform2f(ctx.getUniformLocation(prog, "u_maat"), w, h);
            ctx.uniform1i(ctx.getUniformLocation(prog, "u_orig"), 0);
            ctx.drawArrays(ctx.TRIANGLE_STRIP, 0, 4);
            const octx = uit.getContext("2d", { willReadFrequently: true });
            octx.drawImage(gc, 0, 0);
            const los = ctx.getExtension("WEBGL_lose_context");
            if (los) los.loseContext();
            return uit;
          }
        }
        const los = ctx.getExtension("WEBGL_lose_context");
        if (los) los.loseContext();
      }
    }
    const octx = uit.getContext("2d", { willReadFrequently: true });
    octx.drawImage(img, 0, 0, w, h);
    const id = octx.getImageData(0, 0, w, h);
    pasKleur2D(id.data, r);
    octx.putImageData(id, 0, 0);
    return uit;
  }

  function tekenNu() {
    rafTeken = 0;
    if (!actief || soort !== "foto" || !doek || !bronImg || !recept) return;
    const { rotB, rotH, k } = doelMaten(recept, toonOrigineel);
    pasDoekMaat(k.w, k.h);
    if (origLabel) origLabel.hidden = !toonOrigineel;
    tekenKaderEl();

    if (gl && !glKapot) {
      if (doek.width !== k.w || doek.height !== k.h) {
        doek.width = k.w;
        doek.height = k.h;
      }
      gl.viewport(0, 0, k.w, k.h);
      gl.useProgram(glProg);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, glTex);
      gl.uniform1i(glLoc.tex, 0);
      gl.uniform1f(glLoc.bel, Math.pow(2, recept.belichting));
      gl.uniform1f(glLoc.con, 1 + recept.contrast);
      gl.uniform1f(glLoc.sch, recept.schaduwen || 0);
      gl.uniform1f(glLoc.lic, recept.lichte_delen || 0);
      gl.uniform1f(glLoc.ver, 1 + recept.verzadiging);
      gl.uniform1f(glLoc.war, recept.warmte);
      gl.uniform1f(glLoc.hoek, recept.hoek * Math.PI / 180);
      gl.uniform1f(glLoc.draai, recept.draai);
      gl.uniform4f(glLoc.kader, k.x / rotB, k.y / rotH, k.w / rotB, k.h / rotH);
      gl.uniform2f(glLoc.maat, rotB, rotH);
      gl.uniform1i(glLoc.orig, toonOrigineel ? 1 : 0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      return;
    }
    teken2D(rotB, rotH, k);
  }

  function planTeken() {
    planConcept();
    if (!rafTeken) rafTeken = requestAnimationFrame(tekenNu);
  }

  function bindSnijSlepen(laag, box) {
    laag.addEventListener("pointerdown", (e) => {
      if (!snijAan || !snijKader || !bronImg) return;
      const greepEl = e.target.closest(".bgreep");
      const inKader = e.target.closest("#b-kader");
      if (!greepEl && !inKader) return;
      e.preventDefault();
      e.stopPropagation();
      const mode = greepEl ? greepEl.dataset.greep : "verplaats";
      const start = { ...snijKader };
      const rect = laag.getBoundingClientRect();
      const sx = e.clientX, sy = e.clientY;
      const { rotB, rotH } = doelMaten(recept, false);
      const grens = veiligKader(rotB, rotH, recept.hoek);
      const R = ratioGetal(snijRatio, rotB, rotH);
      laag.setPointerCapture(e.pointerId);

      const beweeg = (m) => {
        const dx = rect.width ? (m.clientX - sx) / rect.width : 0;
        const dy = rect.height ? (m.clientY - sy) / rect.height : 0;
        if (mode === "verplaats") {
          snijKader = klemKader({ x: start.x + dx, y: start.y + dy, w: start.w, h: start.h }, grens);
          tekenKaderEl();
          return;
        }
        let x1 = start.x, y1 = start.y, x2 = start.x + start.w, y2 = start.y + start.h;
        if (mode.includes("w")) x1 = Math.max(grens.x, Math.min(x2 - 0.02, start.x + dx));
        if (mode.includes("e")) x2 = Math.min(grens.x + grens.w, Math.max(x1 + 0.02, start.x + start.w + dx));
        if (mode.includes("n")) y1 = Math.max(grens.y, Math.min(y2 - 0.02, start.y + dy));
        if (mode.includes("s")) y2 = Math.min(grens.y + grens.h, Math.max(y1 + 0.02, start.y + start.h + dy));
        if (R) {
          const nw = Math.max(0.02, x2 - x1);
          const nh = Math.max(0.02, y2 - y1);
          if (mode === "n" || mode === "s") {
            const doelW = Math.min(grens.w, (nh * rotH * R) / rotB);
            const cx = (x1 + x2) / 2;
            x1 = Math.max(grens.x, Math.min(grens.x + grens.w - doelW, cx - doelW / 2));
            x2 = x1 + doelW;
          } else {
            const doelH = Math.min(grens.h, (nw * rotB / R) / rotH);
            if (mode.includes("n")) y1 = Math.max(grens.y, y2 - doelH);
            else y2 = Math.min(grens.y + grens.h, y1 + doelH);
          }
        }
        snijKader = klemKader({ x: x1, y: y1, w: x2 - x1, h: y2 - y1 }, grens);
        tekenKaderEl();
      };
      const klaar = () => {
        laag.removeEventListener("pointermove", beweeg);
        laag.removeEventListener("pointerup", klaar);
        laag.removeEventListener("pointercancel", klaar);
        werkKnoppenBij();
      };
      laag.addEventListener("pointermove", beweeg);
      laag.addEventListener("pointerup", klaar);
      laag.addEventListener("pointercancel", klaar);
    });
  }

  function bouwDoek(zonderGL = false) {
    const podium = api.podium();
    const canvas = el("canvas", { id: "b-doek", class: "bdoek" });
    const grepen = ["nw", "n", "ne", "e", "se", "s", "sw", "w"].map((g) => el("div", { class: "bgreep", "data-greep": g }));
    const kd = el("div", { id: "b-kader", class: "bkader" },
      el("i", { class: "blijn v1" }), el("i", { class: "blijn v2" }),
      el("i", { class: "blijn h1" }), el("i", { class: "blijn h2" }),
      grepen);
    const laag = el("div", { class: "bkaderlaag", hidden: true }, kd);
    const box = el("div", { class: "bsnijlaag" }, canvas, laag);
    const label = el("span", { class: "boriglabel", hidden: true }, "Origineel");
    const wrap = el("div", { class: "bdoekwrap" }, box, label);
    gl = null; glProg = null; glTex = null; glLoc = null; glKapot = zonderGL;
    doek = canvas;
    doekBox = box;
    kaderLaag = laag;
    kaderEl = kd;
    origLabel = label;
    bindSnijSlepen(laag, kd);

    canvas.addEventListener("webglcontextlost", () => {
      if (doek === canvas) bouwDoek(true);            // alleen het doek van nu; een doek van een vorige foto telt niet
    });

    if (!zonderGL && !initGL(canvas)) return bouwDoek(true);   // een doek met kapotte WebGL kan geen 2D meer
    uploadBronNaarGL();
    vul(podium, wrap);
    tekenNu();
  }

  // ---------- Auto-verbeteren ----------
  // Afgesteld op echte foto's (goede foto's zelf donkerder en geler/blauwer gemaakt) en getest op foto's die daar niet bij zaten.
  // Alles loopt geleidelijk over, zodat twee bijna gelijke foto's bijna hetzelfde krijgen. Bij twijfel: niets doen.
  function berekenAutoVanPixels(data, w, h) {
    const n = w * h;
    const nul = { belichting: 0, contrast: 0, schaduwen: 0, lichte_delen: 0, warmte: 0 };
    if (!n) return nul;
    const klem = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
    const glij = (a, b, v) => { const t = klem((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };   // 0 bij a, 1 bij b
    const punt = (arr) => { const g = arr.sort(); return (q) => (g.length ? g[Math.floor(q * (g.length - 1) + 0.5)] : 0); };
    const lum = new Float32Array(n), kleur = new Float32Array(n);
    let licht = 0, nk = 0;
    for (let i = 0; i < n; i++) {
      const r = data[4 * i] / 255, g = data[4 * i + 1] / 255, b = data[4 * i + 2] / 255;
      const x = 0.2126 * r + 0.7152 * g + 0.0722 * b;
      lum[i] = x;
      if (x > 0.65) licht++;
      if (x > 0.12 && x < 0.92) kleur[nk++] = Math.log((r + 0.01) / (b + 0.01));     // boven 0 = geel, onder 0 = blauw
    }
    const P = punt(lum), K = punt(kleur.slice(0, nk));
    const p50 = P(0.5), p95 = P(0.95), p98 = P(0.98);

    // Donker met een paar felle punten = avond. Een te donkere dagfoto mist die punten, tegenlicht heeft een groot licht vlak.
    const avond = glij(0.34, 0.22, p50) * glij(0.32, 0.50, P(0.99)) * glij(0.20, 0.08, licht / n);

    // Belichting: het midden is donker, of het lichtste deel haalt lang geen wit. Nooit verder dan het lichtste deel toelaat.
    const ruimte = Math.log2(0.92 / Math.max(p98, 0.1));
    const donker = glij(0.36, 0.24, p50) * Math.max(0, Math.log2(0.42 / Math.max(p50, 0.04)));
    const dof = glij(0.82, 0.62, p98) * Math.max(0, Math.min(ruimte, Math.log2(0.50 / Math.max(p50, 0.04))));
    let belichting = klem(Math.min(Math.max(donker, dof), ruimte) * (1 - 0.8 * avond), 0, 0.9);

    // Schaduwen: wat daarna nog te donker is (tegenlicht). Lichte delen gaan dan iets terug.
    const m = p50 * 2 ** belichting;
    // Samen hooguit 1,3: verder komen ruis en JPEG-blokjes boven.
    const rest = Math.min(1.3 - belichting, glij(0.36, 0.20, m) * Math.max(0, Math.log2(0.40 / Math.max(m, 0.05))));
    const schaduwen = klem(rest / (1.4 * (1 - m) ** 2), 0, 0.8) * (1 - 0.75 * avond);
    const lichte_delen = -0.5 * glij(0.70, 0.92, p95 * 2 ** belichting) * glij(0.15, 0.5, schaduwen);

    // Warmte: alleen als bijna het hele beeld naar dezelfde kant trekt, en dan zoveel als de minst gekleurde delen.
    // Is zelfs dat sterk gekleurd, dan is het geen zweem maar het onderwerp (zonsondergang, zee). Warm licht is vaak sfeer: half.
    const laag = K(0.1), hoog = K(0.9);
    const zweem = laag > 0.05 ? laag - 0.05 : hoog < -0.05 ? hoog + 0.05 : 0;
    const warmte = -zweem / 0.36 * (zweem > 0 ? 0.5 : 1) * glij(0.42, 0.22, Math.abs(zweem)) * (1 - avond);

    // Niet meer uitgebeten pixels dan er al waren (hooguit 0,3 procentpunt erbij)
    const vol = (bel, con = 0) => {
      const f = 2 ** bel, mr = (1 + 0.18 * warmte) * f, mb = (1 - 0.18 * warmte) * f;
      let c = 0;
      for (let i = 0; i < n; i++) {
        const r = data[4 * i] / 255 * mr, g = data[4 * i + 1] / 255 * f, b = data[4 * i + 2] / 255 * mb;
        const x = klem(0.2126 * r + 0.7152 * g + 0.0722 * b, 0, 1);
        if ((Math.max(r, g, b) * 2 ** (1.4 * schaduwen * (1 - x) ** 2 + 0.65 * lichte_delen * x * x) - 0.5) * (1 + con) + 0.5 >= 254.5 / 255) c++;
      }
      return c / n;
    };
    let al = 0;
    for (let i = 0; i < n; i++) if (Math.max(data[4 * i], data[4 * i + 1], data[4 * i + 2]) >= 255) al++;
    while (belichting > 0 && vol(belichting) > al / n + 0.003) belichting = Math.max(0, belichting - 0.05);

    // Vlak of heiig: het donkerste 1% is grijs en alles ligt dicht bij elkaar. Zwart omlaag, wit blijft staan. Contrast alleen
    // maakt een heiige foto nog lichter (het draait om 0,5), dus belichting gaat mee. Egale lucht of dichte mist heeft geen randen: afblijven.
    let contrast = 0;
    const Y = new Float32Array(n);
    let randen = 0;
    const f0 = 2 ** belichting, fr = (1 + 0.18 * warmte) * f0, fb = (1 - 0.18 * warmte) * f0;
    for (let i = 0; i < n; i++) {
      const x = klem((0.2126 * data[4 * i] * fr + 0.7152 * data[4 * i + 1] * f0 + 0.0722 * data[4 * i + 2] * fb) / 255, 0, 1);
      Y[i] = Math.min(1, x * 2 ** (1.4 * schaduwen * (1 - x) ** 2 + 0.65 * lichte_delen * x * x));
    }
    for (let y = 1; y < h - 1; y++) {
      for (let x = 1; x < w - 1; x++) {
        const i = y * w + x, a = Y[i - w - 1], b = Y[i - w + 1], c = Y[i + w - 1], d = Y[i + w + 1];
        if (Math.hypot(b + 2 * Y[i + 1] + d - a - 2 * Y[i - 1] - c, c + 2 * Y[i + w] + d - a - 2 * Y[i - w] - b) > 0.04) randen++;
      }
    }
    const R = punt(Y), zwart = R(0.01), wit = R(0.99);
    let mate = 0.6 * glij(0.14, 0.28, zwart) * glij(0.80, 0.62, wit - zwart) * glij(0.06, 0.14, randen / n);
    for (; mate > 0.02; mate *= 0.8) {
      const z2 = zwart - mate * (zwart - 0.05), w2 = wit + mate * Math.max(0, 0.95 - wit);
      const c = klem(2 * ((w2 - z2) / Math.max(wit - zwart, 0.1) * zwart - z2), 0, 0.5);
      if (c < 0.05) break;
      const b = klem(belichting + Math.log2(((w2 - 0.5) / (1 + c) + 0.5) / wit), -0.6, 0.9);
      if (vol(b, c) > al / n + 0.003) continue;                                     // te veel uitgebeten: iets minder
      belichting = b;
      contrast = c;
      break;
    }

    const rond = (v) => (Math.abs(v) < 0.04 ? 0 : Number(v.toFixed(2)));
    return { belichting: rond(belichting), contrast: rond(contrast), schaduwen: rond(schaduwen), lichte_delen: rond(lichte_delen), warmte: rond(warmte) };
  }

  function berekenAutoVoorBeeld(img) {
    if (!img) return null;
    const nw = img.naturalWidth || img.width;
    const nh = img.naturalHeight || img.height;
    if (!nw || !nh) return null;
    const maxZ = 256;
    const s = Math.min(1, maxZ / Math.max(nw, nh));
    const w = Math.max(1, Math.round(nw * s));
    const h = Math.max(1, Math.round(nh * s));
    const c = document.createElement("canvas");
    c.width = w; c.height = h;
    const ctx = c.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(img, 0, 0, w, h);
    const data = ctx.getImageData(0, 0, w, h).data;
    return berekenAutoVanPixels(data, w, h);
  }

  function berekenAuto() {
    return berekenAutoVoorBeeld(bronImg);
  }

  // ---------- Video bewerken (Taak 7) ----------
  function pasVideoDraaiToe() {
    if (!videoEl || !recept) return;
    const p = api.podium();
    const d = ((recept.draai % 360) + 360) % 360;
    let s = 1;
    if (d % 180 && p && p.clientWidth && p.clientHeight && videoEl.clientWidth && videoEl.clientHeight) {
      s = Math.min(p.clientWidth / videoEl.clientHeight, p.clientHeight / videoEl.clientWidth);
    }
    videoEl.style.transform = d ? `rotate(${d}deg) scale(${s})` : "";
  }

  function werkVideoVoorbeeldBij() {
    if (!videoEl || !recept) return;
    videoEl.muted = !!recept.stil || !!(api.volume && api.volume().mute);
    pasVideoDraaiToe();
    werkKnipBalkBij();
  }

  function werkKnipBalkBij() {
    if (soort !== "video" || !recept) return;
    planConcept();
    const d = videoEl && isFinite(videoEl.duration) && videoEl.duration > 0 ? videoEl.duration : 0;
    const van = recept.van || 0;
    const tot = recept.tot != null ? recept.tot : d;
    const bereik = document.getElementById("b-knip-bereik");
    const gVan = document.getElementById("b-knip-van");
    const gTot = document.getElementById("b-knip-tot");
    const kop = document.getElementById("b-knip-kop");
    const tVan = document.getElementById("b-tijd-van");
    const tTot = document.getElementById("b-tijd-tot");
    const info = document.getElementById("b-knip-info");
    const stilKnop = document.getElementById("b-stil");
    if (d > 0 && bereik && gVan && gTot) {
      const fVan = Math.max(0, Math.min(1, van / d));
      const fTot = Math.max(fVan, Math.min(1, tot / d));
      bereik.style.left = (fVan * 100) + "%";
      bereik.style.width = ((fTot - fVan) * 100) + "%";
      gVan.style.left = (fVan * 100) + "%";
      gTot.style.left = (fTot * 100) + "%";
    }
    if (d > 0 && kop && videoEl) {
      kop.style.left = Math.max(0, Math.min(100, (videoEl.currentTime / d) * 100)) + "%";
    }
    const weg1 = document.getElementById("b-knip-weg1"), weg2 = document.getElementById("b-knip-weg2");
    if (d > 0 && weg1 && weg2) { weg1.style.width = Math.max(0, van / d) * 100 + "%"; weg2.style.width = Math.max(0, 1 - tot / d) * 100 + "%"; }
    const nu = document.getElementById("b-tijd-nu"), blijft = document.getElementById("b-tijd-blijft"), speel = document.getElementById("b-speel");
    if (nu && videoEl) nu.textContent = tijdTiende(videoEl.currentTime || 0);
    if (blijft) blijft.textContent = d > 0 ? (van > 0 || recept.tot != null ? `Blijft over: ${tijdTiende(tot - van)}` : `Duur: ${tijdTiende(d)}`) : "";
    if (speel && videoEl && speel.dataset.stand !== String(videoEl.paused)) { speel.dataset.stand = String(videoEl.paused); speel.replaceChildren(icoon(videoEl.paused ? "speel" : "pauze", 20)); }
    if (tVan) tVan.textContent = "Begin: " + tijdTiende(van);
    if (tTot) tTot.textContent = "Eind: " + (recept.tot != null ? tijdTiende(recept.tot) : (d > 0 ? tijdTiende(d) : "–"));
    if (info) {
      info.textContent = videoKnipTekst;
      info.hidden = !videoKnipTekst;
    }
    if (stilKnop) stilKnop.setAttribute("aria-pressed", String(!!recept.stil));
  }

  // Zonder kwaliteitsverlies knippen kan alleen op vaste punten. De greep schuift daarom naar dat punt: wat je ziet is wat je krijgt.
  async function haalKnipPunt(pad, sec, bijOpenen = false) {
    const tok = ++knipTok;
    if (!sec || sec <= 0) {
      videoKnipTekst = "";
      werkKnipBalkBij();
      return;
    }
    try {
      const r = await API.get("/api/kijk/bewerk/knip?pad=" + encodeURIComponent(pad) + "&t=" + encodeURIComponent(sec));
      if (tok !== knipTok || !actief || soort !== "video") return;
      if (!recept || recept.van !== sec) return;                       // intussen alweer verzet
      const vast = r.t < 0.02 ? null : Number((r.t + 0.004).toFixed(3));   // net ná het punt: afronden mag hem niet een punt eerder zetten
      if (Math.abs(r.t - sec) > 0.006) {
        if (bijOpenen) geladenRecept = { ...geladenRecept, van: vast };
        recept = { ...recept, van: vast };
        if (videoEl && videoEl.paused) videoEl.currentTime = vast || 0;
      }
      videoKnipTekst = !bijOpenen && Math.abs(r.t - sec) > 0.15 ? `Begin staat op ${tijdTiende(r.t)}, het dichtstbijzijnde punt waar knippen geen kwaliteit kost` : "";
      werkKnipBalkBij(); werkKnoppenBij();
    } catch (e) {
      if (tok !== knipTok) return;
      videoKnipTekst = "";
      werkKnipBalkBij();
      api.toast(e.message || "Knippunt bepalen lukte niet");
    }
  }

  function zetVideoVan(sec) {
    if (soort !== "video" || !recept) return;
    const t = Math.max(0, Number(sec.toFixed(3)));
    if (recept.tot != null && t >= recept.tot) {
      api.toast("Begin moet voor het eind liggen");
      return;
    }
    zetStap({ ...recept, van: t > 0 ? t : null });
    haalKnipPunt(actiefPad, t);
  }

  function zetVideoTot(sec) {
    if (soort !== "video" || !recept) return;
    const d = videoEl && isFinite(videoEl.duration) ? videoEl.duration : 0;
    const t = Math.max(0, Number(sec.toFixed(3)));
    if (t <= (recept.van || 0)) {
      api.toast("Eind moet na het begin liggen");
      return;
    }
    const nieuwTot = d > 0 && t >= d - 0.05 ? null : t;
    zetStap({ ...recept, tot: nieuwTot });
  }

  function wisselStil() {
    if (soort !== "video" || !recept) return;
    zetStap({ ...recept, stil: !recept.stil });
  }

  async function slaBeeldOp() {
    if (soort !== "video" || !videoEl || !actiefPad) return;
    const knop = document.getElementById("b-frame");
    if (knop) knop.disabled = true;
    try {
      await API.post("/api/kijk/bewerk/frame", { pad: actiefPad, t: videoEl.currentTime || 0 });
      await api.herlaadMap(actiefPad);
      api.toast("Beeld opgeslagen · Ctrl+Z = terug");
    } catch (e) {
      api.toast(e.message || "Beeld opslaan lukte niet");
    } finally {
      if (knop) knop.disabled = false;
    }
  }

  function stopVideoLus() {
    if (videoRaf) { cancelAnimationFrame(videoRaf); videoRaf = 0; }
  }

  function startVideoLus() {
    stopVideoLus();
    const stap = () => {
      if (!actief || soort !== "video" || !videoEl || videoEl.paused || !videoEl.isConnected) {
        videoRaf = 0;
        return;
      }
      if (recept && recept.tot != null && videoEl.currentTime >= recept.tot) {
        videoEl.pause();
        videoEl.currentTime = recept.tot;
        werkKnipBalkBij();
        videoRaf = 0;
        return;
      }
      werkKnipBalkBij();
      videoRaf = requestAnimationFrame(stap);
    };
    videoRaf = requestAnimationFrame(stap);
  }

  function bouwVideoPodium(pad, tok) {
    const podium = api.podium();
    const doos = el("div", { class: "kvideo" });
    let kapot = false;

    const maakEl = (nieuw) => {
      const v = el("video", {
        preload: "metadata",
        src: bronUrl(pad) + (nieuw ? "&v=" + Date.now() : api.versieVraag(pad)),
      });
      videoEl = v;
      const vol = api.volume ? api.volume() : { v: 1, mute: false };
      v.volume = vol.v;
      v.muted = !!vol.mute || !!(recept && recept.stil);
      v.addEventListener("error", () => { api.zetLader(false); mislukt(); });
      v.addEventListener("waiting", () => api.zetLader(true));
      v.addEventListener("canplay", () => api.zetLader(false));
      v.addEventListener("loadedmetadata", () => {
        api.zetLader(false);
        if (v.videoWidth === 0) return mislukt();
        if (recept && recept.van) v.currentTime = recept.van;
        werkVideoVoorbeeldBij();
        tekenFilmpje(pad, tok);
      });
      v.addEventListener("play", () => {
        // alleen het stuk dat blijft wordt afgespeeld
        if (recept && (v.currentTime < (recept.van || 0) - 0.05 || (recept.tot != null && v.currentTime >= recept.tot - 0.05))) v.currentTime = recept.van || 0;
        startVideoLus();
      });
      v.addEventListener("pause", () => { stopVideoLus(); werkKnipBalkBij(); });
      v.addEventListener("ended", () => { stopVideoLus(); werkKnipBalkBij(); });
      v.addEventListener("timeupdate", () => {
        if (recept && recept.tot != null && !v.paused && v.currentTime >= recept.tot) {
          v.pause();
          v.currentTime = recept.tot;
        }
        werkKnipBalkBij();
      });
      v.addEventListener("seeked", werkKnipBalkBij);
      v.addEventListener("click", wisselSpelen);
      return v;
    };

    const mislukt = () => {
      if (kapot) return; kapot = true;
      const balk = el("i"), meter = el("div", { class: "kbalk", hidden: true }, balk);
      const knop = el("button", { id: "omzetten", class: "knop hoofd", type: "button" }, "Omzetten (eenmalig)");
      const regel = el("p", {}, "Deze video kan dit venster niet direct afspelen.");
      const fout = (t) => { regel.textContent = t; knop.hidden = false; meter.hidden = true; };
      knop.addEventListener("click", async () => {
        knop.hidden = true; meter.hidden = false; regel.textContent = "Omzetten…"; balk.style.width = "0%";
        try { await API.post("/api/kijk/omzetten", { pad, bewerk: true }); } catch (e) { return fout("Omzetten lukte niet."); }
        const tik = async () => {
          if (tok !== sessieId || !actief) return;
          try {
            const s = (await API.get("/api/kijk/video?bewerk=1&pad=" + encodeURIComponent(pad))).omzet || {};
            if (tok !== sessieId || !actief) return;
            if (s.fase === "klaar") { kapot = false; doos.replaceChildren(maakEl(true)); return; }
            if (s.fase === "fout") return fout("Omzetten lukte niet.");
            balk.style.width = (s.procent || 0) + "%"; regel.textContent = `Omzetten… ${s.procent || 0}%`;
          } catch (e) { /* volgende seconde opnieuw */ }
          setTimeout(tik, 1000);
        };
        setTimeout(tik, 1000);
      });
      doos.replaceChildren(el("div", { class: "kfout" }, regel, knop, meter));
    };

    doos.append(maakEl(false));
    vul(podium, doos);
  }

  function bindKnipBalk(balk) {
    balk.addEventListener("pointerdown", (e) => {
      if (!videoEl || !isFinite(videoEl.duration) || videoEl.duration <= 0) return;
      const gVan = e.target.closest("#b-knip-van");
      const gTot = e.target.closest("#b-knip-tot");
      const d = videoEl.duration;
      const rect = balk.getBoundingClientRect();
      const tijdBij = (cx) => rect.width ? Math.max(0, Math.min(d, ((cx - rect.left) / rect.width) * d)) : 0;
      e.preventDefault();
      balk.setPointerCapture(e.pointerId);
      if (!gVan && !gTot) {                                  // ergens anders: spoelen, ook slepend
        const speelde = !videoEl.paused;
        videoEl.pause();
        const spoel = (m) => { videoEl.currentTime = tijdBij(m.clientX); werkKnipBalkBij(); };
        const los = () => { balk.removeEventListener("pointermove", spoel); balk.removeEventListener("pointerup", los); balk.removeEventListener("pointercancel", los); if (speelde) videoEl.play().catch(() => {}); };
        spoel(e);
        balk.addEventListener("pointermove", spoel); balk.addEventListener("pointerup", los); balk.addEventListener("pointercancel", los);
        return;
      }
      videoEl.pause();
      const isVan = !!gVan;
      const beginStaat = maakSnapshot();
      const beweeg = (m) => {
        const t = Number(tijdBij(m.clientX).toFixed(3));
        if (isVan) {
          const maxVan = (recept.tot != null ? recept.tot : d) - 0.1;
          recept = { ...recept, van: Math.max(0, Math.min(maxVan, t)) || null };
          videoEl.currentTime = recept.van || 0;
        } else {
          const minTot = (recept.van || 0) + 0.1;
          const nt = Math.max(minTot, Math.min(d, t));
          recept = { ...recept, tot: nt >= d - 0.05 ? null : nt };
          videoEl.currentTime = nt;
        }
        werkKnipBalkBij();
      };
      const klaar = () => {
        balk.removeEventListener("pointermove", beweeg);
        balk.removeEventListener("pointerup", klaar);
        balk.removeEventListener("pointercancel", klaar);
        if (!gelijk(beginStaat.recept, recept)) {
          stapel.push(beginStaat);
          herstelStapel = [];
          if (isVan) haalKnipPunt(actiefPad, recept.van || 0);
          werkKnoppenBij();
        }
      };
      balk.addEventListener("pointermove", beweeg);
      balk.addEventListener("pointerup", klaar);
      balk.addEventListener("pointercancel", klaar);
    });
  }

  function zetSleepSchuif(aan) {
    const g = api && api.groot ? api.groot() : null;
    if (g) g.classList.toggle("sleept-schuif", !!aan);
  }

  // 30 dec: afspelen, tijd en knippen in één brede tijdlijn onder de video, met beeldjes erin
  function tekenTijdlijn() {
    const gb = api.gereedschap();
    const rond = (id, naam, label, doe) => el("button", { id, class: "knop krond", type: "button", "aria-label": label, title: label, onclick: doe }, icoon(naam, 20));
    const balk = el("div", { id: "b-knip", class: "bknip" },
      el("canvas", { id: "b-knip-film", class: "bknip-film", "aria-hidden": "true" }),
      el("div", { id: "b-knip-weg1", class: "bknip-weg" }), el("div", { id: "b-knip-weg2", class: "bknip-weg" }),
      el("div", { id: "b-knip-bereik", class: "bknip-bereik" }),
      el("div", { id: "b-knip-kop", class: "bknip-kop" }),
      el("div", { id: "b-knip-van", class: "bknip-greep", title: "Sleep het begin" }),
      el("div", { id: "b-knip-tot", class: "bknip-greep", title: "Sleep het eind" }));
    bindKnipBalk(balk);
    gb.hidden = false;
    vul(gb, el("div", { class: "btijdlijn" },
      el("div", { class: "btijdrij" },
        rond("b-speel", "speel", "Afspelen of pauzeren (spatie)", wisselSpelen),
        rond("b-stap-terug", "terug", "Eén beeld terug (,)", () => stapBeeld(-1)),
        rond("b-stap-verder", "verder", "Eén beeld verder (.)", () => stapBeeld(1)),
        el("span", { id: "b-tijd-nu", class: "btijd-nu" }, "0:00,0"),
        el("span", { id: "b-tijd-blijft", class: "btijd-blijft" }),
        el("button", { class: "knop", type: "button", id: "b-van", title: "De video begint bij dit beeld ([)", onclick: () => { if (videoEl) zetVideoVan(videoEl.currentTime || 0); } }, "Begin hier"),
        el("button", { class: "knop", type: "button", id: "b-tot", title: "De video eindigt bij dit beeld (])", onclick: () => { if (videoEl) zetVideoTot(videoEl.currentTime || 0); } }, "Eind hier")),
      balk,
      el("div", { class: "bknip-tijden" }, el("span", { id: "b-tijd-van" }, "Begin: 0:00,0"),
        el("span", { id: "b-knip-info", class: "bknip-info", hidden: true }, videoKnipTekst), el("span", { id: "b-tijd-tot" }, "Eind: –"))));
  }

  function wisselSpelen() {
    if (!videoEl) return;
    if (videoEl.paused) videoEl.play().catch(() => {}); else videoEl.pause();
  }
  function stapBeeld(n) {
    if (!videoEl) return;
    videoEl.pause();
    videoEl.currentTime = Math.max(0, Math.min(videoEl.duration || 0, videoEl.currentTime + n / 30));
  }

  // Beeldjes in de tijdlijn, één voor één uit een tweede (onzichtbare) speler. Lukt het niet, dan blijft de balk gewoon leeg.
  async function tekenFilmpje(pad, tok) {
    const doekje = document.getElementById("b-knip-film"), v = videoEl;
    if (!doekje || !v || !v.videoWidth || !isFinite(v.duration)) return;
    const h = doekje.clientHeight, b = doekje.clientWidth, dpr = Math.min(2, devicePixelRatio || 1);
    if (!h || !b) return;
    doekje.width = b * dpr; doekje.height = h * dpr;
    const ctx = doekje.getContext("2d"), n = Math.max(5, Math.min(18, Math.round(b / (h * Math.max(.6, v.videoWidth / v.videoHeight))))), vak = doekje.width / n;
    const bron = document.createElement("video");
    bron.muted = true; bron.preload = "auto"; bron.src = v.currentSrc || v.src;
    const wacht = (naam) => new Promise((ja, nee) => {
      const klok = setTimeout(() => nee(new Error("traag")), 6000);
      bron.addEventListener(naam, () => { clearTimeout(klok); ja(); }, { once: true });
      bron.addEventListener("error", () => { clearTimeout(klok); nee(new Error("fout")); }, { once: true });
    });
    try {
      await wacht("loadeddata");
      for (let i = 0; i < n && tok === sessieId && doekje.isConnected; i++) {
        const klaar = wacht("seeked");
        bron.currentTime = Math.min(v.duration - .05, ((i + .5) / n) * v.duration);
        await klaar;
        const s = Math.max(vak / bron.videoWidth, doekje.height / bron.videoHeight), w = bron.videoWidth * s, hh = bron.videoHeight * s;
        ctx.save(); ctx.beginPath(); ctx.rect(i * vak, 0, vak, doekje.height); ctx.clip();
        ctx.drawImage(bron, i * vak + (vak - w) / 2, (doekje.height - hh) / 2, w, hh); ctx.restore();
      }
    } catch (e) { /* zonder beeldjes werkt knippen ook */ }
    finally { bron.removeAttribute("src"); bron.load(); }
  }

  function tekenVideoPaneel() {
    const paneel = api.paneel();
    tekenTijdlijn();
    vul(paneel, paneelKop("Video bewerken"),
      el("div", { class: "bsectie bkeuzes" },
        el("button", { class: "knop bknop-breed", type: "button", id: "b-draai", title: "90° rechtsom draaien (R)", onclick: doeDraai }, icoon("draai", 18), "Draaien"),
        el("button", { class: "knop bknop-breed", type: "button", id: "b-stil", "aria-pressed": String(!!recept.stil), title: "Het geluid uit de video halen", onclick: wisselStil }, icoon("stil", 18), "Geluid eruit"),
        el("button", { class: "knop bknop-breed", type: "button", id: "b-frame", title: "Dit beeld als losse foto opslaan", onclick: slaBeeldOp }, icoon("beeld", 18), "Dit beeld als foto"),
        el("button", { class: "knop bknop-breed", type: "button", id: "b-origineel", onclick: doeOrigineel }, "Terug naar origineel")),
      el("p", { class: "bhint" }, "Inkorten doe je onder de video: sleep de oranje randen, of zet het beeld goed en klik Begin hier of Eind hier."));
    werkPaneelBij();
    werkKnipBalkBij();
  }

  // ---------- Paneel & schuifjes ----------
  function paneelKop(titel) {
    const paneel = api.paneel();
    return el("div", { class: "bkop" }, el("h3", {}, titel), el("div", { class: "bkop-acties" },
      el("button", { class: "knop stil krond bklap", id: "b-klap", type: "button", "aria-label": "Paneel in- of uitklappen", title: "Paneel in- of uitklappen",
        onclick: () => paneel.classList.toggle("ingeklapt") }, icoon("omlaag", 18))));
  }

  // 30 dec: Ongedaan, Opnieuw, Annuleren en Opslaan in de bovenbalk
  const veranderd = () => !!(recept && geladenRecept) && (!gelijk(recept, geladenRecept) || (snijAan && snijKader && JSON.stringify(snijKader) !== snijBegin));
  function werkKnoppenBij() {
    const k = (id) => document.getElementById(id), ja = actief && veranderd();
    if (!k("b-klaar")) return;
    k("b-ongedaan").disabled = !stapel.length && sleepBegin === null;
    k("b-opnieuw").disabled = !herstelStapel.length;
    k("b-annuleer").classList.toggle("onzichtbaar", !ja);
    k("b-klaar").classList.toggle("hoofd", ja);
    k("b-klaar").lastChild.textContent = ja ? "Opslaan" : "Sluiten";
  }
  function klaar() {
    const ja = veranderd();
    verlaat(); api.heropenGroot();
    if (ja) api.toast("Opgeslagen · Ctrl+Z = terug");
  }
  function annuleer() {                                     // terug naar hoe hij was toen je hem opende
    if (!actief || !geladenRecept) return;
    snijAan = false; snijKader = null; sleepBegin = null;
    recept = kloon(geladenRecept);
    verlaat(); api.heropenGroot();
    api.toast("Niets veranderd");
  }

  function werkPaneelBij() {
    planConcept();
    werkKnoppenBij();
    const p = api.paneel();
    if (!p || p.hidden || !recept) return;
    if (soort === "foto") {
      for (const s of SCHUIVEN) {
        const inp = document.getElementById(s.id);
        const lbl = document.getElementById(s.id + "-w");
        if (inp) inp.value = String(recept[s.sleutel]);
        if (lbl) lbl.textContent = s.fmt(recept[s.sleutel]);
      }
      const autoKnop = document.getElementById("b-auto");
      if (autoKnop) {
        autoKnop.setAttribute("aria-pressed", String(autoStaat.aan));
        autoKnop.className = (!snijAan && autoStaat.aan) ? "knop hoofd bauto-knop" : "knop bauto-knop";
      }
      const stVak = document.getElementById("b-sterkte-vak");
      const stInp = document.getElementById("b-sterkte");
      const stLbl = document.getElementById("b-sterkte-w");
      if (stVak) stVak.hidden = !autoStaat.aan;
      if (stInp) stInp.value = String(autoStaat.sterkte);
      if (stLbl) stLbl.textContent = String(Math.round(autoStaat.sterkte));
    } else {
      werkVideoVoorbeeldBij();
    }
    const orig = document.getElementById("b-origineel");
    if (orig) {
      const gewijzigd = !isNeutraal(recept, soort);
      if (origineelWeg) {
        orig.disabled = true;
        orig.title = "Het origineel staat niet meer in de quarantaine";
      } else {
        orig.disabled = !kanTerug && !gewijzigd;
        orig.title = "Terug naar origineel (Shift+R)";
      }
    }
    const origToon = document.getElementById("b-orig-toon");
    if (origToon) {
      origToon.textContent = toonOrigineel ? "Bewerkt tonen" : "Origineel tonen";
      origToon.setAttribute("aria-pressed", String(toonOrigineel));
    }
  }

  function zetStap(nieuw, nieuwAuto) {
    const doelAuto = nieuwAuto !== undefined ? kloonAuto(nieuwAuto) : kloonAuto(autoStaat);
    if (gelijk(nieuw, recept) && gelijk(doelAuto, autoStaat)) return;
    stapel.push(maakSnapshot());
    herstelStapel = [];
    recept = nieuw;
    autoStaat = doelAuto;
    werkPaneelBij();
    if (soort === "foto") planTeken();
  }

  function tekenGereedschap() {
    const gb = api.gereedschap ? api.gereedschap() : null;
    if (!gb) return;
    if (soort !== "foto" || !actief) { gb.hidden = true; vul(gb); return; }
    gb.hidden = false;
    vul(gb,
      el("button", { class: "knop", type: "button", id: "b-tab-licht", "aria-pressed": String(!snijAan), title: "Licht en kleur", onclick: () => { if (snijAan) stopSnijden(true); } }, icoon("bewerk", 20), "Licht en kleur"),
      el("button", { class: "knop", type: "button", id: "b-snij", "aria-pressed": String(snijAan), title: "Bijsnijden (C)", onclick: () => { if (!snijAan) startSnijden(); } }, icoon("snij", 20), "Bijsnijden"),
      el("button", { class: "knop", type: "button", id: "b-draai", title: "90° rechtsom draaien (R)", onclick: doeDraai }, icoon("draai", 20), "Draaien"),
      el("button", { class: "knop", type: "button", id: "b-orig-toon", "aria-pressed": String(toonOrigineel), title: "Origineel tonen (\\)", onclick: () => { toonOrigineel = !toonOrigineel; werkPaneelBij(); planTeken(); } }, toonOrigineel ? "Bewerkt tonen" : "Origineel tonen"));
  }

  function bouwAutoBlok() {
    const autoKnop = el("button", {
      class: (!snijAan && autoStaat.aan) ? "knop hoofd bauto-knop" : "knop bauto-knop",
      type: "button",
      id: "b-auto",
      "aria-pressed": String(autoStaat.aan),
      title: "Automatisch verbeteren aan/uit (A)",
      onclick: doeAuto,
    }, icoon("auto", 18), "Auto");

    const stWaarde = el("span", { class: "bwaarde", id: "b-sterkte-w" }, String(Math.round(autoStaat.sterkte)));
    const stInp = el("input", {
      id: "b-sterkte",
      type: "range",
      min: "0",
      max: "100",
      step: "1",
      value: String(autoStaat.sterkte),
      onpointerdown: () => zetSleepSchuif(true),
      onpointerup: () => zetSleepSchuif(false),
      onpointercancel: () => zetSleepSchuif(false),
      onblur: () => zetSleepSchuif(false),
      oninput: () => {
        if (!autoStaat.aan || !autoStaat.basis || !autoStaat.doel) return;
        if (sleepBegin === null) sleepBegin = maakSnapshot();
        const v = Math.max(0, Math.min(100, Number(stInp.value)));
        const f = v / 100;
        const nieuwR = { ...recept };
        for (const k of AUTO_VELDEN) {
          nieuwR[k] = Number((autoStaat.basis[k] + (autoStaat.doel[k] - autoStaat.basis[k]) * f).toFixed(2));
        }
        recept = nieuwR;
        autoStaat = { ...autoStaat, sterkte: v };
        stWaarde.textContent = String(Math.round(v));
        for (const s of SCHUIVEN) {
          if (!AUTO_VELDEN.includes(s.sleutel)) continue;
          const inp = document.getElementById(s.id);
          const lbl = document.getElementById(s.id + "-w");
          if (inp) inp.value = String(recept[s.sleutel]);
          if (lbl) lbl.textContent = s.fmt(recept[s.sleutel]);
        }
        planTeken();
      },
      onchange: () => {
        zetSleepSchuif(false);
        if (sleepBegin !== null && (!gelijk(sleepBegin.recept, recept) || !gelijk(sleepBegin.auto, autoStaat))) {
          stapel.push(sleepBegin);
          herstelStapel = [];
        }
        sleepBegin = null;
        werkPaneelBij();
      },
    });
    const stVak = el("div", { class: "bschuif", id: "b-sterkte-vak", hidden: !autoStaat.aan },
      el("label", { for: "b-sterkte" }, el("span", {}, "Sterkte"), stWaarde),
      stInp);
    return el("div", { class: "bauto-blok" }, autoKnop, stVak);
  }

  function tekenFotoPaneel() {
    const paneel = api.paneel();
    const g = api.groot ? api.groot() : null;
    if (g) g.classList.toggle("snij-actief", snijAan);
    const kop = paneelKop(snijAan ? "Bijsnijden" : "Licht en kleur");

    // Rechtzetten hoort bij Bijsnijden; de rest bij Licht en kleur
    const schuiven = SCHUIVEN.filter((s) => (s.sleutel === "hoek") === snijAan).map((s) => {
      const waarde = el("span", { class: "bwaarde", id: s.id + "-w" }, s.fmt(recept[s.sleutel]));
      const inp = el("input", {
        id: s.id,
        type: "range",
        min: String(s.min),
        max: String(s.max),
        step: String(s.stap),
        value: String(recept[s.sleutel]),
        onpointerdown: () => zetSleepSchuif(true),
        onpointerup: () => zetSleepSchuif(false),
        onpointercancel: () => zetSleepSchuif(false),
        onblur: () => zetSleepSchuif(false),
        oninput: () => {
          if (sleepBegin === null) sleepBegin = maakSnapshot();
          const v = Number(inp.value);
          recept = { ...recept, [s.sleutel]: v };
          if (autoStaat.aan) {
            autoStaat = leegAuto();
            const autoKnop = document.getElementById("b-auto");
            if (autoKnop) { autoKnop.setAttribute("aria-pressed", "false"); autoKnop.className = "knop bauto-knop"; }
            const stVak = document.getElementById("b-sterkte-vak");
            if (stVak) stVak.hidden = true;
          }
          if (s.sleutel === "hoek") recept.uitsnede = klemUitsnede(sleepBegin.recept.uitsnede, v);
          if (s.sleutel === "hoek" && snijAan && snijKader && bronImg) {
            const { rotB, rotH } = doelMaten(recept, false);
            snijKader = klemKader(snijKader, veiligKader(rotB, rotH, v));
          }
          waarde.textContent = s.fmt(v);
          planTeken();
        },
        onchange: () => {
          zetSleepSchuif(false);
          if (sleepBegin !== null && (!gelijk(sleepBegin.recept, recept) || !gelijk(sleepBegin.auto, autoStaat))) {
            stapel.push(sleepBegin);
            herstelStapel = [];
          }
          sleepBegin = null;
          werkPaneelBij();
        },
        ondblclick: () => {
          sleepBegin = null;
          zetStap({ ...recept, [s.sleutel]: 0 }, autoStaat.aan ? leegAuto() : autoStaat);
          planTeken();
        },
      });
      return el("div", { class: "bschuif" },
        el("label", { for: s.id }, el("span", {}, s.label), waarde),
        inp);
    });

    const snijSectie = snijAan ? el("div", { class: "bsectie", id: "b-snijpaneel" },
      el("div", { class: "bratioknoppen", role: "group", "aria-label": "Verhouding" },
        RATIOS.map((rt) => el("button", {
          class: "knop",
          type: "button",
          "data-ratio": rt.key,
          "aria-pressed": String(snijRatio === rt.key),
          onclick: () => zetSnijRatio(rt.key),
        }, rt.label))),
      schuiven,
      el("div", { class: "bknoppen" },
        el("button", { class: "knop hoofd", type: "button", id: "b-snij-ok", title: "Toepassen (Enter)", onclick: () => stopSnijden(true) }, "Toepassen"),
        el("button", { class: "knop", type: "button", id: "b-snij-ann", title: "Annuleren (Esc)", onclick: () => stopSnijden(false) }, "Annuleren"))) : null;

    const terug = el("button", {
      class: "knop bknop-breed",
      type: "button",
      id: "b-origineel",
      onclick: doeOrigineel,
    }, "Terug naar origineel");

    const hint = el("p", { class: "bhint" }, snijAan
      ? "Sleep het kader of de grepen. Enter bevestigt, Esc annuleert."
      : "Houd \\ ingedrukt voor het origineel. Dubbelklik op een schuif voor 0.");

    vul(paneel, kop, snijSectie || el("div", { class: "bsectie" }, bouwAutoBlok(), schuiven), terug, hint);
    tekenGereedschap();
    werkPaneelBij();
  }

  function startSnijden() {
    if (soort !== "foto" || !bronImg || !recept) return;
    snijAan = true;
    snijRatio = "vrij";
    const { rotB, rotH } = doelMaten(recept, false);
    const grens = veiligKader(rotB, rotH, recept.hoek);
    snijKader = recept.uitsnede ? klemKader(recept.uitsnede, grens) : { ...grens };
    snijBegin = JSON.stringify(snijKader);
    tekenFotoPaneel();
    tekenNu();
  }

  function stopSnijden(bewaar) {
    if (!snijAan) return;
    const nieuwKader = snijKader && JSON.stringify(snijKader) !== snijBegin ? { ...snijKader } : null;       // niets versleept: niets veranderd
    snijAan = false;
    snijKader = null;
    if (bewaar && nieuwKader) {
      const { rotB, rotH } = doelMaten(recept, false);
      const g = veiligKader(rotB, rotH, recept.hoek);
      const vol = nieuwKader.w > g.w - 0.001 && nieuwKader.h > g.h - 0.001;      // hele beeld: geen uitsnede nodig
      zetStap({ ...recept, uitsnede: vol ? null : nieuwKader });
    }
    tekenFotoPaneel();
    tekenNu();
  }

  function zetSnijRatio(key) {
    if (!snijAan || !bronImg || !recept) return;
    snijRatio = key;
    const { rotB, rotH } = doelMaten(recept, false);
    const grens = veiligKader(rotB, rotH, recept.hoek);
    if (key !== "vrij") snijKader = klemKader(kaderMetRatio(key, rotB, rotH, grens), grens);
    tekenFotoPaneel();
    tekenNu();
  }

  function doeAuto() {
    if (soort !== "foto" || !recept) return;
    if (autoStaat.aan) {
      const terug = { ...recept };
      if (autoStaat.basis) {
        for (const k of AUTO_VELDEN) terug[k] = autoStaat.basis[k];
      }
      zetStap(terug, leegAuto());
      return;
    }
    const a = berekenAuto();
    if (!a) return;
    if (AUTO_VELDEN.every((k) => !a[k])) { api.toast("Auto: deze foto is al goed"); return; }   // eigen schuiven blijven dan staan
    const basis = {};
    const doel = {};
    const nieuw = { ...recept };
    for (const k of AUTO_VELDEN) {
      basis[k] = recept[k];
      doel[k] = a[k];
      nieuw[k] = a[k];
    }
    zetStap(nieuw, { aan: true, sterkte: 100, basis, doel });
  }

  function doeDraai() {
    if (!recept) return;
    const nieuwDraai = (recept.draai + 90) % 360;
    if (snijAan && snijKader) snijKader = draaiUitsnede(snijKader);
    const nieuw = soort === "foto"
      ? { ...recept, draai: nieuwDraai, uitsnede: draaiUitsnede(recept.uitsnede) }
      : { ...recept, draai: nieuwDraai };
    zetStap(nieuw);
  }

  async function doeOrigineel() {
    if (!recept || origineelWeg) return;
    if (snijAan) stopSnijden(false);
    if (kanTerug) {
      const oudPad = actiefPad;
      const knop = document.getElementById("b-origineel");
      if (knop) knop.disabled = true;
      try {
        const r = await API.post("/api/kijk/bewerk/herstel", { pad: oudPad });
        actiefPad = r.pad;
        recept = neutraal(soort);
        geladenRecept = kloon(recept);
        kanTerug = false;
        autoStaat = leegAuto();
        stapel = [];
        herstelStapel = [];
        sleepBegin = null;
        api.verversPlaatje(r.pad, oudPad);
        videoKnipTekst = "";
        werkPaneelBij();
        if (soort === "foto") planTeken();
        api.toast("Teruggezet naar origineel");
      } catch (e) {
        api.toast(e.message || "Terugzetten lukte niet.");
        werkPaneelBij();
      }
      return;
    }
    zetStap(neutraal(soort), leegAuto());
  }

  function doeOngedaanStap() {
    if (sleepBegin !== null) {
      herstelStapel.push(maakSnapshot());
      recept = sleepBegin.recept;
      autoStaat = kloonAuto(sleepBegin.auto);
      sleepBegin = null;
      werkPaneelBij();
      planTeken();
      return true;
    }
    if (!stapel.length) return false;
    herstelStapel.push(maakSnapshot());
    const vorig = stapel.pop();
    recept = vorig.recept;
    autoStaat = kloonAuto(vorig.auto);
    herstelKader();
    werkPaneelBij();
    if (soort === "foto") planTeken();
    return true;
  }

  function herstelKader() {                                 // tijdens bijsnijden hoort het kader bij de stap van nu
    if (!snijAan || !bronImg) return;
    const { rotB, rotH } = doelMaten(recept, false), grens = veiligKader(rotB, rotH, recept.hoek);
    snijKader = recept.uitsnede ? klemKader(recept.uitsnede, grens) : { ...grens };
    snijBegin = JSON.stringify(snijKader);
  }

  function doeOpnieuwStap() {
    if (!herstelStapel.length) return false;
    stapel.push(maakSnapshot());
    const volgend = herstelStapel.pop();
    recept = volgend.recept;
    autoStaat = kloonAuto(volgend.auto);
    herstelKader();
    werkPaneelBij();
    if (soort === "foto") planTeken();
    return true;
  }

  // ---------- Wachtrij-status pollen ----------
  function toonStand(wacht) {
    const d = api && api.stand ? api.stand() : null;
    if (!d) return;
    const totaal = (wacht || 0) + inVlucht;
    if (totaal > 0) {
      d.textContent = `Opslaan: ${totaal}`;
      d.hidden = false;
    } else {
      d.hidden = true;
    }
  }

  async function peilStand() {
    clearTimeout(standTimer);
    standTimer = 0;
    try {
      const s = await API.get("/api/kijk/bewerk/stand");
      laatstWacht = s.wacht || 0;
      const vanaf = hoogsteNr;                        // goed en fout lopen door elkaar: allebei vanaf hetzelfde punt
      for (const c of s.klaar || []) {
        if (c.nr <= vanaf) continue;
        hoogsteNr = Math.max(hoogsteNr, c.nr);
        if (actief && actiefPad && c.oud === actiefPad && c.pad !== c.oud) actiefPad = c.pad;
        api.verversPlaatje(c.pad, c.oud);
      }
      for (const f of s.fouten || []) {
        if (f.nr <= vanaf) continue;
        hoogsteNr = Math.max(hoogsteNr, f.nr);
        api.toast("Opslaan mislukt: " + (f.fout || "onbekende fout"));
      }
      toonStand(laatstWacht);
      if (laatstWacht > 0 || inVlucht > 0) {
        standTimer = setTimeout(peilStand, 700);
      }
    } catch (e) {
      if (inVlucht > 0 || laatstWacht > 0) {
        standTimer = setTimeout(peilStand, 1200);
      }
    }
  }

  // ---------- Publieke interface ----------
  function init(opties) {
    api = opties;
    window.addEventListener("pointerup", () => zetSleepSchuif(false));
    window.addEventListener("pointercancel", () => zetSleepSchuif(false));
    window.addEventListener("keyup", (e) => {
      if (e.key === "\\" && toonOrigineel) {
        toonOrigineel = false;
        werkPaneelBij();
        planTeken();
      }
    });
    window.addEventListener("blur", () => {
      zetSleepSchuif(false);
      if (toonOrigineel) {
        toonOrigineel = false;
        werkPaneelBij();
        planTeken();
      }
    });
  }

  async function open(it) {
    if (!api || !it) return;
    const tok = ++sessieId;
    actief = true;
    actiefPad = it.pad;
    soort = it.video ? "video" : "foto";
    recept = null;
    geladenRecept = null;
    kanTerug = false;
    origineelWeg = false;
    toonOrigineel = false;
    snijAan = false;
    snijKader = null;
    autoStaat = leegAuto();
    stapel = [];
    herstelStapel = [];
    sleepBegin = null;
    bronImg = null;
    doek = null;
    doekBox = null;
    kaderLaag = null;
    kaderEl = null;
    origLabel = null;

    api.knop().setAttribute("aria-pressed", "true");
    const g = api.groot ? api.groot() : null;
    if (g) g.classList.add("bewerk-open");
    const paneel = api.paneel();
    paneel.classList.remove("ingeklapt");
    paneel.hidden = false;
    vul(paneel, el("p", { class: "bhint" }, "Bezig met laden…"));

    try {
      const info = await API.get("/api/kijk/bewerk/recept?pad=" + encodeURIComponent(it.pad));
      if (tok !== sessieId || !actief) return;
      soort = info.soort;
      recept = kloon(info.recept);
      geladenRecept = kloon(info.recept);
      kanTerug = !!info.kan_terug;
      origineelWeg = !!info.origineel_weg;
      if (soort === "foto") {
        tekenFotoPaneel();
        const img = await laadBronAfbeelding(it.pad);
        if (tok !== sessieId || !actief) return;
        bronImg = img;
        bouwDoek();
        laadVolgendeVooruit();
      } else {
        videoKnipTekst = "";
        if (g) g.classList.add("bewerk-video");
        tekenVideoPaneel();
        bouwVideoPodium(it.pad, tok);
        if (recept.van > 0) haalKnipPunt(it.pad, recept.van, true);
      }
    } catch (e) {
      if (tok !== sessieId) return;
      api.toast(e.message || "Dit type kun je niet bewerken");
      sluit();
    }
  }

  // Foto is weggegooid of al teruggezet: niets meer opslaan
  function vergeet(pad) {
    if (actief && pad === actiefPad) geladenRecept = kloon(recept);
  }

  function sluit() {
    sessieId++;
    actief = false;
    clearTimeout(conceptTimer); conceptTimer = 0; conceptLaatst = null;
    const oudGl = gl;
    soort = null;
    actiefPad = null;
    recept = null;
    geladenRecept = null;
    toonOrigineel = false;
    snijAan = false;
    snijKader = null;
    autoStaat = leegAuto();
    bronImg = null;
    doek = null;
    doekBox = null;
    kaderLaag = null;
    kaderEl = null;
    origLabel = null;
    videoEl = null;
    videoKnipTekst = "";
    stopVideoLus();
    gl = null; glProg = null; glTex = null; glLoc = null;
    const los = oudGl && oudGl.getExtension("WEBGL_lose_context");
    if (los) los.loseContext();                      // de browser staat maar zo'n 16 tekenvlakken tegelijk toe
    if (rafTeken) { cancelAnimationFrame(rafTeken); rafTeken = 0; }
    if (api) {
      api.paneel().hidden = true;
      api.paneel().classList.remove("ingeklapt");
      vul(api.paneel());
      const gb = api.gereedschap ? api.gereedschap() : null;
      if (gb) { gb.hidden = true; vul(gb); }
      const g = api.groot ? api.groot() : null;
      if (g) g.classList.remove("bewerk-open", "bewerk-video", "snij-actief", "sleept-schuif");
      api.knop().setAttribute("aria-pressed", "false");
    }
  }

  function verlaat() {
    if (!actief) return;
    if (snijAan && recept && bronImg) stopSnijden(true);     // doorgaan met een kader open: de uitsnede telt gewoon mee
    const pad = actiefPad;
    const huidig = kloon(recept);
    const geladen = kloon(geladenRecept);
    const moetOpslaan = pad && huidig && geladen && !gelijk(huidig, geladen);
    const hadConcept = conceptLaatst !== null;
    sluit();
    if (!moetOpslaan && hadConcept) stuurConcept(pad, null);
    if (moetOpslaan) {
      inVlucht++;
      toonStand(laatstWacht);
      API.post("/api/kijk/bewerk/opslaan", { pad, recept: huidig, nr: ++berichtNr })
        .then(() => { inVlucht = Math.max(0, inVlucht - 1); peilStand(); })
        .catch((e) => {
          inVlucht = Math.max(0, inVlucht - 1);
          toonStand(laatstWacht);
          api.toast("Opslaan mislukt: " + (e.message || "onbekende fout"));
        });
    }
  }

  function toets(e) {
    if (!actief) return false;
    const k = e.key;
    if ((e.ctrlKey || e.metaKey) && !e.altKey) {
      if (k === "z" || k === "Z") {
        if (doeOngedaanStap()) { e.preventDefault(); return true; }
        return false; // laat kijken.js maakOngedaan() uitvoeren
      }
      if (k === "y" || k === "Y") {
        if (doeOpnieuwStap()) { e.preventDefault(); return true; }
        return false;
      }
      return false;
    }
    if (e.altKey) return false;
    if (k === "\\") {
      e.preventDefault();
      if (!e.repeat && !toonOrigineel) { toonOrigineel = true; planTeken(); }
      return true;
    }
    if (e.shiftKey && (k === "R" || k === "r")) {
      e.preventDefault();
      doeOrigineel();
      return true;
    }
    if (e.shiftKey) return false;
    const kl = k.toLowerCase();
    if (snijAan) {
      if (k === "Enter") { e.preventDefault(); stopSnijden(true); return true; }
      if (k === "Escape") { e.preventDefault(); stopSnijden(false); return true; }
    }
    if (kl === "c" && soort === "foto") { e.preventDefault(); if (!snijAan) startSnijden(); return true; }
    if (kl === "a" && soort === "foto") { e.preventDefault(); doeAuto(); return true; }
    if (k === "[" && soort === "video" && videoEl) { e.preventDefault(); zetVideoVan(videoEl.currentTime || 0); return true; }
    if (k === "]" && soort === "video" && videoEl) { e.preventDefault(); zetVideoTot(videoEl.currentTime || 0); return true; }
    if ((k === "," || k === ".") && soort === "video") { e.preventDefault(); stapBeeld(k === "," ? -1 : 1); return true; }
    if (kl === "r") { e.preventDefault(); doeDraai(); return true; }
    if (kl === "e" || k === "Escape") { e.preventDefault(); klaar(); return true; }
    return false;
  }

  function herschaal() {
    if (!actief) return;
    if (soort === "foto") planTeken();
    else if (soort === "video") pasVideoDraaiToe();
  }

  return {
    init,
    open,
    sluit,
    verlaat,
    vergeet,
    toets,
    klaar,
    annuleer,
    ongedaan: doeOngedaanStap,
    opnieuw: doeOpnieuwStap,
    herschaal,
    peilStand,
    berekenAutoVanPixels,
    berekenAutoVoorBeeld,
    tekenOpCanvas,
    get actief() { return actief; },
    get recept() { return kloon(recept); },
  };
})();
