// Antes y después de la entrada del cable en el bloque inferior de la lámpara.
//
// Dibuja el bloque inferior con el casquillo encima y el enchufe, para ver por qué el agujero
// cerrado no deja pasar el enchufe y cómo lo resuelve el corte lateral. Usa la skill `anatomy`
// (.claude/skills/anatomy) solo como librería de dibujo; las medidas son las de ../part.py.
//
//   node projects/lamp-truncated-triangle/ilustracion/compuerta.mjs

import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import * as k from "../../../.claude/skills/anatomy/kit/iso-kit.mjs";
import * as G from "../../../.claude/skills/anatomy/kit/lathe.mjs";
import { drawing, outline as hexOutline } from "./geometria.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const OUT_DIR = join(HERE, "..", "..", "..", "artifacts", "anatomy", "lamp-truncated-triangle");

// --- Medidas de part.py (mm) ---
const LONG_SIDE = 110; // mm, lado largo de la planta
const CORNER_CUT = 30; // mm, lado de cada esquina cortada
const PLATE_TOP = 38; // mm, cara de arriba de la placa
const WALL = 2; // mm, pared de los bloques
const SOCKET_SINK = 12; // mm, cuánto del casquillo queda dentro del bloque inferior
const HOLE_D = 10.3; // mm, agujero de la rosca
const SLOT_W = 8; // mm, ancho del corte del cable
const BODY_R = 20; // mm, casquillo Ø40
const DOME_H = 14; // mm, cúpula del casquillo (estimada de la foto)
const NIPPLE_R = 5; // mm, rosca Ø10
const NIPPLE_LEN = 15; // mm, rosca libre bajo la cúpula
const CABLE_R = 3; // mm, cable Ø6 (suposición)
const PLUG = { x: -13, y: -12, w: 26, d: 24, r: 3 }; // mm, enchufe (orientativo, sin medir)
const PLUG_H = 14; // mm, grueso del enchufe

const outline = (inset = 0) => hexOutline(LONG_SIDE, CORNER_CUT, inset);
const OUTER = outline(0);
const INNER = outline(WALL);
const REACH = (LONG_SIDE + 2 * CORNER_CUT) / (2 * Math.sqrt(3));

const WIDTH = 480;
const HEIGHT = 520;

