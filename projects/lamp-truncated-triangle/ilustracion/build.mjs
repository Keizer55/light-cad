// Ilustración isométrica interactiva de la lámpara de triángulo truncado: el objeto y su montaje.
//
// Usa la skill `anatomy` (.claude/skills/anatomy, se restaura con skills-lock.json) solo como
// librería de dibujo. Las medidas salen de ../README.md y ../part.py; lo estimado se marca
// como provisional en la propia figura. Genera HTML en artifacts/ (no va a git).
//
//   node projects/lamp-truncated-triangle/ilustracion/build.mjs
//
// La página sale con el tema del sistema (oscuro o claro) y un botón para cambiarlo.

import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import * as k from "../../../.claude/skills/anatomy/kit/iso-kit.mjs";
import * as G from "../../../.claude/skills/anatomy/kit/lathe.mjs";
import { kitScript } from "../../../.claude/skills/anatomy/scripts/inline-kit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const OUT_DIR = join(HERE, "..", "..", "..", "artifacts", "anatomy", "lamp-truncated-triangle");

// --- Medidas de part.py, modelo v2 (mm) ---
const LONG_SIDE = 110; // mm, lado largo de la planta
const CORNER_CUT = 30; // mm, lado de cada esquina cortada
const WALL = 2; // mm, pared de los tres bloques
const BOTTOM_H = 38; // mm, bloque inferior (placa 4 + tuerca 20 + 14 para el cable)
const MIDDLE_H = 162; // mm, bloque central translúcido (casquillo 60 + bombilla 90 + 12 de aire)
const TOP_H = 50; // mm, bloque superior
const ROOF = 3; // mm, techo del bloque superior
const PLATE = 4; // mm, placa del bloque inferior
const HOLE_D = 10.3; // mm, agujero del casquillo (rosca Ø10 + 0,3)
const SLOT_W = 8; // mm, ancho de la ranura del cable (sin medir)
const LIP_WALL = 1.2; // mm, grosor del reborde de unión
const LIP_H = 8; // mm, cuánto sobresale el reborde
const PRESS = 0.1; // mm, holgura a presión por lado
const VENT_W = 3; // mm, ancho de cada ranura de ventilación
const VENT_LEN = 30; // mm, largo vertical de cada ranura
const VENT_FROM = 14; // mm, altura del extremo inferior sobre el borde del bloque
const VENTS = 5; // ranuras por cara larga
const VENT_PITCH = 12; // mm, separación entre ranuras

// --- Del boceto del 2026-10-26 (medidas con regla; la foto da algo más) ---
const SOCKET_LEN = 60; // mm, cuerpo del casquillo, de la boca a la cúpula
const BODY_R = 20; // mm, cuerpo del casquillo Ø40
const DOME_H = 14; // mm, altura de la cúpula (estimada de la foto)
const SOCKET_TOP = BOTTOM_H + SOCKET_LEN; // mm, boca del casquillo sobre el suelo de la lámpara
const NIPPLE_R = 5; // mm, rosca Ø10
const NIPPLE_FROM = BOTTOM_H - 15; // mm, extremo de la rosca (≈15 libres bajo la placa)
const NUT_R = 7; // mm, tuerca Ø14
const NUT_LEN = 20; // mm, largo de la tuerca
const NUT_FROM = BOTTOM_H - PLATE - NUT_LEN; // mm, base de la tuerca apretada a la placa
const CABLE_R = 3; // mm, cable Ø6 (suposición)
const BULB_OUT = 90; // mm, bombilla fuera del casquillo
const BULB_R = 30; // mm, globo Ø60
const BULB_CAP = 22; // mm, casquillo metálico E27 (dentro del casquillo del soporte)
const BULB_NECK = 3; // mm, aislante entre el casquillo y el vidrio
const BULB_FROM = SOCKET_TOP - BULB_CAP; // mm, base de la bombilla dentro del casquillo
const BULB_GLASS = BULB_OUT - BULB_NECK; // mm, vidrio visible

const LIFT = 100; // mm, la figura flota sobre su sombra para ver la tuerca por debajo
const HOVER = { S: 70, N: -95, M: 90, Bu: 150, T: 70 }; // mm, cuánto se separa cada pieza

const WIDTH = 520;
const HEIGHT = 640;

// Planta hexagonal de lados alternos, girada 180° para que la ranura del cable mire al visor.
const SHRINK = 2 / Math.sqrt(3);
function outline(inset = 0) {
  const long = LONG_SIDE - SHRINK * inset;
  const cut = CORNER_CUT - SHRINK * inset;
  const points = [];
  let x = 0;
  let y = 0;
  [long, cut, long, cut, long, cut].forEach((length, index) => {
    points.push([x, y]);
    x += length * Math.cos((Math.PI / 3) * index);
    y += length * Math.sin((Math.PI / 3) * index);
  });
  const cx = points.reduce((sum, p) => sum + p[0], 0) / 6;
  const cy = points.reduce((sum, p) => sum + p[1], 0) / 6;
  return points.map(([px, py]) => [cx - px, cy - py]);
}
const OUTER = outline(0);
const INNER = outline(WALL);
const LIP_OUT = outline(WALL + PRESS);
const LIP_IN = outline(WALL + PRESS + LIP_WALL);
const REACH = (LONG_SIDE + 2 * CORNER_CUT) / (2 * Math.sqrt(3)); // mm, centro a cara larga
const TOP_Z = BOTTOM_H + MIDDLE_H; // mm, base del bloque superior

