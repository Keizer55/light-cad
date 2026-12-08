// Antes y después del bloque inferior de la lámpara: de una pieza a carcasa más placa suelta.
//
// Muestra por qué con la placa fija y la pared cerrada sobre el corte el cable no podía entrar, y
// cómo lo resuelve la placa suelta. Usa la skill `anatomy` (.claude/skills/anatomy) solo como
// librería de dibujo; las medidas son las de ../part.py.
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
const BASE_H = 50; // mm, alto de la carcasa
const PLATE_INSET = 3.7; // mm, canto de la placa suelta respecto a la planta
const HOLE_D = 10.3; // mm, agujero de la rosca
const SLOT_W = 8; // mm, ancho de la ranura del cable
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

// Una escena: `before` dibuja la pieza única con la placa fija; si no, la placa suelta en alto.
function scene(before) {
  const lift = before ? 0 : 62; // cuánto está levantada la placa suelta
  const socketZ = PLATE_TOP + (before ? 30 : lift + 2); // base de la rosca del casquillo
  const P = k.fitProjection(
    [
      ...k.boxCorners({ x: -76, y: -62, w: 152, d: 124 }, -44, PLATE_TOP + 62 + 80),
      [0, REACH + 80, -44],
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

  const out = [`<path class="iso-halo" d="${k.extrude(OUTER, -40, 0.1, P).fill}"/>`];
  const half = SLOT_W / 2;
  const floor = -40;
  out.push(S(walls(OUTER, INNER, 0, BASE_H, "back"), { tone: "mid", crease: "none" }));
  if (!before) out.push(S(walls(INNER, outline(WALL + 5), PLATE_TOP - 5, 1, "back"), { tone: "lo", crease: "none" }));

  const inset = before ? WALL : PLATE_INSET;
  const z = PLATE_TOP + lift;
  const front = REACH - inset;
  const plate = [
    S(k.extrude(outline(inset), z - 4, 4, P, { bevel: 0.4 }), { tone: "mid" }),
    dark(k.onTop([[-half, 0], [half, 0], [half, front], [-half, front]], z, P, true)),
    L(k.onTop([[-half, front], [-half, 0]], z, P) + k.onTop([[half, front], [half, 0]], z, P), { tone: "lo" }),
    dark(k.ring(0, 0, HOLE_D / 2, z, P, 28)),
    L(k.ring(0, 0, HOLE_D / 2, z, P, 28), { tone: "lo" }),
  ];
  const plugAt = (y) => S(k.slabOf({ ...PLUG, y }, floor, PLUG_H, P, 4, 0.4), { tone: "mid" });
  const tip = [0, 0, socketZ];
  if (before) {
    out.push(...plate);
    // la banda de pared que cerraba el corte por arriba; el resto del frente va quitado
    out.push(S(walls(OUTER, INNER, BASE_H - 4, 4, "front"), { tone: "mid", crease: "none" }));
    out.push(plugAt(REACH + 55));
    // el cable se queda por encima del borde: no puede bajar a la ranura
    out.push(cable([[0, REACH + 55, floor + PLUG_H], [0, REACH + 22, 30], [0, REACH, BASE_H + 5], [0, 22, BASE_H + 10], tip], CABLE_R));
    const a = [0, REACH, BASE_H - 2];
    out.push(L(k.segment([-9, a[1], a[2] - 6], [9, a[1], a[2] + 6], P) + k.segment([-9, a[1], a[2] + 6], [9, a[1], a[2] - 6], P), { tone: "red", free: true }));
  } else {
    // el cable baja por dentro de la carcasa y sale por abajo; el enchufe ya está fuera
    out.push(plugAt(REACH + 30));
    out.push(cable([[0, REACH + 30, floor + PLUG_H / 2], [0, 40, floor + 4], [0, 10, floor + 18], [0, 2, 30], tip], CABLE_R));
    out.push(...plate);
    for (const [x, y] of [outline(PLATE_INSET)[2], outline(PLATE_INSET)[5]]) {
      out.push(L(k.rise([x, y], PLATE_TOP, z - 5, P), { tone: "mid", dotted: true }));
    }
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

  return k.figureSvg({
    width: WIDTH,
    height: HEIGHT,
    label: before
      ? "Pieza única con la placa fija: la pared cerrada sobre el corte impide que el cable entre en la ranura."
      : "Carcasa y placa suelta: el enchufe pasa por dentro de la carcasa y la placa baja con el casquillo ya montado.",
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
<header class="head"><button class="theme" data-theme-toggle aria-label="Cambiar entre fondo oscuro y claro">fondo claro</button><h1>Bloque inferior: antes y después</h1>
<p>El frente de la carcasa va quitado para ver dentro. El enchufe está dibujado a título orientativo: no se ha medido.</p></header>
<div class="pair">
${k.plateHtml({
  fig: "Antes",
  title: "Una sola pieza",
  hint: "no se puede montar",
  readout: "pared cerrada",
  keys: [{ mark: "lit", label: "Casquillo con su cable" }],
  caption: "El casquillo solo entra por arriba y el enchufe tiene que quedar fuera, pero la pared y el reborde cerraban el corte por encima: el cable no podía llegar a la ranura.",
  body: `<div class="iso-stage">${scene(true)}</div>`,
})}
${k.plateHtml({
  fig: "Después",
  title: "Carcasa y placa suelta",
  hint: "se monta fuera",
  readout: "ranura 8 mm",
  keys: [{ mark: "lit", label: "Casquillo con su cable" }, { mark: "dotted", label: "Recorrido de bajada" }],
  caption: "El casquillo se monta en la placa fuera de la lámpara, el enchufe pasa por dentro de la carcasa y la placa baja hasta su apoyo.",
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
writeFileSync(file, k.pageHtml({ title: "Bloque inferior: antes y después", theme: "dark", body: page, script, width: 1040 }));
console.log("wrote", file);