// Una escena: `closed` dibuja el agujero cerrado y el enchufe intentando pasar; si no, el corte.
function scene(closed) {
  const socketZ = PLATE_TOP + (closed ? 40 : 24); // base de la rosca del casquillo
  const P = k.fitProjection(
    [
      ...k.boxCorners({ x: -76, y: -62, w: 152, d: 124 }, -4, PLATE_TOP + SOCKET_SINK + 60),
      [0, REACH + 80, -4],
    ],
    WIDTH,
    HEIGHT,
    { pad: 16, azimuth: 54, elevation: 34 },
  );
  const S = (paths, style) => k.solidSvg(paths, style);
  const L = (d, style) => k.lineSvg(d, style);
  const at = (point) => k.iso(point, P);
  const { walls } = drawing(k, P, SLOT_W);
  const dark = (d) => `<path class="slot" d="${d}"/>`;
  const cable = (points, radius) => {
    const smooth = [];
    for (let i = 0; i < points.length - 1; i++) {
      const p0 = points[Math.max(0, i - 1)];
      const p1 = points[i];
      const p2 = points[i + 1];
      const p3 = points[Math.min(points.length - 1, i + 2)];
      for (let s = 0; s < 10; s++) {
        const t = s / 10;
        smooth.push(p1.map((_, c) => 0.5 * (2 * p1[c] + (-p0[c] + p2[c]) * t + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * t * t + (-p0[c] + 3 * p1[c] - 3 * p2[c] + p3[c]) * t * t * t)));
      }
    }
    smooth.push(points[points.length - 1]);
    const d = k.pathOf(smooth.map(at));
    const width = 2 * radius * P.scale * Math.sqrt(1.6) * 0.86;
    const style = (stroke, w) => `<path d="${d}" style="fill:none;stroke:${stroke};stroke-width:${w};stroke-linecap:round;stroke-linejoin:round;vector-effect:none"/>`;
    return `<g>${style("var(--anatomy-hi)", width + 1.3)}${style("var(--anatomy-shade-1)", width)}${style("var(--anatomy-top)", width * 0.3)}</g>`;
  };

  const out = [`<path class="iso-halo" d="${k.extrude(OUTER, 0, 0.1, P).fill}"/>`];
  out.push(S(k.extrude(OUTER, 0, PLATE_TOP, P, { bevel: 0.6 }), { tone: "mid", inner: L(k.ringSeam(OUTER, PLATE_TOP - 4, P), { tone: "faint" }) }));
  out.push(S(walls(OUTER, INNER, PLATE_TOP, SOCKET_SINK, "back"), { tone: "mid", crease: "none" }));
  out.push(L(k.onTop(outline(7), PLATE_TOP, P, true), { tone: "faint" }));

  const half = SLOT_W / 2;
  if (!closed) {
    // el corte: un canal por la placa hasta el agujero y una ranura de arriba abajo en la pared
    out.push(dark(k.onTop([[-half, 0], [half, 0], [half, REACH], [-half, REACH]], PLATE_TOP, P, true)));
    out.push(L(k.onTop([[-half, REACH], [-half, 0]], PLATE_TOP, P) + k.onTop([[half, REACH], [half, 0]], PLATE_TOP, P), { tone: "lo" }));
    const a = OUTER[0];
    const b = OUTER[1];
    const length = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const u = [(b[0] - a[0]) / length, (b[1] - a[1]) / length];
    const mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    const corner = (s, z) => at([mid[0] + u[0] * s, mid[1] + u[1] * s, z]);
    const gate = k.pathOf([corner(-half, 0), corner(half, 0), corner(half, PLATE_TOP), corner(-half, PLATE_TOP)], true);
    out.push(dark(gate), L(gate, { tone: "lo" }));
  }
  out.push(dark(k.ring(0, 0, HOLE_D / 2, PLATE_TOP, P, 28)), L(k.ring(0, 0, HOLE_D / 2, PLATE_TOP, P, 28), { tone: "lo" }));

  // el cable y el enchufe
  const tip = [0, 0, socketZ];
  if (closed) {
    const plugZ = PLATE_TOP + 22;
    out.push(S(k.slabOf(PLUG, plugZ, PLUG_H, P, 4, 0.4), { tone: "mid" }));
    [-5.4, 5.4].forEach((x) => out.push(S(k.slabOf({ x: x - 1.2, y: -1.2, w: 2.4, d: 2.4, r: 0.6 }, plugZ - 7, 7, P, 2), { tone: "hi", crease: "none" })));
    out.push(cable([[0, 0, plugZ + PLUG_H], [0, 0, (plugZ + PLUG_H + socketZ) / 2], tip], CABLE_R));
    // guía hasta el agujero, que no deja pasar el enchufe
    out.push(L(k.rise([0, 0], PLATE_TOP + 1, plugZ, P), { tone: "mid", dotted: true }));
    const cross = (d) => L(k.segment([-d, -d, PLATE_TOP + 0.3], [d, d, PLATE_TOP + 0.3], P) + k.segment([-d, d, PLATE_TOP + 0.3], [d, -d, PLATE_TOP + 0.3], P), { tone: "red", free: true });
    out.push(cross(3.4));
  } else {
    // el cable entra de lado: del corte del frente al agujero, y de ahí sube a la rosca
    const front = REACH + 40;
    out.push(cable([[0, front + 30, 0.5 + CABLE_R], [0, front, 6], [0, REACH, PLATE_TOP - 1 + CABLE_R * 0.4], [0, 14, PLATE_TOP + 0.8], [0, 0, PLATE_TOP + 10], tip], CABLE_R));
    out.push(S(k.slabOf({ ...PLUG, y: front + 30 - 2 }, 0, PLUG_H, P, 4, 0.4), { tone: "mid" }));
  }

  // el casquillo, con la cúpula hacia abajo, la rosca y el cable saliendo de su punta
  const nippleTop = socketZ + NIPPLE_LEN;
  out.push(S(k.cylinder(0, 0, NIPPLE_R, socketZ, NIPPLE_LEN, P, 20), { tone: "mid" }));
  out.push(L([3, 6, 9, 12].map((d) => k.sideArc(0, 0, NIPPLE_R, socketZ + d, P, 10)).join(""), { tone: "lo" }));
  const domeR = (s) => (s >= DOME_H ? BODY_R : 6.5 + (BODY_R - 6.5) * Math.sqrt(Math.max(1 - ((s - DOME_H) / DOME_H) ** 2, 0)));
  const domeSlope = (s) => {
    if (s >= DOME_H) return 0;
    const t = (s - DOME_H) / DOME_H;
    return ((BODY_R - 6.5) * -t) / (DOME_H * Math.sqrt(Math.max(1 - t * t, 1e-4)));
  };
  const frame = G.frameAlong([0, 0, nippleTop], [0, 0, 1]);
  const profile = [];
  for (let s = 0.2; s <= DOME_H; s += 1.4) profile.push([s, domeR(s), 1]);
  profile.push([DOME_H, BODY_R, 1], [60, BODY_R, 0]);
  out.push(S(G.solidOf(profile, frame, P, { smooth: { slope: domeSlope, radius: domeR } }), { tone: "hi", crease: "none", lit: true }));
  out.push(dark(k.ring(0, 0, 14.5, nippleTop + 60, P, 40)), L(k.ring(0, 0, 14.5, nippleTop + 60, P, 40), { tone: "lo" }));
  out.push(L([DOME_H, DOME_H + 22].map((s) => k.sideArc(0, 0, BODY_R, nippleTop + s, P, 28)).join(""), { tone: "faint" }));

  // la guía del casquillo hasta el agujero
  if (!closed) out.push(L(k.rise([0, 0], PLATE_TOP + 12, socketZ - 2, P), { tone: "mid", dotted: true }));
  return k.figureSvg({
    width: WIDTH,
    height: HEIGHT,
    label: closed
      ? "Bloque inferior con el agujero de la rosca cerrado: el enchufe, más ancho que el agujero, no puede pasar por él."
      : "Bloque inferior con un corte de 8 mm desde la pared del frente hasta el agujero: el cable entra de lado y el casquillo baja después.",
    body: out,
  });
}