const P = k.fitProjection(
  [
    ...k.boxCorners({ x: -80, y: -80, w: 160, d: 160 }, -LIFT - 4, Math.max(TOP_Z + TOP_H + HOVER.T, SOCKET_TOP + BULB_OUT + HOVER.Bu) + 4),
    [0, 150, -LIFT],
    [-10, 150, -LIFT],
    [10, 150, -LIFT],
  ],
  WIDTH,
  HEIGHT,
  { pad: 26, azimuth: 54 },
);

const S = (paths, style) => k.solidSvg(paths, style);
const L = (d, style) => k.lineSvg(d, style);
const D = (points, style) => k.dotsSvg(points, style);
const at = (point) => k.iso(point, P);
const V = k.towardViewer(P);
const LIGHT = [-Math.sin((P.azimuth * Math.PI) / 180), Math.cos((P.azimuth * Math.PI) / 180)];
const shadeOf = (n) => Math.min(3, Math.max(0, Math.floor(((n[0] * LIGHT[0] + n[1] * LIGHT[1] + 1) / 2) * 4)));
const flat = (ring, z) => ring.map(([x, y]) => at([x, y, z]));
const dark = (d) => `<path class="slot" d="${d}"/>`;

// Un tubo hueco de pared fina: `front` son las paredes que miran al visor (cara exterior) y
// `back` las del fondo (cara interior), para pintar lo que hay dentro entre las dos mitades.
// Con `gap`, la pared delantera (la arista 0) lleva el hueco de la entrada del cable.
function walls(outer, inner, z, height, side, gap = false) {
  const shades = [[], [], [], []];
  const fills = [];
  const tops = [];
  const outline = [];
  const mix = (p, q, t) => [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t];
  for (let i = 0; i < outer.length; i++) {
    const next = (i + 1) % outer.length;
    const dx = outer[next][0] - outer[i][0];
    const dy = outer[next][1] - outer[i][1];
    const length = Math.hypot(dx, dy);
    const normal = [dy / length, -dx / length];
    const facing = normal[0] * V[0] + normal[1] * V[1] > 1e-9;
    if (facing !== (side === "front")) continue;
    const half = SLOT_W / 2 / length;
    const ranges = gap && i === 0 ? [[0, 0.5 - half], [0.5 + half, 1]] : [[0, 1]];
    for (const [t0, t1] of ranges) {
      const a = mix(outer[i], outer[next], t0);
      const b = mix(outer[i], outer[next], t1);
      const c = mix(inner[i], inner[next], t1);
      const d = mix(inner[i], inner[next], t0);
      const top = [at([...a, z + height]), at([...b, z + height]), at([...c, z + height]), at([...d, z + height])];
      const edge = facing ? [a, b] : [d, c];
      const face = [at([...edge[0], z + height]), at([...edge[1], z + height]), at([...edge[1], z]), at([...edge[0], z])];
      const lit = facing ? normal : [-normal[0], -normal[1]];
      tops.push(k.pathOf(top, true));
      shades[shadeOf(lit)].push(k.pathOf(face, true));
      fills.push(k.pathOf(top, true), k.pathOf(face, true));
      outline.push(k.pathOf(face, true));
      outline.push(facing ? k.pathOf([top[3], top[2]]) : k.pathOf([top[0], top[1]]));
    }
  }
  return { fill: fills.join(""), outline: outline.join(""), crease: "", top: tops.join(""), shades: shades.map((s) => s.join("")), seamless: true };
}

// Un rectángulo sobre una cara larga (ranuras y ventilación): centrado a `along` mm del centro.
function faceRect(index, ring, along, width, z0, z1) {
  const a = ring[index];
  const b = ring[(index + 1) % ring.length];
  const length = Math.hypot(b[0] - a[0], b[1] - a[1]);
  const u = [(b[0] - a[0]) / length, (b[1] - a[1]) / length];
  const mid = [(a[0] + b[0]) / 2 + u[0] * along, (a[1] + b[1]) / 2 + u[1] * along];
  const corner = (s, z) => at([mid[0] + u[0] * s, mid[1] + u[1] * s, z]);
  return k.pathOf([corner(-width / 2, z0), corner(width / 2, z0), corner(width / 2, z1), corner(-width / 2, z1)], true);
}
const isFacing = (index, ring) => {
  const a = ring[index];
  const b = ring[(index + 1) % ring.length];
  const length = Math.hypot(b[0] - a[0], b[1] - a[1]);
  return ((b[1] - a[1]) / length) * V[0] - ((b[0] - a[0]) / length) * V[1] > 1e-9;
};

// --- Piezas, dibujadas en su sitio de montaje y movidas luego con translateAlong ---

function bottomBlock() {
  const out = [`<path class="iso-halo" d="${k.extrude(OUTER, -LIFT, 0.1, P).fill}"/>`];
  const seam = L(k.ringSeam(OUTER, BOTTOM_H - PLATE, P), { tone: "faint" });
  out.push(S(k.extrude(OUTER, 0, BOTTOM_H, P, { bevel: 0.6 }), { tone: "mid", inner: seam }));
  out.push(L(k.onTop(outline(7), BOTTOM_H, P, true), { tone: "faint" }));
  // entrada del cable: un corte de arriba abajo en la cara larga delantera, y un canal por la
  // placa hasta el agujero (el agujero se pinta después y tapa el final de los dos bordes)
  const gate = faceRect(0, OUTER, 0, SLOT_W, 0, BOTTOM_H);
  const half = SLOT_W / 2;
  out.push(dark(k.onTop([[-half, 0], [half, 0], [half, REACH], [-half, REACH]], BOTTOM_H, P, true)));
  out.push(L(k.onTop([[-half, REACH], [-half, 0]], BOTTOM_H, P) + k.onTop([[half, REACH], [half, 0]], BOTTOM_H, P), { tone: "lo" }));
  out.push(dark(gate));
  out.push(L(gate, { tone: "lo" }));
  // agujero del casquillo en la placa
  out.push(dark(k.ring(0, 0, HOLE_D / 2, BOTTOM_H, P, 28)));
  out.push(L(k.ring(0, 0, HOLE_D / 2, BOTTOM_H, P, 28), { tone: "lo" }));
  return out.join("");
}

