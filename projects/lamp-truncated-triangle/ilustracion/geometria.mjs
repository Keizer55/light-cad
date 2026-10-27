// Geometría de dibujo que comparten las ilustraciones de la lámpara (build.mjs y compuerta.mjs).

// Planta hexagonal de lados alternos, girada 180° para que la entrada del cable mire al visor.
// `inset` desplaza todos los lados hacia dentro; el hexágono queda centrado en el origen.
export function outline(longSide, cornerCut, inset = 0) {
  const shrink = 2 / Math.sqrt(3);
  const long = longSide - shrink * inset;
  const cut = cornerCut - shrink * inset;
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

// Funciones de dibujo ligadas a una cámara `P`. `slotWidth` es el ancho del corte del cable.
export function drawing(k, P, slotWidth) {
  const at = (point) => k.iso(point, P);
  const V = k.towardViewer(P);
  const LIGHT = [-Math.sin((P.azimuth * Math.PI) / 180), Math.cos((P.azimuth * Math.PI) / 180)];
  const shadeOf = (n) => Math.min(3, Math.max(0, Math.floor(((n[0] * LIGHT[0] + n[1] * LIGHT[1] + 1) / 2) * 4)));
  const mix = (p, q, t) => [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t];

  // Un tubo hueco de pared fina: `front` son las paredes que miran al visor (cara exterior) y
  // `back` las del fondo (cara interior), para pintar lo que hay dentro entre las dos mitades.
  // `gap` abre el hueco del corte del cable en la pared delantera (la arista 0): "cut" deja el
  // hueco y "strip" dibuja solo la tira que ocupa, para cerrarla por encima del corte.
  function walls(outer, inner, z, height, side, gap = false) {
    const shades = [[], [], [], []];
    const fills = [];
    const tops = [];
    const outline = [];
    for (let i = 0; i < outer.length; i++) {
      const next = (i + 1) % outer.length;
      const dx = outer[next][0] - outer[i][0];
      const dy = outer[next][1] - outer[i][1];
      const length = Math.hypot(dx, dy);
      const normal = [dy / length, -dx / length];
      const facing = normal[0] * V[0] + normal[1] * V[1] > 1e-9;
      if (facing !== (side === "front")) continue;
      if (gap === "strip" && i !== 0) continue;
      const half = slotWidth / 2 / length;
      let ranges = [[0, 1]];
      if (gap === "cut" && i === 0) ranges = [[0, 0.5 - half], [0.5 + half, 1]];
      if (gap === "strip") ranges = [[0.5 - half, 0.5 + half]];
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

  return { walls, faceRect, isFacing };
}