const page = `
<style>
.slot{fill:var(--anatomy-shade-0);stroke:none}
.iso[data-theme="light"] .slot{fill:#bdbdb7}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px}
.pair .iso-figure{margin:0}
.pair .iso-plate{padding:48px 12px 54px}
.theme{float:right;font:12px/1 var(--anatomy-mono);color:var(--anatomy-text);background:transparent;border:1px solid var(--anatomy-lo);padding:8px 11px;cursor:pointer;letter-spacing:.04em}
.theme:hover{border-color:var(--anatomy-mid);color:var(--anatomy-strong)}
.head h1{font-size:20px;margin:0 0 6px;color:var(--anatomy-strong);font-weight:600}
.head p{margin:0 0 20px;color:var(--anatomy-muted)}
@media (max-width:820px){.pair{grid-template-columns:minmax(0,1fr)}}
</style>
<header class="head"><button class="theme" data-theme-toggle aria-label="Cambiar entre fondo oscuro y claro">fondo claro</button><h1>Entrada del cable: antes y después</h1>
<p>El mismo bloque inferior de la lámpara, con el casquillo y el enchufe encima. El enchufe está dibujado a título orientativo: no se ha medido.</p></header>
<div class="pair">
${k.plateHtml({
  fig: "Antes",
  title: "Agujero cerrado",
  hint: "no pasa",
  readout: "Ø10,3 mm",
  keys: [{ mark: "lit", label: "Casquillo con su cable" }],
  caption: "La rosca baja al agujero con el cable colgando de su punta, así que el enchufe, rígido y más ancho que 10 mm, tendría que cruzar el agujero antes que ella. No hay forma de pasarlo doblando el cable (la carcasa va cortada por delante para ver dentro).",
  body: `<div class="iso-stage">${scene(true)}</div>`,
})}
${k.plateHtml({
  fig: "Después",
  title: "Corte de 8 mm",
  hint: "entra de lado",
  readout: "8 mm de ancho",
  keys: [{ mark: "lit", label: "Casquillo con su cable" }, { mark: "dotted", label: "Recorrido de bajada" }],
  caption: "Un corte en la pared del frente, que sigue por la placa hasta el agujero (la carcasa va cortada por delante para ver dentro). El cable entra de lado con el enchufe fuera, y después baja el casquillo hasta que la rosca atraviesa el agujero. El cable queda abajo, en el corte.",
  body: `<div class="iso-stage">${scene(false)}</div>`,
})}
</div>`;

mkdirSync(OUT_DIR, { recursive: true });
const file = join(OUT_DIR, "antes-despues.html");
const script = `
const button = document.querySelector("[data-theme-toggle]");
const setTheme = (name) => { document.body.dataset.theme = name; button.textContent = name === "light" ? "fondo oscuro" : "fondo claro"; };
let saved = null; try { saved = localStorage.getItem("lamp-theme"); } catch {}
setTheme(saved || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"));
button.addEventListener("click", () => { const next = document.body.dataset.theme === "light" ? "dark" : "light"; setTheme(next); try { localStorage.setItem("lamp-theme", next); } catch {} });
`;
writeFileSync(file, k.pageHtml({ title: "Entrada del cable: antes y después", theme: "dark", body: page, script, width: 1040 }));
console.log("wrote", file);