const lipBottom = (side) => S(walls(LIP_OUT, LIP_IN, BOTTOM_H, LIP_H, side, true), { tone: "mid", crease: "none" });
const lipTop = (side) => S(walls(LIP_OUT, LIP_IN, TOP_Z - LIP_H, LIP_H, side), { tone: "mid", crease: "none" });

function nipple() {
  const out = [S(k.cylinder(0, 0, NIPPLE_R, NIPPLE_FROM, BOTTOM_H - NIPPLE_FROM, P, 20), { tone: "mid" })];
  const threads = [NIPPLE_FROM + 3, NIPPLE_FROM + 6, NIPPLE_FROM + 9, NIPPLE_FROM + 12].map((z) => k.sideArc(0, 0, NIPPLE_R, z, P, 10)).join("");
  out.push(L(threads, { tone: "lo" }));
  return out.join("");
}

// El cuerpo acaba abajo en una cúpula que apoya en la placa por el cuello de la rosca.
const domeR = (s) => (s >= DOME_H ? BODY_R : 6.5 + (BODY_R - 6.5) * Math.sqrt(Math.max(1 - ((s - DOME_H) / DOME_H) ** 2, 0)));
const domeSlope = (s) => {
  if (s >= DOME_H) return 0;
  const t = (s - DOME_H) / DOME_H;
  return ((BODY_R - 6.5) * -t) / (DOME_H * Math.sqrt(Math.max(1 - t * t, 1e-4)));
};

function socketBody() {
  const out = [];
  const frame = G.frameAlong([0, 0, BOTTOM_H], [0, 0, 1]);
  const profile = [];
  for (let s = 0.2; s <= DOME_H; s += 1.4) profile.push([s, domeR(s), 1]);
  profile.push([DOME_H, BODY_R, 1], [SOCKET_LEN, BODY_R, 0]);
  const solid = G.solidOf(profile, frame, P, { smooth: { slope: domeSlope, radius: domeR } });
  out.push(S(solid, { tone: "hi", crease: "none" }));
  const seams = [DOME_H, DOME_H + 22, SOCKET_LEN - 8].map((s) => k.sideArc(0, 0, BODY_R, BOTTOM_H + s, P, 28)).join("");
  out.push(L(seams, { tone: "faint" }));
  out.push(dark(k.ring(0, 0, 14.5, SOCKET_TOP, P, 40)));
  out.push(L(k.ring(0, 0, 14.5, SOCKET_TOP, P, 40), { tone: "lo" }));
  out.push(L(k.ring(0, 0, BODY_R - 2, SOCKET_TOP, P, 40), { tone: "faint" }));
  return out.join("");
}

function nut() {
  const top = NUT_FROM + NUT_LEN;
  const out = [S(k.cylinder(0, 0, NUT_R, NUT_FROM, NUT_LEN, P, 32, 0.4), { tone: "mid" })];
  out.push(L(k.knurl(0, 0, NUT_R, NUT_FROM, top, 26, P), { tone: "lo" }));
  out.push(dark(k.ring(0, 0, 4.2, top, P, 20)));
  out.push(L(k.ring(0, 0, 5.4, top, P, 24), { tone: "lo" }));
  out.push(L(k.ring(0, 0, 4.2, top, P, 20), { tone: "mid" }));
  return out.join("");
}

function plug() {
  const floor = -LIFT;
  const out = [];
  out.push(S(k.slabOf({ x: -8, y: 140, w: 16, d: 26, r: 3 }, floor, 10, P, 4, 0.4), { tone: "mid" }));
  out.push(L(k.lineOnTop([-8, 146], [8, 146], floor + 10, P), { tone: "faint" }));
  [-5.2, 2.8].forEach((x) => out.push(S(k.slabOf({ x, y: 166, w: 2.4, d: 14, r: 0.8 }, floor + 3, 2.4, P, 2), { tone: "hi", crease: "none" })));
  return out.join("");
}

const middle = (side) => S(walls(OUTER, INNER, BOTTOM_H, MIDDLE_H, side), { tone: "mid", crease: "none" });

// Bombilla de globo Ø60: el vidrio sale de una esfera con un cuello que se abre hasta ella.
const GLASS_FROM = SOCKET_TOP + BULB_NECK;
const GR = BULB_R;
const GC = BULB_GLASS - BULB_R;
const GJ = 36;
const GR0 = 12.5;
const GM0 = 0.12;
const sphereR = (u) => Math.sqrt(Math.max(GR * GR - (u - GC) ** 2, 0));
const sphereSlope = (u) => -(u - GC) / sphereR(u);
function glassR(u) {
  if (u >= GJ) return sphereR(u);
  const t = u / GJ;
  return (2 * t ** 3 - 3 * t ** 2 + 1) * GR0 + (t ** 3 - 2 * t ** 2 + t) * GJ * GM0 + (-2 * t ** 3 + 3 * t ** 2) * sphereR(GJ) + (t ** 3 - t ** 2) * GJ * sphereSlope(GJ);
}
function glassSlope(u) {
  if (u >= GJ) return sphereSlope(Math.min(u, BULB_GLASS - 0.4));
  const t = u / GJ;
  return ((6 * t ** 2 - 6 * t) * GR0 + (3 * t ** 2 - 4 * t + 1) * GJ * GM0 + (-6 * t ** 2 + 6 * t) * sphereR(GJ) + (3 * t ** 2 - 2 * t) * GJ * sphereSlope(GJ)) / GJ;
}

function bulbCap() {
  const out = [S(k.cylinder(0, 0, 13.2, BULB_FROM, BULB_CAP, P, 36), { tone: "mid", crease: "none" })];
  out.push(L([4, 8, 12, 16, 20].map((d) => k.sideArc(0, 0, 13.2, BULB_FROM + d, P, 16)).join(""), { tone: "lo" }));
  return out.join("");
}

function bulbGlass() {
  const out = [S(k.cylinder(0, 0, 10.5, BULB_FROM + BULB_CAP, BULB_NECK, P, 24), { tone: "lo" })];
  const frame = G.frameAlong([0, 0, GLASS_FROM], [0, 0, 1]);
  const profile = [];
  for (let u = 0; u <= BULB_GLASS - 0.4; u += u < 50 ? 3 : 2.5) profile.push([u, glassR(u), 1]);
  profile.push([BULB_GLASS - 0.4, glassR(BULB_GLASS - 0.4), 1]);
  const solid = G.solidOf(profile, frame, P, {
    smooth: { slope: glassSlope, radius: glassR },
  });
  out.push(S(solid, { tone: "hi", lit: true }));
  return out.join("");
}

function topBlock() {
  const out = [];
  const seam = L(k.ringSeam(OUTER, TOP_Z + TOP_H - ROOF, P), { tone: "faint" });
  out.push(S(k.extrude(OUTER, TOP_Z, TOP_H, P, { bevel: 0.6 }), { tone: "mid", inner: seam }));
  out.push(L(k.onTop(outline(6), TOP_Z + TOP_H, P, true), { tone: "faint" }));
  for (const index of [0, 2, 4]) {
    if (!isFacing(index, OUTER)) continue;
    for (let n = 0; n < VENTS; n++) {
      const slot = faceRect(index, OUTER, (n - (VENTS - 1) / 2) * VENT_PITCH, VENT_W, TOP_Z + VENT_FROM, TOP_Z + VENT_FROM + VENT_LEN);
      out.push(dark(slot));
      out.push(L(slot, { tone: "lo" }));
    }
  }
  return out.join("");
}

// Los dos vértices más a izquierda y derecha en pantalla: por ahí corren las guías de montaje.
const screenX = OUTER.map(([x, y]) => at([x, y, 0])[0]);
const EDGES = [screenX.indexOf(Math.min(...screenX)), screenX.indexOf(Math.max(...screenX))].map((index) => OUTER[index]);

// --- Texto ---
const ESTADO = { ok: "dato tuyo", est: "estimada, sin calibre", prop: "propuesta, a confirmar" };
const STEPS = [
  {
    id: "Montada",
    part: "Bu",
    title: "La lámpara montada",
    text: "Tres bloques apilados sobre un casquillo E27. El central es de PLA translúcido y deja ver la bombilla entera; el superior tiene ranuras para sacar el calor.",
    dims: [
      ["Altura total", "250 mm", "est"],
      ["Planta", "lados 110 y 30 mm", "prop"],
      ["Bombilla", "Ø60, 90 fuera del casquillo", "ok"],
    ],
  },
  {
    id: "1",
    part: "S",
    title: "Casquillo sobre la placa",
    text: "Mete el cable de lado por el corte del frente hasta el agujero, y baja el casquillo hasta que apoye por la cúpula. La rosca queda asomando por debajo.",
    dims: [
      ["Entrada del cable", "corte de 8 mm, de arriba abajo", "prop"],
      ["Agujero de la placa", "Ø10,3 (para la rosca Ø10)", "ok"],
      ["Casquillo", "60 mm de largo, Ø40", "ok"],
    ],
  },
  {
    id: "2",
    part: "N",
    title: "Tuerca desde abajo",
    text: "Por el hueco abierto del bloque, enrosca la tuerca moleteada en la rosca hasta apretar la placa. Después deja el cable abajo, en el corte.",
    dims: [
      ["Tuerca", "Ø14 × 20 mm", "ok"],
      ["Corte del cable", "8 mm de ancho", "prop"],
      ["Bloque inferior", "38 mm", "prop"],
    ],
  },
  {
    id: "3",
    part: "M",
    title: "Bloque central",
    text: "Baja el bloque translúcido sobre el reborde del inferior. Encaja a presión: debe quedar a ras, sin holgura visible.",
    dims: [
      ["Altura del bloque central", "162 mm", "prop"],
      ["Reborde de unión", "1,2 mm de grosor, 8 de alto", "prop"],
      ["Holgura a presión", "0,1 mm por lado", "ok"],
    ],
  },
  {
    id: "4",
    part: "Bu",
    title: "Bombilla",
    text: "Por la boca abierta del bloque central, enrosca la bombilla en el casquillo hasta el tope.",
    dims: [
      ["Bombilla fuera del casquillo", "90 mm", "ok"],
      ["Ancho del globo", "60 mm", "ok"],
      ["Aire sobre la punta", "12 mm", "prop"],
    ],
  },
  {
    id: "5",
    part: "T",
    title: "Bloque superior",
    text: "Cierra con el bloque superior: su reborde entra a presión en el central. Las ranuras sacan el calor.",
    dims: [
      ["Altura del bloque superior", "50 mm", "ok"],
      ["Ventilación", "5 ranuras de 3 × 30 por cara", "prop"],
      ["Altura total", "250 mm", "est"],
    ],
    warning: "Solo bombilla LED. En una caja cerrada el PLA se puede ablandar: prueba la lámpara encendida 15–20 min y toca el cuerpo antes de dejarla sola.",
  },
];

const MEDIDAS = [
  ["Altura bloque inferior", "38", "prop"],
  ["Altura bloque central", "162", "prop"],
  ["Altura bloque superior", "50", "ok"],
  ["Altura total", "250", "est"],
  ["Lado largo de la planta (×3)", "110", "prop"],
  ["Lado del corte de cada esquina (×3)", "30", "ok"],
  ["Pared de los bloques", "2", "ok"],
  ["Rosca del casquillo / agujero", "Ø10 / Ø10,3", "ok"],
  ["Tuerca moleteada", "Ø14 × 20", "ok"],
  ["Rosca libre sobre el cuerpo", "≈ 15", "est"],
  ["Grosor de la placa", "4", "prop"],
  ["Entrada del cable (ancho del corte)", "8", "prop"],
  ["Longitud del casquillo (boca a cúpula)", "60", "ok"],
  ["Diámetro del cuerpo del casquillo", "40", "ok"],
  ["Bombilla fuera del casquillo", "90", "ok"],
  ["Ancho del globo de la bombilla", "60", "ok"],
];

const figure = k.figureSvg({
  width: WIDTH,
  height: HEIGHT,
  label:
    "Lámpara de sobremesa en tres bloques hexagonales apilados sobre un casquillo E27: el inferior sujeta el casquillo y deja salir el cable, el central es translúcido y rodea la bombilla, el superior la cierra con ranuras de ventilación. Se monta en cinco pasos: casquillo, tuerca, bloque central, bombilla y bloque superior.",
  body: [
    `<g id="L-cable-below" class="cab"></g>`,
    `<g data-pose="N">${nut()}</g>`,
    `<g id="L-cable-above" class="cab"></g>`,
    `<g id="L-nip-before"></g>`,
    `<g id="L-guide-low" class="guides"></g>`,
    bottomBlock(),
    `<g id="L-cable-outer" class="cab"></g>`,
    `<g data-part="N-plug">${plug()}</g>`,
    `<g id="L-nip-after"></g>`,
    `<g id="L-cable-roof" class="cab"></g>`,
    `<g data-pose="M" data-base="0.42">${middle("back")}</g>`,
    `<g data-pose="T" data-lip="back">${lipTop("back")}</g>`,
    lipBottom("back"),
    `<g id="L-cap-before"></g>`,
    `<g data-pose="S" data-part="S"><g data-nip>${nipple()}</g>${socketBody()}</g>`,
    `<g id="L-cap-after"></g>`,
    `<g data-pose="Bu" data-part="Bu"><g data-cap>${bulbCap()}</g>${bulbGlass()}</g>`,
    lipBottom("front"),
    `<g data-pose="T" data-lip="front">${lipTop("front")}</g>`,
    `<g id="L-guide-high" class="guides"></g>`,
    `<g data-pose="M" data-base="0.42" data-part="M">${middle("front")}</g>`,
    `<g data-pose="T" data-part="T">${topBlock()}</g>`,
  ],
});

// Los elementos que se mueven entre capas (la rosca y el casquillo de la bombilla) se mueven con
// su pieza, así que se sacan de sus grupos y se vuelven a colocar al arrancar la página.
const live = `
const P = ${JSON.stringify(P)};
const HOVER = ${JSON.stringify(HOVER)};
const LIFT = ${LIFT}, REACH = ${REACH.toFixed(2)}, ROOF_Z = ${BOTTOM_H}, CABLE_R = ${CABLE_R};
const NUT_FROM = ${NUT_FROM}, NUT_LEN = ${NUT_LEN}, NIPPLE_FROM = ${NIPPLE_FROM}, BULB_FROM = ${BULB_FROM}, MOUTH = ${SOCKET_TOP};
const EDGES = ${JSON.stringify(EDGES)};
const STEPS = ${JSON.stringify(STEPS)};
const ESTADO = ${JSON.stringify(ESTADO)};
const BOTTOM_Z = ${BOTTOM_H}, TOP_Z = ${TOP_Z};
const stage = document.querySelector(".iso-stage");
const svg = stage.querySelector("svg");
const $ = (selector) => svg.querySelector(selector);
const readout = document.querySelector("[data-readout]");
const still = matchMedia("(prefers-reduced-motion: reduce)");
const nip = $("[data-nip]"), cap = $("[data-cap]");
const layers = { nipBefore: $("#L-nip-before"), nipAfter: $("#L-nip-after"), capBefore: $("#L-cap-before"), capAfter: $("#L-cap-after") };
const cables = { below: $("#L-cable-below"), above: $("#L-cable-above"), outer: $("#L-cable-outer"), roof: $("#L-cable-roof") };
const guideLow = $("#L-guide-low"), guideHigh = $("#L-guide-high");
const scale = P.scale * Math.sqrt(1.6);
for (const group of Object.values(cables)) group.innerHTML = '<path class="cab-edge"/><path class="cab-body"/><path class="cab-shine"/>';
const edge = (g) => g.querySelector(".cab-edge"), body = (g) => g.querySelector(".cab-body"), shine = (g) => g.querySelector(".cab-shine");
const width = 2 * CABLE_R * scale * 0.86;
for (const g of Object.values(cables)) { edge(g).style.strokeWidth = width + 1.3; body(g).style.strokeWidth = width; shine(g).style.strokeWidth = width * 0.3; }

const pose = { S: { h: 0, a: 1 }, N: { h: 0, a: 1 }, M: { h: 0, a: 1 }, Bu: { h: 0, a: 1 }, T: { h: 0, a: 1 }, hang: { h: 0 } };
const targetFor = (step) => ({
  S: { h: step === 1 ? 1 : 0, a: 1 },
  N: { h: step === 1 || step === 2 ? 1 : 0, a: 1 },
  M: { h: step === 3 ? 1 : 0, a: step === 0 || step >= 3 ? 1 : 0 },
  Bu: { h: step === 4 ? 1 : 0, a: step === 0 || step >= 4 ? 1 : 0 },
  T: { h: step === 5 ? 1 : 0, a: step === 0 || step === 5 ? 1 : 0 },
  hang: { h: step === 1 || step === 2 ? 1 : 0 },
});
let step = 0, target = targetFor(step), frame = 0, last = 0, visible = false;
Object.assign(pose, JSON.parse(JSON.stringify(target)));

const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
function route() {
  const N = [0, 0, NIPPLE_FROM + HOVER.S * pose.S.h];
  const zf = 3 - LIFT;
  const hang = [N, [0, 0, zf - 8], [0, 6, zf], [0, 30, zf], [0, 70, zf], [0, 110, zf], [0, 140, zf]];
  const slot = [N, [0, 0, 10], [0, 16, 6], [0, REACH, 6], [0, REACH + 18, 2], [0, 96, zf + 5], [0, 140, zf]];
  const points = hang.map((p, i) => mix(slot[i], p, pose.hang.h));
  const samples = [];
  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[Math.max(0, i - 1)], p1 = points[i], p2 = points[i + 1], p3 = points[Math.min(points.length - 1, i + 2)];
    for (let s = 0; s < 10; s++) {
      const t = s / 10, t2 = t * t, t3 = t2 * t;
      samples.push(p1.map((_, c) => 0.5 * (2 * p1[c] + (-p0[c] + p2[c]) * t + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * t2 + (-p0[c] + 3 * p1[c] - 3 * p2[c] + p3[c]) * t3)));
    }
  }
  samples.push(points[points.length - 1]);
  return samples;
}
function setCable(group, runs) {
  const d = runs.map((run) => run.length > 1 ? run.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join("") : "").join("");
  edge(group).setAttribute("d", d); body(group).setAttribute("d", d); shine(group).setAttribute("d", d);
}
function drawCable() {
  const nutBottom = NUT_FROM + HOVER.N * pose.N.h, nutTop = nutBottom + NUT_LEN;
  const kinds = { below: [], above: [], outer: [], roof: [] };
  let kind = null, run = null;
  for (const p of route()) {
    const inside = Math.abs(p[0]) < 0.6 && Math.abs(p[1]) < 0.6 && p[2] > nutBottom - 0.01 && p[2] < nutTop + 0.01;
    const name = inside ? null : p[1] > REACH + 0.3 ? "outer" : p[2] > ROOF_Z + 0.3 ? "roof" : p[2] >= nutTop ? "above" : "below";
    if (name !== kind) { run = name ? [] : null; if (run) kinds[name].push(run); kind = name; }
    if (run) run.push(iso(p, P));
  }
  for (const key of Object.keys(kinds)) setCable(cables[key], kinds[key]);
}
const guide = (parts) => parts.map(([a, b]) => { const [x1, y1] = iso(a, P), [x2, y2] = iso(b, P); return '<path class="iso-line" data-tone="hi" data-dotted d="M' + x1.toFixed(1) + " " + y1.toFixed(1) + "L" + x2.toFixed(1) + " " + y2.toFixed(1) + '"/><circle class="iso-wire-end" r="1.2" cx="' + x1.toFixed(1) + '" cy="' + y1.toFixed(1) + '"/><circle class="iso-wire-end" r="1.2" cx="' + x2.toFixed(1) + '" cy="' + y2.toFixed(1) + '"/>'; }).join("");
function drawGuides() {
  const low = [], high = [];
  if (pose.M.h > 0.02 && pose.M.a > 0.5) for (const [x, y] of EDGES) low.push([[x, y, BOTTOM_Z + HOVER.M * pose.M.h], [x, y, BOTTOM_Z]]);
  if (pose.T.h > 0.02 && pose.T.a > 0.5) for (const [x, y] of EDGES) low.push([[x, y, TOP_Z + HOVER.T * pose.T.h], [x, y, TOP_Z]]);
  if (pose.Bu.h > 0.02 && pose.Bu.a > 0.5) high.push([[0, 0, BULB_FROM + HOVER.Bu * pose.Bu.h], [0, 0, MOUTH]]);
  guideLow.innerHTML = guide(low); guideHigh.innerHTML = guide(high);
  guideLow.style.opacity = 0.9; guideHigh.style.opacity = 0.9;
}
function apply() {
  svg.querySelectorAll("[data-pose]").forEach((el) => {
    const p = pose[el.dataset.pose];
    el.setAttribute("transform", translateAlong(P, [0, 0, HOVER[el.dataset.pose] * p.h]));
    const base = el.dataset.base ? Number(el.dataset.base) : 1;
    el.style.opacity = p.a * base < 0.01 ? 0 : p.a * base;
  });
  const wantNip = HOVER.S * pose.S.h < 15 ? layers.nipBefore : layers.nipAfter;
  nip.setAttribute("transform", translateAlong(P, [0, 0, HOVER.S * pose.S.h]));
  if (nip.parentNode !== wantNip) wantNip.appendChild(nip);
  const wantCap = BULB_FROM + HOVER.Bu * pose.Bu.h <= MOUTH + 0.5 ? layers.capBefore : layers.capAfter;
  cap.setAttribute("transform", translateAlong(P, [0, 0, HOVER.Bu * pose.Bu.h]));
  if (cap.parentNode !== wantCap) wantCap.appendChild(cap);
  nip.style.opacity = pose.S.a; cap.style.opacity = pose.Bu.a;
  drawCable(); drawGuides();
}
function lightUp() {
  const active = STEPS[step].part;
  svg.querySelectorAll("[data-pose]").forEach((el) => {
    const on = el.dataset.pose === active && el.dataset.lip === undefined && step >= 0;
    el.querySelectorAll(".iso-solid").forEach((solid) => { if (on) solid.setAttribute("data-lit", ""); else solid.removeAttribute("data-lit"); });
  });
  for (const el of [nip, cap]) {
    const on = (el === nip && active === "S") || (el === cap && active === "Bu");
    el.querySelectorAll(".iso-solid").forEach((solid) => { if (on) solid.setAttribute("data-lit", ""); else solid.removeAttribute("data-lit"); });
  }
}
function panel() {
  document.querySelectorAll("[data-step]").forEach((button) => {
    const on = Number(button.dataset.step) === step;
    button.setAttribute("aria-current", on ? "step" : "false");
  });
  const info = STEPS[step];
  document.querySelector("[data-title]").textContent = (step ? "Paso " + step + ". " : "") + info.title;
  document.querySelector("[data-text]").textContent = info.text;
  document.querySelector("[data-dims]").innerHTML = info.dims.map(([name, value, status]) => '<li><span>' + name + '</span><b>' + value + '</b><i data-s="' + status + '">' + ESTADO[status] + '</i></li>').join("");
  const warning = document.querySelector("[data-warning]");
  warning.hidden = !info.warning; warning.textContent = info.warning || "";
  readout.textContent = (step ? "paso " + step + "/5" : "montada") + " · " + info.title.toLowerCase();
  stage.setAttribute("aria-valuenow", String(step)); stage.setAttribute("aria-valuetext", readout.textContent);
}
function go(next) {
  step = (next + STEPS.length) % STEPS.length; target = targetFor(step); lightUp(); panel(); run();
}
function tick(now) {
  const dt = last ? Math.min((now - last) / 1000, 1 / 30) : 1 / 60;
  last = now;
  const calm = still.matches;
  let moving = false;
  for (const key of Object.keys(pose)) {
    for (const field of Object.keys(pose[key])) {
      const want = target[key][field], gap = want - pose[key][field];
      const tau = field === "a" ? 0.18 : 0.34;
      pose[key][field] = calm || Math.abs(gap) < 0.0005 ? want : pose[key][field] + gap * (1 - Math.exp(-dt / tau));
      if (pose[key][field] !== want) moving = true;
    }
  }
  apply();
  frame = visible && moving ? requestAnimationFrame(tick) : 0;
}
const run = () => { if (!frame) { last = 0; frame = requestAnimationFrame(tick); } };
new IntersectionObserver((entries) => { visible = entries[entries.length - 1].isIntersecting; if (visible) run(); }, { rootMargin: "120px 0px" }).observe(stage);
document.querySelectorAll("[data-step]").forEach((button) => button.addEventListener("click", () => go(Number(button.dataset.step))));
document.querySelector("[data-prev]").addEventListener("click", () => go(step - 1));
document.querySelector("[data-next]").addEventListener("click", () => go(step + 1));
stage.addEventListener("keydown", (event) => {
  if (event.key === "ArrowRight" || event.key === "ArrowDown") go(step + 1);
  else if (event.key === "ArrowLeft" || event.key === "ArrowUp") go(step - 1);
  else if (event.key === "Home") go(0);
  else if (event.key === "End") go(STEPS.length - 1);
  else return;
  event.preventDefault();
});
const themeButton = document.querySelector("[data-theme-toggle]");
const setTheme = (name) => { document.body.dataset.theme = name; themeButton.textContent = name === "light" ? "fondo oscuro" : "fondo claro"; };
let saved = null; try { saved = localStorage.getItem("lamp-theme"); } catch {}
setTheme(saved || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"));
themeButton.addEventListener("click", () => { const next = document.body.dataset.theme === "light" ? "dark" : "light"; setTheme(next); try { localStorage.setItem("lamp-theme", next); } catch {} });
apply(); lightUp(); panel();
`;

const page = `
<style>
.slot{fill:var(--anatomy-shade-0);stroke:none}
.iso[data-theme="light"] .slot{fill:#bdbdb7}
.cab path{vector-effect:none;fill:none;stroke-linecap:round;stroke-linejoin:round}
.cab-edge{stroke:var(--anatomy-hi)}
.cab-body{stroke:var(--anatomy-shade-1)}
.cab-shine{stroke:var(--anatomy-top);opacity:.7}
.guides circle{fill:var(--anatomy-paper)}
.iso-stage:focus-visible{outline:1px solid var(--anatomy-mid);outline-offset:4px}
.lamp-head{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:baseline;margin:0 0 20px}
.lamp-head h1{font-size:20px;line-height:1.3;margin:0;color:var(--anatomy-strong);font-weight:600}
.lamp-head p{margin:0;color:var(--anatomy-muted)}
.theme{margin-left:auto;font:12px/1 var(--anatomy-mono);color:var(--anatomy-text);background:transparent;border:1px solid var(--anatomy-lo);padding:8px 11px;cursor:pointer;letter-spacing:.04em}
.theme:hover{border-color:var(--anatomy-mid);color:var(--anatomy-strong)}
.badge{display:inline-block;padding:1px 8px;border:1px solid var(--anatomy-mid);color:var(--anatomy-text);font:11px/1.7 var(--anatomy-mono);letter-spacing:.06em;text-transform:uppercase}
.lamp{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,.9fr);gap:28px;align-items:start}
.lamp .iso-figure{margin:0}
.lamp .iso-plate{padding:48px 12px 54px}
.lamp-side{display:grid;gap:18px;position:sticky;top:24px}
.lamp-nav{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.lamp-nav button{font:12px/1 var(--anatomy-mono);color:var(--anatomy-text);background:transparent;border:1px solid var(--anatomy-lo);padding:8px 11px;cursor:pointer;letter-spacing:.04em}
.lamp-nav button:hover{border-color:var(--anatomy-mid);color:var(--anatomy-strong)}
.lamp-nav button[aria-current="step"]{border-color:var(--anatomy-strong);color:var(--anatomy-strong)}
.lamp-nav .gap{flex:1}
.lamp-side h2{margin:0;font-size:17px;color:var(--anatomy-strong);font-weight:600;line-height:1.35}
.lamp-side p{margin:6px 0 0}
.dims{list-style:none;margin:0;padding:0;display:grid;gap:1px;background:var(--anatomy-faint)}
.dims li{display:grid;grid-template-columns:1.2fr 1.1fr auto;gap:10px;align-items:baseline;background:var(--anatomy-card);padding:7px 0}
.dims span{color:var(--anatomy-muted)}
.dims b{color:var(--anatomy-strong);font-weight:500;font-variant-numeric:tabular-nums}
.dims i,.medidas td:last-child{font:11px/1.4 var(--anatomy-mono);font-style:normal;letter-spacing:.03em;white-space:nowrap}
[data-s="ok"]{color:var(--anatomy-green)}
[data-s="est"]{color:var(--anatomy-red)}
[data-s="prop"]{color:var(--anatomy-blue)}
.warning{margin:0;padding:10px 12px;border-left:2px solid var(--anatomy-red);background:var(--anatomy-card);color:var(--anatomy-text)}
.medidas{margin-top:36px}
.medidas h2{font-size:15px;color:var(--anatomy-strong);margin:0 0 4px;font-weight:600}
.medidas p{margin:0 0 12px;color:var(--anatomy-muted)}
.medidas table{width:100%;border-collapse:collapse}
.medidas td{padding:6px 12px 6px 0;border-bottom:1px solid var(--anatomy-faint);vertical-align:baseline}
.medidas td:nth-child(2){color:var(--anatomy-strong);font-variant-numeric:tabular-nums;white-space:nowrap}
.medidas td:first-child{color:var(--anatomy-text)}
@media (max-width:820px){.lamp{grid-template-columns:minmax(0,1fr)}.lamp-side{position:static}}
</style>
<header class="lamp-head">
  <h1>Lámpara de triángulo truncado</h1>
  <span class="badge">modelo v2 · sin imprimir</span>
  <button class="theme" data-theme-toggle aria-label="Cambiar entre fondo oscuro y claro">fondo claro</button>
  <p>Cómo se ve y cómo se monta. Las cotas marcadas como estimadas o propuestas son provisionales hasta imprimir y medir con calibre.</p>
</header>
<div class="lamp">
${k.plateHtml({
  fig: "Fig 1",
  title: "Lámpara · montaje",
  hint: "← → para cambiar de paso",
  readout: "montada · la lámpara montada",
  keys: [
    { mark: "lit", label: "Pieza de este paso" },
    { mark: "raised", label: "Piezas ya montadas" },
    { mark: "dotted", label: "Recorrido de encaje" },
  ],
  caption:
    "Dibujo hecho a partir de las medidas de la especificación, no del CAD: sirve para entender el montaje, no para medir. El bloque central es translúcido y el cable (Ø6, supuesto) mide 180 cm.",
  body: `<div class="iso-stage" tabindex="0" role="slider" aria-label="Pasos de montaje: flechas izquierda y derecha cambian de paso" aria-valuemin="0" aria-valuemax="5" aria-valuenow="0">${figure}</div>`,
})}
<div class="lamp-side">
  <nav class="lamp-nav" aria-label="Pasos">
    <button data-prev aria-label="Paso anterior">←</button>
    ${STEPS.map((info, index) => `<button data-step="${index}">${info.id}</button>`).join("")}
    <button data-next aria-label="Paso siguiente">→</button>
  </nav>
  <div>
    <h2 data-title></h2>
    <p data-text></p>
  </div>
  <ul class="dims" data-dims></ul>
  <p class="warning" data-warning hidden></p>
</div>
</div>
<section class="medidas">
  <h2>Medidas críticas y su estado</h2>
  <p><span data-s="ok">dato tuyo</span> · <span data-s="est">estimada, sin calibre</span> · <span data-s="prop">propuesta, a confirmar</span>. Fuente: README de la pieza (modelo v2), a fecha de 2026-10-26. La bombilla (Ø60, 90 fuera del casquillo) la mediste tú. Tolerancias propuestas ± 0,5 mm (± 0,2 en la placa).</p>
  <table><tbody>${MEDIDAS.map(([name, value, status]) => `<tr><td>${name}</td><td>${value} mm</td><td data-s="${status}">${ESTADO[status]}</td></tr>`).join("")}</tbody></table>
</section>`;

const file = "lamp.html";
mkdirSync(OUT_DIR, { recursive: true });
writeFileSync(join(OUT_DIR, file), k.pageHtml({ title: "Lámpara de triángulo truncado", theme: "dark", body: page, script: kitScript() + live, width: 1080 }));
console.log("wrote", join(OUT_DIR, file));
