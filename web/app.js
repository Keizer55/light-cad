/* Catálogo local de light-cad: SPA por hash sobre manifest.json, sin build ni red. */

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { marked } from "marked";
import DOMPurify from "dompurify";

const app = document.getElementById("app");
const loader = new GLTFLoader();

let manifest = null;
let disposeViewer = null;

const VIEW_NAMES = {
  iso: "Isométrica",
  front: "Frontal",
  top: "Superior",
  side: "Lateral",
};

marked.use({ gfm: true, breaks: false });

/* ---------- utilidades ---------- */

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== null && value !== undefined) node.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined) continue;
    node.append(child);
  }
  return node;
}

function fmtBytes(bytes) {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  if (bytes >= 1024) return `${Math.round(bytes / 1024)} kB`;
  return `${bytes} B`;
}

/** href relativo a `base` resuelto contra la raíz del sitio ('' = raíz). */
function resolveHref(base, href) {
  const parts = base ? base.split("/") : [];
  for (const segment of href.split("/")) {
    if (!segment || segment === ".") continue;
    if (segment === "..") parts.pop();
    else parts.push(segment);
  }
  return parts.join("/");
}

async function fetchText(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${response.status} ${path}`);
  return response.text();
}

/* ---------- markdown -> DOM, con enlaces del catálogo ---------- */

function docById(id) {
  return manifest.docs.find((doc) => doc.id === id) || null;
}

function docByPath(path) {
  return manifest.docs.find((doc) => doc.path === path) || null;
}

function pieceByReadmePath(path) {
  return manifest.pieces.find((piece) => piece.readme === path) || null;
}

/**
 * Renderiza `md` dentro de `container`, con `base` el directorio del fichero en el
 * sitio. El HTML pasa por DOMPurify: hoy todo el contenido es del repo, pero si
 * algún día se renderiza texto ajeno, un `<script>` en el markdown no debería
 * ejecutarse. Los enlaces que resuelven a otro documento o pieza del catálogo se
 * convierten en rutas hash; los que no resuelven a nada se dejan como texto, para
 * no enseñar enlaces rotos.
 */
function renderMarkdown(md, container, base, { stripTitle = false, stripLeadQuote = false } = {}) {
  container.innerHTML = DOMPurify.sanitize(marked.parse(md));
  if (stripTitle && container.firstElementChild?.tagName === "H1") {
    container.firstElementChild.remove();
  }
  if (stripLeadQuote && container.firstElementChild?.tagName === "BLOCKQUOTE") {
    container.firstElementChild.remove();
  }
  fixLinks(container, base);
}

/** Un fragmento de markdown en línea (una celda de tabla) dentro de `node`, ya saneado. */
function renderInline(md, node, base) {
  node.innerHTML = DOMPurify.sanitize(marked.parseInline(md));
  fixLinks(node, base);
}

/** El markdown en línea de `md` como texto plano, sin enlaces ni formato (para una tarjeta). */
function plainInline(md) {
  const node = document.createElement("span");
  node.innerHTML = DOMPurify.sanitize(marked.parseInline(md));
  return node.textContent;
}

// Extensiones de imagen que un README enlaza y que el build copia al lado del HTML.
const IMAGE_LINK = /\.(?:jpe?g|png|gif|webp|avif|svg)$/i;

function fixLinks(container, base) {
  for (const link of container.querySelectorAll("a[href]")) {
    const href = link.getAttribute("href");
    if (href.startsWith("#") || /^[a-z][a-z0-9+.-]*:/i.test(href)) continue;
    const [path, anchor] = href.split("#");

    if (/\.(?:py|mjs|js)$/i.test(path)) {
      // El script no se copia al catálogo: mejor texto plano que un enlace roto.
      link.replaceWith(document.createTextNode(link.textContent));
      continue;
    }

    const resolved = resolveHref(base, path);
    if (IMAGE_LINK.test(path)) {
      // La imagen sí está en el sitio (parts/<pieza>/): se enlaza a su ruta resuelta.
      link.setAttribute("href", anchor ? `${resolved}#${anchor}` : resolved);
      continue;
    }
    const doc = docByPath(resolved);
    const piece = doc ? null : pieceByReadmePath(resolved);
    if (doc) {
      link.setAttribute("href", `#/doc/${doc.id}${anchor ? "#" + anchor : ""}`);
    } else if (piece) {
      link.setAttribute("href", `#/piece/${piece.id}`);
    } else if (path.endsWith(".md")) {
      link.replaceWith(document.createTextNode(link.textContent));
    }
  }

  for (const img of container.querySelectorAll("img[src]")) {
    const src = img.getAttribute("src");
    if (/^[a-z][a-z0-9+.-]*:/i.test(src)) continue;
    img.setAttribute("src", resolveHref(base, src));
  }
}

/* ---------- visor 3D ---------- */

// El glTF es Y-up: un punto de CAD (x, y, z) está en el visor en (x, z, -y).
const CAD_AXES = {
  X: new THREE.Vector3(1, 0, 0),
  Y: new THREE.Vector3(0, 0, -1),
  Z: new THREE.Vector3(0, 1, 0),
};
// Las mismas vistas que scripts/render.py. La superior se separa un poco del polo, porque
// OrbitControls no define la orientación mirando justo en el eje vertical.
const VIEW_DIRECTIONS = {
  iso: new THREE.Vector3(1, 1, 1),
  front: new THREE.Vector3(0, 0, 1),
  top: new THREE.Vector3(0, 1, 0.001),
  side: new THREE.Vector3(1, 0, 0),
};
const VIEW_LABELS = [
  ["iso", "Isométrica"],
  ["front", "Frontal"],
  ["top", "Superior"],
  ["side", "Lateral"],
];
const INITIAL_VIEW = new THREE.Vector3(0.7, 0.5, 1);
const EDGE_ANGLE = 30; // grados: por debajo, la cara se considera curva y no se dibuja arista
const XRAY_OPACITY = 0.22;
const GHOST_COLOR = 0xf59e0b; // modelo anterior al comparar: ámbar, que no es color de ninguna pieza
const GHOST_OPACITY = 0.3;
const SVG_NS = "http://www.w3.org/2000/svg";

/** Punto de CAD [x, y, z] en el espacio del visor (Y arriba). */
function cadToViewer([x, y, z]) {
  return new THREE.Vector3()
    .addScaledVector(CAD_AXES.X, x)
    .addScaledVector(CAD_AXES.Y, y)
    .addScaledVector(CAD_AXES.Z, z);
}

/** Punto del visor de vuelta a CAD, redondeado a 0,1 µm. */
function viewerToCad(point) {
  return [CAD_AXES.X, CAD_AXES.Y, CAD_AXES.Z].map(
    (axis) => Math.round(point.dot(axis) * 1e4) / 1e4
  );
}

function svgEl(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
}

function defaultMaterial() {
  return new THREE.MeshStandardMaterial({
    color: 0xc4cad2,
    roughness: 0.55,
    metalness: 0.05,
  });
}

function applyBlockStyle(material, block) {
  if (block.color) material.color = new THREE.Color(block.color);
  const alpha = block.alpha ?? 1;
  if (alpha < 1) {
    material.transparent = true;
    material.opacity = alpha;
    material.side = THREE.DoubleSide;
  }
  return material;
}

/** Crea el visor dentro de `canvas` para la pieza; devuelve la función de limpieza. */
function createViewer(canvas, piece) {
  // El stencil rellena la sección del plano de corte (ver buildCaps).
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, stencil: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

  const scene = new THREE.Scene();
  const scheme = matchMedia("(prefers-color-scheme: dark)");
  scene.background = new THREE.Color(scheme.matches ? 0x1a1f26 : 0xffffff);

  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 5000);
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;

  scene.add(new THREE.AmbientLight(0xffffff, 0.55));
  const sun = new THREE.DirectionalLight(0xffffff, 1.4);
  sun.position.set(1, 2, 1.5);
  scene.add(sun);
  const fill = new THREE.DirectionalLight(0xffffff, 0.5);
  fill.position.set(-1.5, -0.5, -1);
  scene.add(fill);

  const group = new THREE.Group();
  scene.add(group);

  let grid = null;

  /** Encuadra todo el modelo mirando desde `direction`. */
  function frameFrom(direction) {
    const box = new THREE.Box3().setFromObject(group);
    if (box.isEmpty()) return;
    const center = box.getCenter(new THREE.Vector3());
    const radius = box.getBoundingSphere(new THREE.Sphere()).radius;
    const distance = radius / Math.sin((camera.fov * Math.PI) / 360);
    camera.position.copy(
      center.clone().add(direction.clone().normalize().multiplyScalar(distance * 1.15))
    );
    camera.near = Math.max(distance / 100, 0.01);
    camera.far = distance * 100;
    camera.updateProjectionMatrix();
    controls.target.copy(center);

    if (grid) scene.remove(grid);
    const size = Math.ceil(radius * 4 / 10) * 10;
    grid = new THREE.GridHelper(size, Math.max(size / 10, 4), 0x8a939d, 0xd7dce2);
    grid.position.y = box.min.y;
    styleGrid();
    scene.add(grid);
    controls.update();
  }

  function styleGrid() {
    grid.material.transparent = scheme.matches;
    grid.material.opacity = scheme.matches ? 0.35 : 1;
    grid.material.needsUpdate = true;
  }

  // Si cambia el tema del sistema con la página abierta, fondo y rejilla lo siguen.
  function onSchemeChange() {
    scene.background.set(scheme.matches ? 0x1a1f26 : 0xffffff);
    if (grid) styleGrid();
  }
  scheme.addEventListener("change", onSchemeChange);

  /** Reencuadra sin cambiar la orientación que haya elegido el usuario. */
  function fitView() {
    frameFrom(camera.position.clone().sub(controls.target));
  }

  function setView(name) {
    if (VIEW_DIRECTIONS[name]) frameFrom(VIEW_DIRECTIONS[name]);
  }

  // Plano de corte: en `cut.fraction` del tamaño del modelo a lo largo del eje elegido.
  const cutPlane = new THREE.Plane(new THREE.Vector3(0, -1, 0), 0);
  const cut = { axis: null, fraction: 0.5, flip: false };
  const capGroup = new THREE.Group();
  capGroup.visible = false;
  scene.add(capGroup);
  const capGeometry = new THREE.PlaneGeometry(1, 1);
  const stencilMaterial = (side, operation) =>
    new THREE.MeshBasicMaterial({
      side,
      clippingPlanes: [cutPlane],
      depthWrite: false,
      depthTest: false,
      colorWrite: false,
      stencilWrite: true,
      stencilFunc: THREE.AlwaysStencilFunc,
      stencilFail: operation,
      stencilZFail: operation,
      stencilZPass: operation,
    });
  const stencilBack = stencilMaterial(THREE.BackSide, THREE.IncrementWrapStencilOp);
  const stencilFront = stencilMaterial(THREE.FrontSide, THREE.DecrementWrapStencilOp);
  const edgeMaterial = new THREE.LineBasicMaterial({
    color: 0x14181d,
    transparent: true,
    opacity: 0.55,
    clippingPlanes: [cutPlane],
  });

  /**
   * Tapa de la sección de cada bloque. Cada malla marca en el stencil los píxeles donde el plano
   * queda dentro del sólido (caras traseras menos delanteras) y la tapa se pinta solo ahí, de modo
   * que un corte enseña paredes macizas y no una cáscara hueca. El stencil se limpia tras cada
   * bloque para que no se mezclen entre sí.
   */
  function buildCaps(entry, index) {
    const color = new THREE.Color(entry.block.color || 0xc4cad2).lerp(new THREE.Color(0xe0562b), 0.55);
    for (const mesh of entry.meshes) {
      for (const material of [stencilBack, stencilFront]) {
        const stencil = new THREE.Mesh(mesh.geometry, material);
        stencil.renderOrder = index * 2 + 1;
        stencil.visible = cut.axis !== null;
        stencilMeshes.push(stencil);
        mesh.add(stencil);
      }
    }
    const cap = new THREE.Mesh(
      capGeometry,
      new THREE.MeshStandardMaterial({
        color,
        roughness: 0.8,
        side: THREE.DoubleSide,
        stencilWrite: true,
        stencilRef: 0,
        stencilFunc: THREE.NotEqualStencilFunc,
        stencilFail: THREE.ReplaceStencilOp,
        stencilZFail: THREE.ReplaceStencilOp,
        stencilZPass: THREE.ReplaceStencilOp,
      })
    );
    cap.renderOrder = index * 2 + 2;
    cap.userData.block = entry.block.name;
    cap.visible = !hidden.has(entry.block.name);
    cap.onAfterRender = (renderingContext) => renderingContext.clearStencil();
    caps.push(cap);
    capGroup.add(cap);
  }

  /** Coloca plano y tapas según el estado de `cut` y avisa de la posición en mm de CAD. */
  function updateCut() {
    const active = cut.axis !== null && blockRoots.length > 0;
    renderer.localClippingEnabled = active;
    capGroup.visible = active;
    stencilMeshes.forEach((mesh) => {
      mesh.visible = active;
    });
    let value = null;
    let range = null;
    if (active) {
      const axis = CAD_AXES[cut.axis];
      const box = new THREE.Box3().setFromObject(group);
      const ends = [axis.dot(box.min), axis.dot(box.max)];
      range = [Math.min(...ends), Math.max(...ends)];
      value = range[0] + (range[1] - range[0]) * cut.fraction;
      // Sin invertir se quita la parte que queda hacia la cámara en la vista fija de ese eje
      // (frontal mira desde -Y; lateral, desde +X; superior, desde +Z): la sección queda de cara.
      const keepAbove = (cut.axis === "Y") !== cut.flip;
      cutPlane.normal.copy(axis).multiplyScalar(keepAbove ? 1 : -1);
      cutPlane.constant = keepAbove ? -value : value;
      const size = box.getSize(new THREE.Vector3()).length() * 2;
      const center = box.getCenter(new THREE.Vector3());
      caps.forEach((cap) => {
        cap.position.copy(cutPlane.projectPoint(center, new THREE.Vector3()));
        cap.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), cutPlane.normal);
        cap.scale.setScalar(size);
      });
    }
    canvas.dispatchEvent(
      new CustomEvent("cut-changed", { detail: { axis: active ? cut.axis : null, value } })
    );
  }

  let showEdges = true;
  let xray = false;

  function applyDisplayMode() {
    edgeLines.forEach((line) => {
      line.visible = showEdges;
    });
    materials.forEach((material) => {
      const base = material.userData.base;
      material.transparent = xray || base.transparent;
      material.opacity = xray ? Math.min(base.opacity, XRAY_OPACITY) : base.opacity;
      material.depthWrite = xray ? false : base.depthWrite;
      material.side = xray ? THREE.DoubleSide : base.side;
      material.needsUpdate = true;
    });
  }

  // Estado de los bloques cargados. `loadBlocks` los sustituye enteros (al regenerar con otros
  // parámetros); los toggles y el explode se conservan entre cargas.
  let blockRoots = [];
  let origins = [];
  let offsets = null;
  let meshes = [];
  let materials = [];
  let stencilMeshes = [];
  let edgeLines = [];
  let caps = [];
  let modelSize = null;
  let explodeFactor = 0;
  let loadToken = 0;
  let firstLoad = true;
  const hidden = new Set();
  const EXPLODE_GAIN = 1.0; // con el control al máximo, cada bloque dobla su distancia al centro
  let blockNames = [];

  // Cota seleccionada: una línea SVG sobre el canvas entre los dos puntos medidos (en CAD) y su
  // valor. Es 2D a propósito: se ve entera desde cualquier vista y con cualquier corte, y se
  // recoloca en cada fotograma desde los puntos 3D. Los puntos son del modelo montado, así que con
  // el explode no siguen a ningún bloque: la cota se oculta mientras los bloques estén separados.
  const stage = canvas.parentElement;
  const dimSvg = svgEl("svg", { class: "dim-overlay", "aria-hidden": "true" });
  const dimLine = svgEl("line", { class: "dim-line" });
  const dimTicks = [svgEl("line", { class: "dim-tick" }), svgEl("line", { class: "dim-tick" })];
  const dimLabel = el("div", { class: "dim-label", "aria-hidden": "true" });
  dimSvg.append(dimLine, ...dimTicks);
  stage.append(dimSvg, dimLabel);
  dimSvg.style.display = dimLabel.style.display = "none";
  let dimension = null; // {label, text, points: [Vector3, Vector3]}
  let dimState = "";
  const screenEnds = [new THREE.Vector3(), new THREE.Vector3()];

  /** Muestra u oculta la cota según haya una y los bloques estén juntos; avisa si cambia. */
  function refreshDimension() {
    const shown = dimension !== null && explodeFactor === 0;
    dimSvg.style.display = dimLabel.style.display = shown ? "" : "none";
    const exploded = dimension !== null && explodeFactor > 0;
    const state = `${dimension?.label}|${dimension?.text}|${shown}|${exploded}`;
    if (state === dimState) return;
    dimState = state;
    canvas.dispatchEvent(
      new CustomEvent("dimension-changed", {
        detail: {
          label: dimension?.label ?? null,
          text: dimension?.text ?? null,
          shown,
          exploded,
          // Lo que se dibuja, devuelto a CAD: así se puede comprobar contra el valor medido.
          ends: shown ? dimension.points.map(viewerToCad) : null,
        },
      })
    );
  }

  /** Coloca la línea y la etiqueta de la cota según la cámara de este fotograma. */
  function updateDimension() {
    if (dimension === null || explodeFactor !== 0) return;
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    let behind = false;
    dimension.points.forEach((point, index) => {
      const end = screenEnds[index].copy(point).project(camera);
      behind = behind || end.z > 1;
      end.set(((end.x + 1) / 2) * width, ((1 - end.y) / 2) * height, 0);
    });
    dimSvg.style.display = dimLabel.style.display = behind ? "none" : "";
    if (behind) return;
    const [a, b] = screenEnds;
    dimSvg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    dimLine.setAttribute("x1", a.x);
    dimLine.setAttribute("y1", a.y);
    dimLine.setAttribute("x2", b.x);
    dimLine.setAttribute("y2", b.y);
    // Un trazo cruzado en cada extremo, perpendicular a la línea tal como se ve.
    const along = new THREE.Vector2(b.x - a.x, b.y - a.y);
    const normal =
      along.lengthSq() > 1e-6
        ? new THREE.Vector2(-along.y, along.x).normalize()
        : new THREE.Vector2(0, 1);
    [a, b].forEach((end, index) => {
      dimTicks[index].setAttribute("x1", end.x - normal.x * 7);
      dimTicks[index].setAttribute("y1", end.y - normal.y * 7);
      dimTicks[index].setAttribute("x2", end.x + normal.x * 7);
      dimTicks[index].setAttribute("y2", end.y + normal.y * 7);
    });
    // Con el corte puesto, un extremo en la parte quitada deja la cota en el aire: se avisa.
    const removed =
      cut.axis !== null && dimension.points.some((point) => cutPlane.distanceToPoint(point) < -1e-6);
    const text = removed ? `${dimension.text} · en la parte quitada` : dimension.text;
    dimSvg.classList.toggle("removed", removed);
    if (dimLabel.textContent !== text) dimLabel.textContent = text;
    dimLabel.style.left = `${(a.x + b.x) / 2}px`;
    dimLabel.style.top = `${(a.y + b.y) / 2}px`;
  }

  /** Señala {label, value, ends: [[x,y,z],[x,y,z]]} (CAD, mm) o quita la cota actual (null). */
  function setDimension(next) {
    dimension = next
      ? { label: next.label, text: `${fmtNumber(next.value)} mm`, points: next.ends.map(cadToViewer) }
      : null;
    refreshDimension();
  }

  // Modelo anterior (al regenerar): los bloques de la carga previa, translúcidos y de otro color,
  // sobre el nuevo. Cada uno se mueve con el explode del bloque nuevo del mismo nombre y se oculta
  // con el suyo. Viven fuera de `group` para no contar en el encuadre, el tamaño ni el explode. El
  // plano de corte también los recorta, pero sin tapa.
  const ghostGroup = new THREE.Group();
  scene.add(ghostGroup);
  const ghostMaterial = new THREE.MeshBasicMaterial({
    color: GHOST_COLOR,
    transparent: true,
    opacity: GHOST_OPACITY,
    depthWrite: false,
    side: THREE.DoubleSide,
    clippingPlanes: [cutPlane],
  });
  const ghostEdgeMaterial = new THREE.LineBasicMaterial({
    color: GHOST_COLOR,
    transparent: true,
    opacity: 0.8,
    clippingPlanes: [cutPlane],
  });
  let ghosts = []; // [{name, root, origin}]
  let ghostOn = true;
  let ghostToken = 0;
  let shownBlocks = null; // los bloques de la última carga completada

  function disposeRoot(root) {
    root.traverse((object) => object.geometry?.dispose()); // los materiales del modelo anterior son compartidos
  }

  function placeGhosts() {
    ghosts.forEach((ghost) => {
      const index = blockNames.indexOf(ghost.name);
      ghost.root.position.copy(ghost.origin);
      if (offsets && index >= 0) {
        ghost.root.position.addScaledVector(offsets[index], explodeFactor * EXPLODE_GAIN);
      }
      ghost.root.visible = ghostOn && !hidden.has(ghost.name);
    });
  }

  function clearGhost() {
    ghostToken += 1;
    const had = ghosts.length > 0;
    ghosts.forEach(({ root }) => {
      ghostGroup.remove(root);
      disposeRoot(root);
    });
    ghosts = [];
    if (had) {
      canvas.dispatchEvent(
        new CustomEvent("ghost-changed", { detail: { available: false, label: "" } })
      );
    }
  }

  /** Muestra `blocks` como modelo anterior; una carga más nueva descarta a la anterior. */
  function loadGhost(blocks, label = "") {
    const token = ++ghostToken;
    return Promise.all(
      blocks.map(async (block) => {
        const gltf = await loader.loadAsync(block.glb);
        gltf.scene.scale.setScalar(1000);
        return { name: block.name, root: gltf.scene };
      })
    )
      .then((loaded) => {
        if (token !== ghostToken) return loaded.forEach(({ root }) => disposeRoot(root));
        ghosts.forEach(({ root }) => {
          ghostGroup.remove(root);
          disposeRoot(root);
        });
        ghostOn = true;
        ghosts = loaded.map(({ name, root }) => {
          root.traverse((child) => {
            if (!child.isMesh) return;
            child.material = ghostMaterial;
            child.renderOrder = 100;
            child.add(
              new THREE.LineSegments(
                new THREE.EdgesGeometry(child.geometry, EDGE_ANGLE),
                ghostEdgeMaterial
              )
            );
          });
          ghostGroup.add(root);
          return { name, root, origin: root.position.clone() };
        });
        placeGhosts();
        canvas.dispatchEvent(
          new CustomEvent("ghost-changed", { detail: { available: true, label } })
        );
      })
      .catch(() => {
        if (token === ghostToken) clearGhost();
      });
  }

  /** Bloque en su posición de montaje -> su desplazamiento respecto al centro del conjunto. */
  function explodeOffsets() {
    const whole = new THREE.Box3().setFromObject(group);
    const global = whole.getCenter(new THREE.Vector3());
    return blockRoots.map((root) =>
      new THREE.Box3().setFromObject(root).getCenter(new THREE.Vector3()).sub(global)
    );
  }

  function setExplode(factor) {
    explodeFactor = factor;
    if (!offsets) return;
    // Cada bloque se aleja del centro en proporción a lo lejos que ya está de él, como en un
    // despiece: así dos bloques apilados por el mismo lado del centro (central y superior) se
    // separan entre sí, cosa que una dirección normalizada no hacía (se movían a la vez).
    // Se mueve el nodo raíz de cada bloque, no el mesh: la raíz está en mm de mundo, mientras
    // un mesh puede vivir bajo la rotación Z-up→Y-up del glTF (metros). Los desplazamientos son
    // los del conjunto montado, fijados al cargar, para que el explode no se realimente.
    blockRoots.forEach((root, index) => {
      root.position.copy(origins[index]).addScaledVector(offsets[index], factor * EXPLODE_GAIN);
    });
    placeGhosts();
    refreshDimension();
    updateCut();
  }

  function clearBlocks() {
    blockRoots.forEach((root) => {
      group.remove(root);
      root.traverse((object) => {
        if (object.geometry) object.geometry.dispose();
      });
    });
    materials.forEach((material) => material.dispose());
    caps.forEach((cap) => {
      capGroup.remove(cap);
      cap.material.dispose();
    });
    blockRoots = [];
    blockNames = [];
    origins = [];
    offsets = null;
    meshes = [];
    materials = [];
    stencilMeshes = [];
    edgeLines = [];
    caps = [];
  }

  /**
   * Carga (o sustituye) los bloques del visor. Una carga más nueva descarta a la anterior. Con
   * `compare`, los bloques que había antes quedan como modelo anterior; sin él, se quita.
   */
  function loadBlocks(blocks, { compare = false } = {}) {
    const token = ++loadToken;
    canvas.dispatchEvent(new CustomEvent("blocks-loading"));
    const pending = blocks.map(async (block) => {
      const gltf = await loader.loadAsync(block.glb);
      const root = gltf.scene;
      root.scale.setScalar(1000); // glTF en metros; el repo trabaja en mm
      const loaded = { root, block, meshes: [], materials: [] };
      root.traverse((child) => {
        if (!child.isMesh) return;
        const material = applyBlockStyle(child.material || defaultMaterial(), block);
        material.clippingPlanes = [cutPlane];
        // Deja las aristas por delante de las caras que las forman.
        material.polygonOffset = true;
        material.polygonOffsetFactor = 1;
        material.polygonOffsetUnits = 1;
        material.userData.base = {
          transparent: material.transparent,
          opacity: material.opacity,
          depthWrite: material.depthWrite,
          side: material.side,
        };
        child.material = material;
        child.userData.block = block.name;
        loaded.materials.push(material);
        loaded.meshes.push(child);
      });
      return loaded;
    });

    return Promise.all(pending)
      .then((loaded) => {
        if (token !== loadToken) return;
        clearBlocks();
        loaded.forEach((entry, index) => {
          group.add(entry.root);
          blockRoots.push(entry.root);
          blockNames.push(entry.block.name);
          origins.push(entry.root.position.clone());
          meshes.push(...entry.meshes);
          materials.push(...entry.materials);
          for (const mesh of entry.meshes) {
            const edges = new THREE.LineSegments(
              new THREE.EdgesGeometry(mesh.geometry, EDGE_ANGLE),
              edgeMaterial
            );
            edgeLines.push(edges);
            mesh.add(edges);
          }
          buildCaps(entry, index);
        });
        meshes.forEach((mesh) => {
          mesh.visible = !hidden.has(mesh.userData.block);
        });
        applyDisplayMode();
        offsets = explodeOffsets();
        const size = new THREE.Box3().setFromObject(group).getSize(new THREE.Vector3());
        modelSize = { x: size.x, y: size.z, z: size.y }; // ejes de CAD: el glTF es Y-up
        setExplode(explodeFactor);
        // Al regenerar se conserva la cámara, para comparar; "Encuadre" la reencuadra.
        if (firstLoad) frameFrom(INITIAL_VIEW);
        firstLoad = false;
        const previous = shownBlocks;
        shownBlocks = blocks;
        const urls = (list) => list.map((block) => block.glb).join();
        // Los mismos ficheros que ya se ven no son un cambio: se deja el modelo anterior como esté.
        if (!compare) clearGhost();
        else if (previous && urls(previous) !== urls(blocks)) loadGhost(previous);
        canvas.dispatchEvent(new CustomEvent("blocks-ready"));
      })
      .catch((error) => {
        if (token !== loadToken) return;
        canvas.dispatchEvent(
          new CustomEvent("blocks-error", { detail: String(error.message || error) })
        );
      });
  }

  loadBlocks(piece.blocks);

  function resize() {
    const { clientWidth, clientHeight } = canvas;
    if (!clientWidth || !clientHeight) return;
    renderer.setSize(clientWidth, clientHeight, false);
    camera.aspect = clientWidth / clientHeight;
    camera.updateProjectionMatrix();
  }
  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  resize();

  let frame = 0;
  function loop() {
    frame = requestAnimationFrame(loop);
    controls.update();
    updateDimension();
    renderer.render(scene, camera);
  }
  loop();

  return {
    fitView,
    setView,
    setExplode,
    loadBlocks,
    loadGhost,
    clearGhost,
    getSize: () => modelSize,
    setDimension,
    setGhost(visible) {
      ghostOn = visible;
      placeGhosts();
    },
    setCut(changes) {
      Object.assign(cut, changes);
      updateCut();
    },
    setEdges(visible) {
      showEdges = visible;
      applyDisplayMode();
    },
    setXray(enabled) {
      xray = enabled;
      applyDisplayMode();
    },
    setVisible(blockName, visible) {
      if (visible) hidden.delete(blockName);
      else hidden.add(blockName);
      meshes.forEach((mesh) => {
        if (mesh.userData.block === blockName) mesh.visible = visible;
      });
      caps.forEach((cap) => {
        if (cap.userData.block === blockName) cap.visible = visible;
      });
      placeGhosts();
    },
    dispose() {
      loadToken += 1; // una carga en vuelo ya no debe tocar la escena
      cancelAnimationFrame(frame);
      scheme.removeEventListener("change", onSchemeChange);
      observer.disconnect();
      controls.dispose();
      clearBlocks();
      clearGhost();
      scene.remove(ghostGroup);
      ghostMaterial.dispose();
      ghostEdgeMaterial.dispose();
      dimSvg.remove();
      dimLabel.remove();
      capGeometry.dispose();
      stencilBack.dispose();
      stencilFront.dispose();
      edgeMaterial.dispose();
      renderer.dispose();
    },
  };
}

/* ---------- páginas ---------- */

function setActiveNav(name) {
  document.querySelectorAll("#nav a").forEach((link) => {
    const active = link.dataset.nav === name;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
}

// Lifecycle stages, in the order of the README template's status line. The stage of a piece is
// the first of these emoji that appears in its status text.
const STAGES = [
  ["🔲", "Especificación"],
  ["🚧", "Modelando"],
  ["🖨️", "Impresa"],
  ["✅", "En uso"],
];

function stageOf(piece) {
  const found = STAGES.find(([emoji]) => (piece.status || "").includes(emoji));
  return found ? found[0] : "";
}

/** Etapa corta para la tarjeta ("🚧 Modelando"); el estado completo va en el `title`. */
function stageBadge(piece) {
  const emoji = stageOf(piece);
  if (!emoji) return piece.status;
  const [, label] = STAGES.find(([mark]) => mark === emoji);
  return `${emoji} ${label}`;
}

function printCount(piece) {
  return piece.prints ? piece.prints.rows.length : 0;
}

/** Texto en minúsculas y sin acentos, para buscar sin fijarse en ellos. */
function fold(text) {
  return String(text ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

/** Las piezas de calibración siguen el prefijo `calibration-` en projects/. */
function isCalibration(piece) {
  return piece.id.startsWith("calibration-");
}

// Filtros del catálogo: se conservan al ir a una pieza y volver.
const catalogFilter = { query: "", scope: "", stage: "", printed: "", kind: "" };

function pieceMatches(piece, filter) {
  if (filter.scope === "calibration" && !isCalibration(piece)) return false;
  if (filter.scope === "parts" && isCalibration(piece)) return false;
  if (filter.stage && stageOf(piece) !== filter.stage) return false;
  if (filter.printed === "yes" && printCount(piece) === 0) return false;
  if (filter.printed === "no" && printCount(piece) > 0) return false;
  if (filter.kind === "assembly" && piece.blocks.length < 2) return false;
  if (filter.kind === "single" && piece.blocks.length > 1) return false;
  if (filter.kind === "params" && !(piece.params || []).length) return false;
  const terms = fold(filter.query).split(/\s+/).filter(Boolean);
  if (!terms.length) return true;
  const haystack = fold(
    [
      piece.id,
      piece.title,
      piece.description,
      piece.status,
      piece.blocks.map((block) => block.name).join(" "),
    ].join(" ")
  );
  return terms.every((term) => haystack.includes(term));
}

function pieceCard(piece) {
  const prints = printCount(piece);
  return el(
    "a",
    { class: "card", href: `#/piece/${piece.id}` },
    piece.thumbnail
      ? el("img", { src: piece.thumbnail, alt: `Render de ${piece.title}`, loading: "lazy" })
      : el("div", { class: "card-body" }, "Sin render"),
    el(
      "div",
      { class: "card-body" },
      // La carpeta de la pieza: es el nombre de sus ficheros (projects/<id>, exports/<id>.stl).
      el(
        "div",
        { class: "card-head" },
        el("div", { class: "card-id" }, piece.id),
        isCalibration(piece) ? el("span", { class: "badge calibration" }, "calibración") : null
      ),
      el("div", { class: "card-title" }, piece.title),
      piece.description
        ? el("div", { class: "card-desc" }, plainInline(piece.description))
        : null,
      el(
        "div",
        { class: "badges" },
        piece.status
          ? el("span", { class: "badge", title: piece.status }, stageBadge(piece))
          : null,
        el(
          "span",
          { class: `badge ${prints ? "printed" : "unprinted"}` },
          prints ? `${prints} ${prints === 1 ? "impresión" : "impresiones"}` : "sin imprimir"
        ),
        piece.validation === "validated"
          ? el("span", { class: "badge printed" }, "✓ validada")
          : piece.validation === "changed-since-validated"
            ? el("span", { class: "badge calibration" }, "cambios sin validar")
            : null
      )
    )
  );
}

/** Tarjeta de la cama combinada de fase 2 (calibration-holes, calibration-clearance y calibration-walls). */
function buildCalibrationPlateCard() {
  const status = el("p", { class: "params-status muted", role: "status" });
  const result = el("div", { class: "slice-result" });
  const openBtn = el("button", { class: "btn primary", type: "button" }, "Abrir cama combinada en Bambu Studio");
  const sliceBtn = el("button", { class: "btn", type: "button" }, "Laminar cama combinada");

  async function runPreset(action) {
    openBtn.disabled = true;
    sliceBtn.disabled = true;
    result.replaceChildren();
    status.className = "params-status muted";
    status.textContent =
      action === "open"
        ? "Preparando la cama combinada… (unos segundos)"
        : "Laminando la cama combinada… (puede tardar un minuto)";
    let httpStatus = 0;
    try {
      const response = await fetch("/api/plate-preset", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ preset: "calibration", action }),
      });
      httpStatus = response.status;
      let data = null;
      try {
        data = await response.json();
      } catch {
        /* respuesta no JSON: cubierta abajo */
      }
      if (httpStatus === 404 || httpStatus === 405) {
        throw new Error(
          "Reinicia scripts/serve_catalog.py para activar /api/plate-preset, o ejecuta: " +
            ".\\.venv\\Scripts\\python.exe scripts\\plate.py calibration-holes calibration-clearance calibration-walls --name calibration --open"
        );
      }
      if (!response.ok) throw new Error(data?.error || `HTTP ${httpStatus}`);
      if (action === "open") {
        const count = (data.files || []).length;
        status.className = "params-status ok";
        status.textContent =
          `Abierta en Bambu Studio (${count} ${count === 1 ? "cama" : "camas"}). ` +
          "Elige impresora, filamento y proceso sin soportes, y lamina.";
      } else {
        let count = 0;
        for (const report of data.reports || []) {
          const applied = Object.entries(report.overrides || {}).map(
            ([k, v]) => `${k}=${Array.isArray(v) ? v.join(",") : v}`
          );
          for (const plate of report.plates || []) {
            count += 1;
            result.append(
              el("h4", {}, `${report.plate} · cama ${plate.index}`),
              el(
                "table",
                { class: "meta-table" },
                plateSummary(plate).map(([k, v]) => el("tr", {}, el("td", {}, k), el("td", {}, v)))
              ),
              plate.warnings.length
                ? el("ul", { class: "print-warnings small" }, plate.warnings.map((w) => el("li", {}, w)))
                : null
            );
          }
          result.append(
            el(
              "p",
              { class: "muted small" },
              `Plancha: ${report.bed_type}. Ajustes aplicados: ${applied.length ? applied.join(", ") : "ninguno (perfil base)"}.`
            )
          );
        }
        status.className = "params-status ok";
        status.textContent = `Laminado completado: ${count} ${count === 1 ? "cama" : "camas"}.`;
      }
    } catch (error) {
      status.className = "params-status error";
      status.textContent =
        httpStatus === 404 || httpStatus === 405
          ? error.message
          : action === "slice"
            ? sliceFailure(httpStatus, error.message)
            : `No se pudo abrir la cama: ${error.message}`;
    } finally {
      openBtn.disabled = false;
      sliceBtn.disabled = false;
    }
  }

  openBtn.addEventListener("click", () => runPreset("open"));
  sliceBtn.addEventListener("click", () => runPreset("slice"));

  return el(
    "section",
    { class: "calibration-plate-card", hidden: "" },
    el("h2", {}, "Cama combinada de calibración (Fase 2)"),
    el(
      "p",
      { class: "muted small" },
      "Las 3 probetas de fase 2 (calibration-holes, calibration-clearance y calibration-walls) se imprimen juntas en un mismo trabajo y sin soportes. calibration-fit va aparte."
    ),
    el("div", { class: "params-actions" }, openBtn, sliceBtn),
    status,
    result
  );
}

function pageCatalog() {
  setActiveNav("pieces");
  const total = manifest.pieces.length;
  const grid = el("div", { class: "grid" });
  const summary = el("p", { class: "muted small", role: "status" });
  const none = el(
    "div",
    { class: "empty", hidden: "" },
    "Ninguna pieza coincide con la búsqueda y los filtros. ",
    el("button", { class: "btn", type: "button", onclick: () => clearFilters() }, "Quitar filtros")
  );

  const search = el("input", {
    type: "search",
    id: "piece-search",
    placeholder: "Buscar por nombre, descripción, estado o bloque…",
    value: catalogFilter.query,
    "aria-label": "Buscar piezas",
    oninput: (event) => {
      catalogFilter.query = event.target.value;
      renderGrid();
    },
  });

  function select(key, label, options) {
    const control = el(
      "select",
      {
        "aria-label": label,
        onchange: (event) => {
          catalogFilter[key] = event.target.value;
          renderGrid();
        },
      },
      options.map(([value, text, disabled]) =>
        el("option", { value, ...(disabled ? { disabled: "" } : {}) }, text)
      )
    );
    control.value = catalogFilter[key];
    return control;
  }
  const stageCounts = Object.fromEntries(
    STAGES.map(([emoji]) => [emoji, manifest.pieces.filter((p) => stageOf(p) === emoji).length])
  );
  const selects = [
    select("stage", "Estado", [
      ["", "Todos los estados"],
      ...STAGES.map(([emoji, name]) => [
        emoji,
        `${emoji} ${name} (${stageCounts[emoji]})`,
        stageCounts[emoji] === 0 && catalogFilter.stage !== emoji,
      ]),
    ]),
    select("printed", "Impresión", [
      ["", "Impresas y no"],
      ["yes", "Con impresiones registradas"],
      ["no", "Sin imprimir"],
    ]),
    select("kind", "Tipo", [
      ["", "Cualquier tipo"],
      ["assembly", "Ensamblajes (varios bloques)"],
      ["single", "Una sola pieza"],
      ["params", "Con parámetros editables"],
    ]),
  ];

  const calibrationCount = manifest.pieces.filter(isCalibration).length;
  const partsCount = total - calibrationCount;
  const scopeButtons = [];

  const calibrationIds = ["calibration-holes", "calibration-clearance", "calibration-walls"];
  const hasCalibrationPlate = calibrationIds.every((id) => manifest.pieces.some((p) => p.id === id));
  const calibrationCard = hasCalibrationPlate ? buildCalibrationPlateCard() : null;

  function syncScope() {
    for (const [value, button] of scopeButtons) {
      const active = catalogFilter.scope === value;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    }
    if (calibrationCard) calibrationCard.hidden = catalogFilter.scope !== "calibration";
  }

  const scopeTabs = calibrationCount
    ? el(
        "div",
        { class: "subtabs scope-tabs", role: "group", "aria-label": "Categoría" },
        [
          ["", `Todas (${total})`],
          ["parts", `Piezas (${partsCount})`],
          ["calibration", `Calibración (${calibrationCount})`],
        ].map(([value, label]) => {
          const button = el(
            "button",
            {
              type: "button",
              onclick: () => {
                catalogFilter.scope = value;
                syncScope();
                renderGrid();
              },
            },
            label
          );
          scopeButtons.push([value, button]);
          return button;
        })
      )
    : null;
  if (scopeTabs) syncScope();

  function clearFilters() {
    Object.assign(catalogFilter, { query: "", scope: "", stage: "", printed: "", kind: "" });
    search.value = "";
    selects.forEach((control) => (control.value = ""));
    syncScope();
    renderGrid();
  }

  function renderGrid() {
    const shown = manifest.pieces.filter((piece) => pieceMatches(piece, catalogFilter));
    grid.replaceChildren(...shown.map(pieceCard));
    none.hidden = shown.length > 0;
    summary.textContent =
      shown.length === total
        ? `${total} ${total === 1 ? "pieza" : "piezas"}`
        : `${shown.length} de ${total} piezas`;
  }

  app.replaceChildren(
    el(
      "div",
      { class: "page-head" },
      el("h1", {}, "Piezas"),
      el("a", { class: "btn primary", href: "#/new" }, "Nueva pieza")
    ),
    el(
      "p",
      { class: "lead" },
      "Piezas de projects/, con su visor 3D, sus medidas críticas, su registro de impresión y sus descargas."
    ),
    total
      ? el(
          "div",
          {},
          scopeTabs,
          el("div", { class: "filters" }, search, ...selects),
          calibrationCard,
          summary,
          grid,
          none
        )
      : el(
          "div",
          { class: "empty" },
          "No hay piezas todavía. Copia projects/_template/ y construye algo."
        )
  );
  if (total) renderGrid();
}

const PIECE_TABS = [
  ["model", "Modelo 3D"],
  ["spec", "Especificación"],
  ["renders", "Renders"],
  ["references", "Referencias"],
  ["illustrations", "Ilustraciones"],
];

// Ficha abierta: {id, show(tab, sub), fill(query)}. Cambiar de pestaña dentro de la misma pieza no
// vuelve a montar la página (ni el visor WebGL): el router llama a show() y listo.
let piecePage = null;
// Los valores editados, como consulta `?TOP_HEIGHT=70` detrás de la ruta: se conservan al cambiar
// de pestaña, se borran con «Valores por defecto» y no pasan de una pieza a otra.
let pieceQuery = "";

function pagePiece(id, tab = "model", sub = "", query = "") {
  setActiveNav("pieces");
  const piece = manifest.pieces.find((entry) => entry.id === id);
  if (!piece) return pageMissing(`No existe la pieza "${id}".`);

  document.title = `${piece.title} — light-cad`;
  const illustrations = manifest.illustrations.filter((illo) => illo.piece === piece.id);
  const references = piece.references || [];

  /** Sin ilustraciones o sin referencias, esa pestaña no se enseña. */
  function tabVisible(key) {
    if (key === "illustrations") return illustrations.length > 0;
    if (key === "references") return references.length > 0;
    return true;
  }

  function tabCount(key) {
    if (key === "illustrations") return illustrations.length;
    if (key === "references") return references.length;
    return null;
  }

  // Modelo 3D: visor con sus controles y, al lado, la ficha y las descargas.
  const canvas = el("canvas", { id: "viewer-canvas" });
  const loading = el("div", { class: "viewer-loading", role: "status" }, "Cargando modelo 3D…");
  const status = el("p", { class: "muted viewer-status" }, "Cargando el modelo…");
  const blockControls = el("div", {});
  const stage = el("div", { class: "viewer-stage" }, canvas, loading); // la cota se dibuja encima
  const viewerPanel = el("div", { class: "viewer-panel" }, stage, blockControls, status);
  const readmeBase = piece.readme ? piece.readme.split("/").slice(0, -1).join("/") : "";
  const dimensions = buildDimensions(piece, readmeBase);
  const params = buildParams(piece);
  // Una URL con valores solo rellena los campos: regenerar es cosa del usuario.
  if (query) params.fill(query);
  const downloads = buildDownloads(piece);
  const versions = buildVersionsPanel(piece);
  const modelPane = el(
    "div",
    {},
    el(
      "div",
      { class: "piece-layout" },
      el(
        "div",
        { class: "main-col" },
        viewerPanel,
        params.node,
        buildValidationPanel(piece, params),
        buildFeatherPanel(piece, params).node,
        buildPrintPanel(piece, params),
        versions.node
      ),
      el(
        "div",
        { class: "side-panel" },
        buildMetaTable(piece),
        el("h2", {}, "Medidas críticas"),
        dimensions.node,
        el("h2", {}, "Descargas"),
        downloads.node,
      )
    ),
    el("h2", {}, "Registro de impresión"),
    buildPrints(piece, readmeBase)
  );

  const readme = el("div", { class: "md" }, el("p", { class: "muted" }, "Cargando el README…"));
  const illoPane = buildIllustrations(piece, illustrations);
  const panes = {
    model: modelPane,
    spec: readme,
    renders: buildRenders(piece),
    references: buildReferences(piece),
    illustrations: illoPane,
  };

  const tabs = el(
    "nav",
    { class: "tabs", "aria-label": "Secciones de la pieza" },
    PIECE_TABS.filter(([key]) => tabVisible(key)).map(([key, label]) => {
      const count = tabCount(key);
      return el(
        "a",
        { href: `#/piece/${piece.id}/${key}`, "data-tab": key },
        label,
        count === null ? null : el("span", { class: "count" }, String(count))
      );
    })
  );

  function show(wanted, wantedSub) {
    const key = panes[wanted] && tabVisible(wanted) ? wanted : "model";
    tabs.querySelectorAll("a").forEach((link) => {
      link.classList.toggle("active", link.dataset.tab === key);
      // En móvil las pestañas no caben: la activa tiene que quedar a la vista.
      if (link.dataset.tab === key) {
        tabs.scrollLeft = link.offsetLeft - tabs.offsetLeft - (tabs.clientWidth - link.offsetWidth) / 2;
      }
    });
    for (const [name, pane] of Object.entries(panes)) pane.hidden = name !== key;
    if (key === "illustrations") illoPane.select(wantedSub);
  }
  piecePage = { id: piece.id, show, fill: (value) => params.fill(value) };

  const lead = piece.description ? el("p", { class: "lead" }) : null;
  if (lead) renderInline(piece.description, lead, `projects/${piece.id}`);

  app.replaceChildren(
    ...[
      el("a", { class: "back", href: "#/" }, "← Todas las piezas"),
      el("div", { class: "page-head" }, el("h1", {}, piece.title), buildTrashButton(piece)),
      lead,
      tabs,
      ...Object.values(panes),
    ].filter(Boolean)
  );
  show(tab, sub);
  dimensions.update(piece.dimensions);

  let viewer;
  try {
    viewer = createViewer(canvas, piece);
  } catch (error) {
    status.textContent = `No se pudo abrir WebGL: ${error.message}`;
  }
  disposeViewer = viewer ? () => viewer.dispose() : null;

  if (viewer) {
    params.bind({
      loadBlocks: (blocks, options) => viewer.loadBlocks(blocks, options),
      setDimensions: dimensions.update,
      setDownload: downloads.setCustom,
    });
    versions.bind({
      loadGhost: (blocks, label) => viewer.loadGhost(blocks, label),
      clearGhost: () => viewer.clearGhost(),
      scrollViewer: () => viewerPanel.scrollIntoView({ behavior: "smooth", block: "nearest" }),
      canvas,
    });
    dimensions.bind(viewer, canvas);
    blockControls.className = "viewer-controls";
    blockControls.hidden = piece.blocks.length < 2;
    piece.blocks.forEach((block) => {
      const checkbox = el("input", {
        type: "checkbox",
        checked: "checked",
        onchange: (event) => viewer.setVisible(block.name, event.target.checked),
      });
      blockControls.append(
        el(
          "label",
          {},
          checkbox,
          el("span", {
            class: "swatch",
            style: `background:${block.color || "#c4cad2"};opacity:${block.alpha ?? 1}`,
          }),
          block.name
        )
      );
    });
    if (piece.blocks.length > 1) {
      const slider = el("input", {
        type: "range",
        min: "0",
        max: "100",
        value: "0",
        oninput: (event) => viewer.setExplode(event.target.value / 100),
        // Al soltar, reencuadre para que los bloques separados sigan en pantalla.
        onchange: () => viewer.fitView(),
      });
      blockControls.append(el("label", {}, "Separar", slider));
    }
    blockControls.before(buildViewControls(viewer, canvas));
    canvas.addEventListener("blocks-loading", () => {
      loading.hidden = false;
    });
    canvas.addEventListener("blocks-ready", () => {
      loading.hidden = true;
      const size = viewer.getSize();
      const mm = [size.x, size.y, size.z].map((value) => fmtNumber(value.toFixed(1))).join(" × ");
      status.textContent = `${piece.blocks.length} ${
        piece.blocks.length === 1 ? "bloque" : "bloques"
      } · ${mm} mm (X × Y × Z) · arrastra para girar, rueda para acercar`;
    });
    canvas.addEventListener("blocks-error", (event) => {
      loading.hidden = true;
      status.textContent = `No se pudo cargar el GLB: ${event.detail}. Ejecuta scripts/build_catalog.py.`;
    });
  }

  if (piece.readme) {
    fetchText(piece.readme)
      .then((md) =>
        renderMarkdown(md, readme, readmeBase, {
          stripTitle: true,
          stripLeadQuote: Boolean(piece.description),
        })
      )
      .catch(() => readme.replaceChildren(el("p", { class: "muted" }, "No se pudo cargar el README.")));
  } else {
    readme.replaceChildren(el("p", { class: "muted" }, "Esta pieza no tiene README de especificación."));
  }
}

/** Vistas fijas, plano de corte y modo de dibujo del visor. */
function buildViewControls(viewer, canvas) {
  const views = el(
    "div",
    { class: "seg", role: "group", "aria-label": "Vista" },
    VIEW_LABELS.map(([name, label]) =>
      el("button", { class: "btn", type: "button", onclick: () => viewer.setView(name) }, label)
    ),
    el("button", { class: "btn", type: "button", onclick: () => viewer.fitView() }, "Encuadre")
  );

  const position = el("input", {
    type: "range",
    min: "0",
    max: "1000",
    value: "500",
    disabled: "disabled",
    "aria-label": "Posición del corte",
    oninput: (event) => viewer.setCut({ fraction: event.target.value / 1000 }),
  });
  const flip = el("input", {
    type: "checkbox",
    disabled: "disabled",
    onchange: (event) => viewer.setCut({ flip: event.target.checked }),
  });
  const readout = el("output", { class: "cut-value" }, "");
  const ghostBox = el("input", {
    type: "checkbox",
    disabled: "disabled",
    onchange: (event) => viewer.setGhost(event.target.checked),
  });
  const ghostHint = el("span", { class: "hint" }, "");
  const ghostToggle = el(
    "label",
    { title: "Disponible tras regenerar con otros parámetros" },
    ghostBox,
    el("span", { class: "swatch ghost-swatch" }),
    "Modelo anterior",
    ghostHint
  );
  canvas.addEventListener("ghost-changed", (event) => {
    const { available, label } = event.detail;
    ghostBox.disabled = !available;
    ghostBox.checked = available;
    ghostToggle.title = available
      ? "Superpone el modelo anterior o una versión guardada, en ámbar y translúcido"
      : "Disponible tras regenerar o al comparar una versión";
    ghostHint.textContent = available
      ? `${label ? `${label} en ` : ""}ámbar; el corte lo recorta sin tapa`
      : "";
  });
  const axisButtons = [
    ["Sin corte", null],
    ["X", "X"],
    ["Y", "Y"],
    ["Z", "Z"],
  ].map(([label, axis]) =>
    el(
      "button",
      {
        class: "btn",
        type: "button",
        "aria-pressed": String(axis === null),
        onclick: (event) => {
          axisButtons.forEach((button) => button.setAttribute("aria-pressed", "false"));
          event.currentTarget.setAttribute("aria-pressed", "true");
          position.disabled = axis === null;
          flip.disabled = axis === null;
          viewer.setCut({ axis });
        },
      },
      label
    )
  );
  canvas.addEventListener("cut-changed", (event) => {
    const { axis, value } = event.detail;
    readout.textContent = axis ? `${axis} = ${fmtNumber(value.toFixed(2))} mm` : "";
  });

  return el(
    "div",
    { class: "viewer-tools" },
    el("div", { class: "viewer-controls" }, views),
    el(
      "div",
      { class: "viewer-controls" },
      el("div", { class: "seg", role: "group", "aria-label": "Plano de corte" }, axisButtons),
      el("label", {}, "Posición", position),
      el("label", {}, flip, "Invertir"),
      readout
    ),
    el(
      "div",
      { class: "viewer-controls" },
      el(
        "label",
        {},
        el("input", {
          type: "checkbox",
          checked: "checked",
          onchange: (event) => viewer.setEdges(event.target.checked),
        }),
        "Aristas"
      ),
      el(
        "label",
        {},
        el("input", {
          type: "checkbox",
          onchange: (event) => viewer.setXray(event.target.checked),
        }),
        "Rayos X"
      ),
      ghostToggle
    )
  );
}

function buildMetaTable(piece) {
  const rows = [
    ["Carpeta", `projects/${piece.id}`],
    ["Script", piece.script || "—"],
    ["Bloques", piece.blocks.map((block) => block.name).join(", ")],
    ["Estado", piece.status || "—"],
  ];
  return el(
    "table",
    { class: "meta-table" },
    rows.map(([key, value]) => el("tr", {}, el("td", {}, key), el("td", {}, value)))
  );
}

function buildDownloads(piece) {
  const node = el("div", {});
  const custom = el("div", { class: "downloads", hidden: "" });
  const fixed = piece.downloads.length
    ? el(
        "div",
        { class: "downloads" },
        piece.downloads.map((file) =>
          el(
            "a",
            { href: file.path, download: file.name },
            el("span", {}, file.name),
            el("span", { class: "size" }, fmtBytes(file.bytes))
          )
        )
      )
    : el(
        "p",
        { class: "muted" },
        "Sin STL/STEP exportados todavía: ejecuta el script de la pieza."
      );
  node.append(custom, fixed);
  return {
    node,
    /** STL de la versión regenerada con otros parámetros (null la quita). */
    setCustom(path) {
      custom.replaceChildren();
      custom.hidden = !path;
      if (!path) return;
      custom.append(
        el(
          "a",
          { href: path, download: `${piece.id}-custom.stl` },
          el("span", {}, "STL con tus parámetros"),
          el("span", { class: "size" }, ".stl")
        )
      );
    },
  };
}

/**
 * Acción «Abrir en Bambu Studio»: el servidor local pone la pieza en la cama de la A1 (cada bloque
 * en su orientación de impresión) como 3MF y la abre en el Bambu Studio de este ordenador. Usa
 * los valores del formulario de parámetros, regenerados o no.
 */
function buildStudio(piece, params) {
  const status = el("p", { class: "params-status muted", role: "status" });
  const button = el("button", { class: "btn primary", type: "button" }, "Abrir en Bambu Studio");
  button.addEventListener("click", async () => {
    const changed = params.values();
    if (changed === null) return;
    button.disabled = true;
    status.className = "params-status muted";
    status.textContent = "Preparando la cama… (unos segundos)";
    try {
      const response = await fetch("/api/open-in-studio", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ piece: piece.id, params: changed }),
      });
      let data = null;
      try {
        data = await response.json();
      } catch {
        /* respuesta que no es JSON: la cubre el mensaje de abajo */
      }
      if (!response.ok) {
        throw new Error(
          data?.error ||
            `${response.status}: este servidor no abre Bambu Studio; abre el catálogo con scripts/serve_catalog.py`
        );
      }
      const count = data.files.length;
      const custom = Object.keys(changed).length ? " con tus parámetros" : "";
      status.className = "params-status ok";
      status.textContent =
        `Abierto en Bambu Studio${custom}: ${count} ${count === 1 ? "cama" : "camas"}. ` +
        "Elige impresora, filamento y proceso, y lamina.";
    } catch (error) {
      status.className = "params-status error";
      status.textContent = `No se pudo abrir: ${error.message}`;
    } finally {
      button.disabled = false;
    }
  });
  return el(
    "div",
    { class: "print-action" },
    button,
    el("p", { class: "muted small" }, "Con los valores del formulario de parámetros."),
    status
  );
}

/** Celda de tabla con texto plano (nada del servidor ni del manifiesto entra como HTML). */
function cell(tag, text, cls) {
  return el(tag, cls ? { class: cls } : {}, text === null || text === undefined ? "—" : String(text));
}

/** Tabla compacta: `head` son los títulos y `rows` filas de textos. */
function compactTable(head, rows) {
  return el(
    "div",
    { class: "table-wrap" },
    el(
      "table",
      { class: "prints-table print-facts" },
      el("thead", {}, el("tr", {}, head.map((name) => cell("th", name)))),
      el("tbody", {}, rows.map((row) => el("tr", {}, row.map((text, i) => cell("td", text, i ? "num" : "")))))
    )
  );
}

/** «Geometría para imprimir»: hechos de cada bloque calculados al construir el catálogo. */
function buildPrintFacts(facts) {
  const node = el("div", {});
  if (!facts || facts.error) {
    node.append(
      el("p", { class: "muted small" }, `No se pudo calcular la geometría de impresión${facts?.error ? `: ${facts.error}` : "."}`)
    );
    return node;
  }
  // Un bloque = una lista etiqueta/valor en vertical: no depende del ancho de la columna.
  const blocks = facts.blocks.map((b) => {
    const rows = [
      ["Tamaño (mm)", b.size_mm.map(fmtNumber).join(" × ")],
      ["Contacto con la cama", `${Math.round(b.first_layer_ratio * 100)} %`],
      ["Voladizos >45° / >60° / >80° (mm²)", ["over_45", "over_60", "over_80"].map((key) => Math.round(b.overhang_mm2[key])).join(" / ")],
      ["Agujero más pequeño (mm)", b.smallest_hole_mm === null ? "—" : fmtNumber(b.smallest_hole_mm)],
      ["Pared mínima muestreada (mm)", b.min_wall_sampled_mm === null ? "—" : fmtNumber(b.min_wall_sampled_mm)],
    ];
    return el(
      "section",
      { class: "print-block" },
      el("h4", {}, b.name),
      el(
        "dl",
        { class: "print-facts-list" },
        rows.map(([label, value]) => el("div", {}, el("dt", {}, label), el("dd", {}, value)))
      )
    );
  });
  node.append(el("div", { class: "print-blocks" }, blocks));
  const warnings = facts.blocks.flatMap((b) => b.warnings.map((w) => `${b.name}: ${w}`));
  if (warnings.length) {
    node.append(
      el("p", { class: "muted small" }, "Avisos (el texto sale tal cual del cálculo, en inglés):"),
      el("ul", { class: "print-warnings small" }, warnings.map((w) => el("li", {}, w)))
    );
  } else {
    node.append(el("p", { class: "muted small" }, "Sin avisos de geometría."));
  }
  return node;
}

/** «Ajustes del laminador»: print.json de la pieza, con sus notas. */
function buildPrintSettings(settings) {
  if (!settings) {
    return el(
      "p",
      { class: "muted small" },
      "Sin ajustes propios: se lamina con el perfil base. Propónlos con la skill print-setup (/print-setup en Claude Code)."
    );
  }
  if (settings.error) {
    return el("p", { class: "params-status error" }, `print.json no es válido: ${settings.error}`);
  }
  const rows = Object.entries(settings.process).map(([key, value]) => [
    key,
    Array.isArray(value) ? value.join(", ") : value,
    settings.notes?.[key] ?? "",
  ]);
  const who = [settings.material, settings.by, settings.proposed].filter(Boolean).join(" · ");
  return el(
    "div",
    {},
    compactTable(["Ajuste", "Valor", "Nota"], rows),
    who ? el("p", { class: "muted small" }, `Propuesto: ${who}`) : null
  );
}

/** «Problemas de impresión»: filas de la tabla del README. */
function buildPrintIssues(issues) {
  if (!issues || !issues.rows.length) {
    return el(
      "p",
      { class: "muted small" },
      "Ninguno registrado. Si una impresión sale mal, usa la skill print-issue (/print-issue en Claude Code)."
    );
  }
  return compactTable(issues.columns, issues.rows.map((row) => issues.columns.map((_, i) => PLAIN(row[i]))));
}

/** Resumen en texto de una cama laminada (`PlateReport` de light_cad/bambu.py). */
function plateSummary(plate) {
  const time =
    plate.seconds === null || plate.seconds === undefined
      ? "?"
      : `${Math.floor(plate.seconds / 3600)} h ${String(Math.floor(plate.seconds / 60) % 60).padStart(2, "0")} min`;
  return [
    ["Tiempo", time],
    ["Filamento", plate.grams === null || plate.grams === undefined ? "?" : `${fmtNumber(plate.grams)} g`],
    ["Longitud", plate.metres === null || plate.metres === undefined ? "?" : `${fmtNumber(plate.metres)} m`],
    ["Apoyos", plate.supports ? "sí" : "no"],
    ["Fuera de la cama", plate.outside ? "SÍ: revisa la colocación" : "no"],
  ];
}

/**
 * Mensaje en español para un fallo al laminar: qué pasó y qué hacer. El texto técnico del servidor
 * (la última línea del laminador) no es el titular: va aparte, en un <details>.
 */
function sliceFailure(status, detail) {
  if (status === 0) {
    return "No se pudo hablar con el servidor local. Comprueba que scripts/serve_catalog.py sigue en marcha y vuelve a intentarlo.";
  }
  if (status === 404 || status === 405 || status === 501) {
    return "Este servidor no lamina. Abre el catálogo con scripts/serve_catalog.py.";
  }
  if (status === 429) return "Hay otra operación en curso. Espera a que termine y pulsa «Laminar» otra vez.";
  if (status === 504) {
    return "El laminado tardó demasiado y se cortó. Pulsa «Laminar» otra vez; si se repite, ábrela en Bambu Studio y lamina desde allí.";
  }
  if (/solo se lamina con los valores/.test(detail)) {
    return "Solo se lamina con los valores del script. Usa «Valores por defecto» en los parámetros y vuelve a pulsar «Laminar».";
  }
  if (status >= 400 && status < 500 && status !== 422) {
    return "El servidor rechazó la petición. Recarga la página y vuelve a intentarlo.";
  }
  return "Bambu Studio no pudo laminar la pieza. Pulsa «Laminar» otra vez; si se repite, usa «Abrir en Bambu Studio» y lamina desde allí.";
}

/**
 * Acción «Laminar»: el servidor local lamina la pieza con Bambu Studio (scripts/slice.py, con los
 * ajustes de print.json si los hay) y devuelve lo que Bambu Studio informa por cama. Solo con los
 * valores del script: una variante regenerada no se lamina. Devuelve la acción y, aparte, el
 * contenedor del resultado (ancho completo, debajo de la fila de acciones).
 */
function buildSlice(piece) {
  const status = el("p", { class: "params-status muted", role: "status" });
  const detail = el("div", {});
  const result = el("div", { class: "slice-result" });
  const button = el("button", { class: "btn", type: "button" }, "Laminar");
  button.addEventListener("click", async () => {
    button.disabled = true;
    result.replaceChildren();
    detail.replaceChildren();
    status.className = "params-status muted";
    status.textContent = "Laminando… (puede tardar un minuto)";
    let httpStatus = 0;
    try {
      const response = await fetch("/api/slice", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ piece: piece.id, params: {} }),
      });
      httpStatus = response.status;
      let data = null;
      try {
        data = await response.json();
      } catch {
        /* respuesta que no es JSON: la cubre el mensaje de abajo */
      }
      if (!response.ok) throw new Error(data?.error || `HTTP ${response.status}`);
      let count = 0;
      for (const report of data.reports) {
        const applied = Object.entries(report.overrides || {}).map(([k, v]) => `${k}=${Array.isArray(v) ? v.join(",") : v}`);
        for (const plate of report.plates) {
          count += 1;
          result.append(
            el("h4", {}, `${report.plate} · cama ${plate.index}`),
            el(
              "table",
              { class: "meta-table" },
              plateSummary(plate).map(([k, v]) => el("tr", {}, el("td", {}, k), el("td", {}, v)))
            ),
            plate.warnings.length
              ? el("ul", { class: "print-warnings small" }, plate.warnings.map((w) => el("li", {}, w)))
              : null
          );
        }
        result.append(
          el(
            "p",
            { class: "muted small" },
            `Plancha: ${report.bed_type}. Ajustes aplicados: ${applied.length ? applied.join(", ") : "ninguno (perfil base)"}.`
          )
        );
      }
      status.className = "params-status ok";
      status.textContent = `Laminado: ${count} ${count === 1 ? "cama" : "camas"}.`;
    } catch (error) {
      status.className = "params-status error";
      status.textContent = sliceFailure(httpStatus, error.message);
      detail.append(
        el(
          "details",
          { class: "error-detail" },
          el("summary", {}, "Detalle técnico"),
          el("pre", {}, httpStatus ? `HTTP ${httpStatus}: ${error.message}` : error.message)
        )
      );
    } finally {
      button.disabled = false;
    }
  });
  return {
    action: el(
      "div",
      { class: "print-action" },
      button,
      el("p", { class: "muted small" }, "Solo calcula; no abre nada."),
      status,
      detail
    ),
    result,
  };
}


/**
 * «Resistencia» (opcional): FEAther externo embebido sin modificar para
 * estimar si la pieza aguanta una carga antes de imprimirla. Nada se carga
 * ni se calcula hasta que el usuario abre el panel: el iframe solo recibe
 * su src en la primera apertura, y el STL solo se genera si pide la
 * descarga. No forma parte de la validación ni se exige en ninguna pieza.
 */
function buildFeatherPanel(piece, params) {
  const FEATHER_URL = "https://sphamba.github.io/feather/";
  const summary = el("p", { class: "muted small" });
  const status = el("p", { class: "params-status muted", role: "status" });
  const frameBox = el("div", { class: "feather-frame-box" });
  const downloadBtn = el(
    "button",
    { class: "btn primary", type: "button" },
    "Descargar STL para FEAther"
  );
  let frameLoaded = false;

  function refreshSummary() {
    const values = params.values();
    const edited = values ? Object.entries(values) : [];
    summary.textContent =
      `Pieza: ${piece.id}` +
      (edited.length
        ? ` · parámetros editados: ${edited.map(([k, v]) => `${k}=${v}`).join(", ")}`
        : " · parámetros del script") +
      ". El nombre del STL lleva la huella de esta construcción exacta.";
  }

  downloadBtn.addEventListener("click", async () => {
    const values = params.values();
    if (values === null) {
      status.textContent = "Parámetros no válidos.";
      status.className = "params-status error";
      return;
    }
    downloadBtn.disabled = true;
    status.className = "params-status muted";
    status.textContent = "Generando el STL…";
    try {
      const response = await fetch("/api/feather/stl", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ piece: piece.id, params: values }),
      });
      if (!response.ok) {
        let message = `${response.status}: esta función requiere abrir el catálogo con scripts/serve_catalog.py`;
        try {
          message = (await response.json()).error || message;
        } catch {
          /* respuesta no JSON */
        }
        throw new Error(message);
      }
      const disposition = response.headers.get("Content-Disposition") || "";
      const filename =
        disposition.match(/filename="([^"]+)"/)?.[1] || `${piece.id}.stl`;
      const fingerprint = response.headers.get("X-Light-Cad-Fingerprint") || "";
      const url = URL.createObjectURL(await response.blob());
      const link = el("a", { href: url, download: filename });
      document.body.append(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      status.className = "params-status ok";
      status.textContent =
        `STL descargado: ${filename}` +
        (fingerprint ? ` (huella ${fingerprint.slice(0, 12)}…)` : "") +
        ". Arrástralo a FEAther.";
    } catch (error) {
      status.className = "params-status error";
      status.textContent = error.message;
    } finally {
      downloadBtn.disabled = false;
    }
  });

  const node = el(
    "details",
    { class: "params-card versions-card feather-card" },
    el("summary", {}, "Resistencia (FEAther, opcional)"),
    el(
      "p",
      { class: "muted small" },
      "Estimación de resistencia con FEAther, una app externa que corre en tu navegador. " +
        "Solo si quieres: no se carga nada hasta abrir este panel y no hace falta para validar ni imprimir."
    ),
    summary,
    el(
      "ol",
      { class: "feather-steps muted small" },
      el("li", {}, "Descarga el STL de esta construcción y arrástralo a FEAther."),
      el("li", {}, "Elige material, orientación de impresión, paredes y relleno."),
      el("li", {}, "Marca apoyos y cargas, ejecuta el estudio y lee el factor de seguridad.")
    ),
    el("div", { class: "versions-save" }, downloadBtn),
    status,
    frameBox,
    el(
      "p",
      { class: "muted small" },
      "Si el panel no carga (sin conexión o embebido bloqueado), ",
      el(
        "a",
        { href: FEATHER_URL, target: "_blank", rel: "noopener noreferrer" },
        "abrir FEAther en pestaña nueva"
      ),
      ". Resultados orientativos, no certificados: una pieza FDM es anisótropa " +
        "(más débil entre capas) y depende del relleno; deja margen de seguridad. ",
      el(
        "a",
        {
          href: "https://sphamba.github.io/feather/validation_report",
          target: "_blank",
          rel: "noopener noreferrer",
        },
        "Informe de validación de FEAther"
      ),
      "."
    )
  );

  node.addEventListener("toggle", () => {
    if (!node.open) return;
    refreshSummary();
    if (!frameLoaded) {
      frameLoaded = true; // el src se pone una sola vez, al abrir el panel
      frameBox.append(
        el("iframe", {
          class: "feather-frame",
          src: FEATHER_URL,
          title: "FEAther: análisis de elementos finitos en el navegador",
          loading: "lazy",
          referrerpolicy: "no-referrer",
        })
      );
    }
  });
  return { node };
}

/**
 * «Revisar»: estado de validación de la pieza (¿es esta la versión aceptada?),
 * diferencias desde la última validada, checklist y botón «Validar».
 * El informe lo calcula el servidor (POST /api/validation); aceptar con una
 * comprobación bloqueante en rojo pide confirmación explícita (override).
 */
function buildValidationPanel(piece, params) {
  const STATE_LABELS = {
    validated: ["✓ Validada", "printed"],
    "changed-since-validated": ["Cambios sin validar", "calibration"],
    "never-validated": ["Sin validar", "unprinted"],
  };
  const CHECK_ICONS = { pass: "✓", warn: "⚠", fail: "✗", unavailable: "—" };
  const badge = el("span", { class: "badge unprinted" }, "…");
  const body = el("div", {}, el("p", { class: "muted small" }, "Comprobando el estado…"));
  const noteInput = el("input", {
    type: "text",
    maxlength: "240",
    placeholder: "Nota de validación (p. ej. encaje comprobado)",
    "aria-label": "Nota de validación",
  });
  const validateBtn = el("button", { class: "btn primary", type: "button" }, "Validar esta versión");
  const refreshBtn = el("button", { class: "btn", type: "button" }, "Revisar cambios");
  const status = el("p", { class: "params-status muted", role: "status" });
  let lastReport = null;

  function setStatus(text, kind = "") {
    status.textContent = text;
    status.className = `params-status ${kind || "muted"}`;
  }

  async function api(url, payload) {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    let data = null;
    try {
      data = await response.json();
    } catch {
      /* respuesta no JSON */
    }
    if (!response.ok) {
      const error = new Error(
        data?.error ||
          `${response.status}: esta función requiere abrir el catálogo con scripts/serve_catalog.py`
      );
      error.report = data?.report || null;
      throw error;
    }
    return data;
  }

  function render(report) {
    lastReport = report;
    const [label, cls] = STATE_LABELS[report.state] || [report.state, ""];
    badge.textContent = label;
    badge.className = `badge ${cls}`;
    const parts = [];
    if (report.validated) {
      const when = String(report.validated.validated_at || "").slice(0, 16).replace("T", " ");
      parts.push(
        el(
          "p",
          { class: "muted small" },
          `Última validación: ${when}` +
            (report.validated.note ? ` — ${report.validated.note}` : "") +
            (report.validated.override ? " (aceptada con override)" : "")
        )
      );
    }
    const diff = report.diff;
    if (diff) {
      const chips = [];
      for (const chg of diff.params || []) {
        chips.push(
          el("span", { class: "version-chip" },
            el("code", {}, chg.name),
            `: ${chg.before ?? "—"} → ${chg.after ?? "—"}`)
        );
      }
      for (const chg of diff.measures || []) {
        chips.push(
          el("span", { class: "version-chip" },
            `${chg.label}: ${chg.before ?? "—"} → ${chg.after ?? "—"} mm`)
        );
      }
      if (diff.code?.files?.length) {
        chips.push(el("span", { class: "version-chip" }, `código: ${diff.code.files.join(", ")}`));
      }
      if (diff.inspect?.volume_delta_mm3) {
        chips.push(
          el("span", { class: "version-chip" },
            `volumen ${diff.inspect.volume_delta_mm3 > 0 ? "+" : ""}${diff.inspect.volume_delta_mm3} mm³`)
        );
      }
      parts.push(
        chips.length
          ? el("div", { class: "version-chips" }, chips)
          : el("p", { class: "muted small" }, "Sin diferencias desde la versión validada.")
      );
      if (diff.code?.diff) {
        parts.push(el("details", {}, el("summary", {}, "Diff de código"),
          el("pre", {}, el("code", {}, diff.code.diff))));
      }
    }
    parts.push(
      el(
        "ul",
        { class: "validation-checklist" },
        (report.checklist || []).map((item) =>
          el(
            "li",
            { class: `check-${item.status}` },
            `${CHECK_ICONS[item.status] || "?"} ${item.label}` +
              (item.blocking ? "" : " (aviso)") +
              (item.detail ? ` — ${item.detail}` : "")
          )
        )
      )
    );
    body.replaceChildren(...parts);
    validateBtn.disabled = report.state === "validated";
    validateBtn.textContent =
      report.state === "validated" ? "Ya validada" : "Validar esta versión";
  }

  async function refresh() {
    const values = params.values();
    if (values === null) return setStatus("Parámetros no válidos.", "error");
    refreshBtn.disabled = true;
    setStatus("Construyendo e inspeccionando la pieza…");
    try {
      render(await api("/api/validation", { piece: piece.id, params: values }));
      setStatus("");
    } catch (error) {
      body.replaceChildren(
        el("p", { class: "muted small" },
          "Revisión disponible al abrir el catálogo con scripts/serve_catalog.py.")
      );
      setStatus(error.message, "error");
    } finally {
      refreshBtn.disabled = false;
    }
  }

  refreshBtn.addEventListener("click", refresh);
  validateBtn.addEventListener("click", async () => {
    const values = params.values();
    if (values === null) return setStatus("Parámetros no válidos.", "error");
    let override = false;
    if (lastReport?.requires_override) {
      override = window.confirm(
        "Hay comprobaciones bloqueantes en rojo. ¿Validar de todas formas? " +
          "Quedará registrado como override."
      );
      if (!override) return;
    }
    validateBtn.disabled = true;
    setStatus("Validando…");
    try {
      const report = await api("/api/validation/validate", {
        piece: piece.id,
        params: values,
        note: noteInput.value.trim(),
        override,
      });
      noteInput.value = "";
      render(report);
      setStatus("Versión validada y fijada.", "ok");
    } catch (error) {
      if (error.report) render(error.report);
      setStatus(error.message, "error");
      validateBtn.disabled = false;
    }
  });

  const node = el(
    "details",
    { class: "params-card versions-card", open: "" },
    el("summary", {}, "Revisar ", badge),
    el(
      "p",
      { class: "muted small" },
      "Compara esta versión con la última validada (parámetros, código, medidas críticas e inspección) y acéptala cuando esté bien."
    ),
    body,
    el("div", { class: "versions-save" }, noteInput, validateBtn, refreshBtn),
    status
  );
  refresh();
  return { node };
}

/**
 * Historial local de versiones de la pieza (`artifacts/versions/<piece>/`).
 * Permite guardar notas/fijar, comparar parámetros y código, superponer en 3D,
 * descargar STL/STEP históricos y restaurar con respaldo automático previo.
 */
function buildVersionsPanel(piece) {
  const SOURCE_LABELS = {
    manual: "manual",
    export: "export",
    slice: "laminar",
    catalog: "catálogo",
    "pre-restore": "respaldo",
    validated: "validada",
  };

  let viewerHooks = null;
  let activeCompareLabel = "";
  const previewCache = new Map();

  const countBadge = el("span", { class: "count" }, String(piece.versions_count || 0));
  const noteInput = el("input", {
    type: "text",
    maxlength: "240",
    placeholder: "Nota de la versión (p. ej. v2 impresa, encaje justo)",
    "aria-label": "Nota de la versión",
  });
  const pinInput = el("input", { type: "checkbox" });
  const saveButton = el("button", { class: "btn primary", type: "submit" }, "Guardar versión");
  const status = el("p", { class: "params-status muted", role: "status" });

  const compareLabel = el("span", {});
  const clearCompareBtn = el(
    "button",
    {
      class: "btn",
      type: "button",
      onclick: () => {
        activeCompareLabel = "";
        compareBanner.hidden = true;
        if (viewerHooks) viewerHooks.clearGhost();
      },
    },
    "Quitar comparación"
  );
  const compareBanner = el(
    "div",
    { class: "version-banner", hidden: "hidden" },
    compareLabel,
    clearCompareBtn
  );
  const listNode = el(
    "div",
    { class: "versions-list" },
    el("p", { class: "muted small" }, "Cargando versiones…")
  );

  function setStatus(text, kind = "") {
    status.textContent = text;
    status.className = `params-status ${kind || "muted"}`;
  }

  async function apiJson(url, options) {
    const response = await fetch(url, options);
    let data = null;
    try {
      data = await response.json();
    } catch {
      /* respuesta no JSON */
    }
    if (!response.ok) {
      throw new Error(
        data?.error ||
          `${response.status}: esta función requiere abrir el catálogo con scripts/serve_catalog.py`
      );
    }
    return data;
  }

  async function loadPreview(versionId) {
    if (previewCache.has(versionId)) return previewCache.get(versionId);
    const data = await apiJson("/api/versions/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ piece: piece.id, version_id: versionId }),
    });
    previewCache.set(versionId, data);
    return data;
  }

  function formatVersionDate(iso) {
    return String(iso || "").slice(0, 16).replace("T", " ");
  }

  function renderVersions(versions) {
    countBadge.textContent = String(versions.length);
    if (!versions.length) {
      listNode.replaceChildren(
        el(
          "p",
          { class: "muted small" },
          "Todavía no hay versiones guardadas para esta pieza. Se crean automáticamente al exportar, laminar o reconstruir el catálogo."
        )
      );
      return;
    }

    const items = versions.map((ver) => {
      const label = `v${ver.rev}`;
      const badges = [
        el("strong", {}, label),
        el("span", { class: "muted small" }, formatVersionDate(ver.created_at)),
        el("span", { class: "badge" }, SOURCE_LABELS[ver.source] || ver.source),
      ];
      if (ver.is_current) badges.push(el("span", { class: "badge printed" }, "Actual"));
      if (ver.pinned) badges.push(el("span", { class: "badge calibration" }, "Fijada"));
      if (ver.git_commit) badges.push(el("code", { class: "small muted" }, ver.git_commit));

      const chips = (ver.param_changes || []).length
        ? el(
            "div",
            { class: "version-chips" },
            ver.param_changes.map((chg) => {
              const unit = chg.unit ? ` ${chg.unit}` : "";
              const before = chg.before === null ? "—" : fmtNumber(chg.before);
              const after = chg.after === null ? "—" : fmtNumber(chg.after);
              return el(
                "span",
                { class: "version-chip" },
                el("code", {}, chg.name),
                `: ${before} → ${after}${unit}`
              );
            })
          )
        : null;

      const downloadsBox = el("div", { class: "version-downloads", hidden: "hidden" });
      const diffBox = el("div", { class: "version-diff", hidden: "hidden" });

      const compareBtn = el(
        "button",
        {
          class: "btn",
          type: "button",
          disabled: viewerHooks ? null : "disabled",
          onclick: async () => {
            if (!viewerHooks) return;
            compareBtn.disabled = true;
            setStatus(`Construyendo ${label} para comparar en 3D…`);
            try {
              const data = await loadPreview(ver.id);
              activeCompareLabel = label;
              await viewerHooks.loadGhost(data.blocks, label);
              compareLabel.textContent = `Comparando con ${label} en ámbar`;
              compareBanner.hidden = false;
              viewerHooks.scrollViewer();
              setStatus(`Mostrando ${label} en ámbar sobre el modelo actual.`, "ok");
            } catch (error) {
              setStatus(error.message, "error");
            } finally {
              compareBtn.disabled = false;
            }
          },
        },
        "Comparar 3D"
      );

      const downloadBtn = el(
        "button",
        {
          class: "btn",
          type: "button",
          onclick: async () => {
            if (!downloadsBox.hidden) {
              downloadsBox.hidden = true;
              return;
            }
            downloadBtn.disabled = true;
            setStatus(`Preparando STL y STEP de ${label}…`);
            try {
              const data = await loadPreview(ver.id);
              const links = (data.downloads || []).map((file) =>
                el(
                  "a",
                  { class: "btn", href: file.path, download: file.name },
                  `${file.name} (${fmtBytes(file.bytes)})`
                )
              );
              downloadsBox.replaceChildren(...links);
              downloadsBox.hidden = false;
              setStatus(`Descargas listas para ${label}.`, "ok");
            } catch (error) {
              setStatus(error.message, "error");
            } finally {
              downloadBtn.disabled = false;
            }
          },
        },
        "Descargar"
      );

      const diffBtn = el(
        "button",
        {
          class: "btn",
          type: "button",
          onclick: async () => {
            if (!diffBox.hidden) {
              diffBox.hidden = true;
              return;
            }
            diffBtn.disabled = true;
            setStatus(`Calculando diferencias de ${label} frente a la versión actual…`);
            try {
              const diff = await apiJson("/api/versions/diff", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ piece: piece.id, version_id: ver.id }),
              });
              const parts = [];
              if (diff.params && diff.params.length) {
                parts.push(
                  el(
                    "div",
                    { class: "version-chips" },
                    diff.params.map((chg) => {
                      const unit = chg.unit ? ` ${chg.unit}` : "";
                      const before = chg.before === null ? "—" : fmtNumber(chg.before);
                      const after = chg.after === null ? "—" : fmtNumber(chg.after);
                      return el(
                        "span",
                        { class: "version-chip" },
                        el("code", {}, chg.name),
                        `: ${before} → ${after}${unit} (actual)`
                      );
                    })
                  )
                );
              }
              const fileEntries = Object.entries(diff.files || {});
              if (fileEntries.length) {
                for (const [fname, patch] of fileEntries) {
                  parts.push(
                    el("p", { class: "small muted" }, fname),
                    el("pre", {}, el("code", {}, patch))
                  );
                }
              } else {
                parts.push(
                  el("p", { class: "small muted" }, "Sin diferencias respecto al código actual.")
                );
              }
              diffBox.replaceChildren(...parts);
              diffBox.hidden = false;
              setStatus("");
            } catch (error) {
              setStatus(error.message, "error");
            } finally {
              diffBtn.disabled = false;
            }
          },
        },
        "Diff"
      );

      const pinBtn = el(
        "button",
        {
          class: "btn",
          type: "button",
          onclick: async () => {
            pinBtn.disabled = true;
            try {
              const data = await apiJson("/api/versions/update", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  piece: piece.id,
                  version_id: ver.id,
                  pinned: !ver.pinned,
                }),
              });
              renderVersions(data.versions || []);
              setStatus(ver.pinned ? `Versión ${label} soltada.` : `Versión ${label} fijada.`, "ok");
            } catch (error) {
              setStatus(error.message, "error");
              pinBtn.disabled = false;
            }
          },
        },
        ver.pinned ? "Soltar" : "Fijar"
      );

      const actions = [compareBtn, downloadBtn, diffBtn, pinBtn];
      if (!ver.is_current) {
        const restoreBtn = el(
          "button",
          {
            class: "btn",
            type: "button",
            onclick: async () => {
              const confirmed = window.confirm(
                `¿Restaurar ${label} (${formatVersionDate(ver.created_at)}) en projects/${piece.id}/?\n` +
                  "Se guardará primero una copia automática del estado actual antes de restaurar."
              );
              if (!confirmed) return;
              restoreBtn.disabled = true;
              setStatus(`Restaurando ${label} y reconstruyendo el catálogo…`);
              try {
                await apiJson("/api/versions/restore", {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({
                    piece: piece.id,
                    version_id: ver.id,
                    include_readme: false,
                  }),
                });
                manifest = await (await fetch("manifest.json", { cache: "no-store" })).json();
                piecePage = null;
                route();
              } catch (error) {
                setStatus(error.message, "error");
                restoreBtn.disabled = false;
              }
            },
          },
          "Restaurar"
        );
        actions.push(restoreBtn);
      }

      return el(
        "article",
        { class: `version-item${ver.is_current ? " current" : ""}` },
        el("div", { class: "version-head" }, ...badges),
        ver.note ? el("p", { class: "version-note" }, ver.note) : null,
        chips,
        el("div", { class: "version-actions" }, ...actions),
        downloadsBox,
        diffBox
      );
    });

    listNode.replaceChildren(...items);
  }

  async function refresh() {
    try {
      const data = await apiJson(`/api/versions?piece=${encodeURIComponent(piece.id)}`);
      renderVersions(data.versions || []);
    } catch {
      listNode.replaceChildren(
        el(
          "p",
          { class: "muted small" },
          "Historial interactivo disponible al abrir el catálogo con scripts/serve_catalog.py."
        )
      );
    }
  }

  const saveForm = el(
    "form",
    {
      class: "versions-save",
      onsubmit: async (event) => {
        event.preventDefault();
        saveButton.disabled = true;
        setStatus("Guardando versión…");
        try {
          const data = await apiJson("/api/versions/save", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              piece: piece.id,
              note: noteInput.value.trim(),
              pinned: pinInput.checked,
            }),
          });
          noteInput.value = "";
          pinInput.checked = false;
          renderVersions(data.versions || []);
          const ver = data.version || {};
          if (ver.created) setStatus(`Guardada la versión v${ver.rev}.`, "ok");
          else if (ver.updated) setStatus(`Actualizada la nota/fijado de v${ver.rev}.`, "ok");
          else setStatus(`El modelo coincide con v${ver.rev}; sin cambios nuevos.`);
        } catch (error) {
          setStatus(error.message, "error");
        } finally {
          saveButton.disabled = false;
        }
      },
    },
    noteInput,
    el("label", { class: "versions-pin" }, pinInput, "Fijar"),
    saveButton
  );

  const node = el(
    "details",
    { class: "params-card versions-card" },
    el("summary", {}, "Versiones ", countBadge),
    el(
      "p",
      { class: "muted small" },
      "Snapshots locales de esta pieza (últimas 10 sin fijar, más todas las fijadas)."
    ),
    saveForm,
    compareBanner,
    status,
    listNode
  );

  refresh();

  return {
    node,
    bind(hooks) {
      viewerHooks = hooks;
      hooks.canvas.addEventListener("ghost-changed", (event) => {
        const { available, label } = event.detail;
        if (!available || !activeCompareLabel || label !== activeCompareLabel) {
          activeCompareLabel = "";
          compareBanner.hidden = true;
        }
      });
    },
  };
}

/**
 * Sección «Imprimir»: primero las dos acciones juntas (abrir en Bambu Studio / laminar) y su
 * resultado; después la geometría, los ajustes del laminador y los problemas registrados.
 */
function buildPrintPanel(piece, params) {
  const print = piece.print || {};
  const slice = buildSlice(piece);
  return el(
    "section",
    { class: "print-panel" },
    el("h2", {}, "Imprimir"),
    el(
      "p",
      { class: "muted small" },
      "«Abrir en Bambu Studio» pone cada bloque en su orientación de impresión sobre la cama de la A1 y lo abre para que elijas filamento y lamines tú. «Laminar» lo calcula aquí, con los ajustes de abajo, y solo da tiempo, filamento y avisos."
    ),
    el("div", { class: "print-actions" }, buildStudio(piece, params), slice.action),
    slice.result,
    el("h3", {}, "Geometría para imprimir"),
    buildPrintFacts(print.facts),
    el("h3", {}, "Ajustes del laminador"),
    buildPrintSettings(print.settings),
    el("h3", {}, "Problemas de impresión"),
    buildPrintIssues(print.issues)
  );
}

/** Número para mostrar: hasta 3 decimales, sin ceros de sobra. */
function fmtNumber(value) {
  return String(Number(Number(value).toFixed(3)));
}

const PLAIN = (text) => String(text ?? "").replace(/[*`]/g, "").trim();

const DIM_VERDICTS = {
  ok: ["✓", "dentro de la tolerancia"],
  off: ["✗", "fuera de la tolerancia"],
  info: ["≈", "medido, pero el README no da un valor y una tolerancia numéricos con que comparar"],
};

/**
 * Medidas críticas del README. "Especificado" y "Tol." salen de la tabla del README; "Modelado"
 * solo aparece donde la pieza lo mide sobre el sólido (projects/<pieza>/spec_measures.py):
 * donde no hay medida se deja "—", no se estima. Una medida con `ends` (los dos puntos entre los
 * que se midió) se puede señalar en el modelo; las que son una constante o salen de varios sitios
 * no tienen ubicación y se muestran sin botón.
 */
function buildDimensions(piece) {
  const node = el("div", { class: "dims" });
  const note = el("p", { class: "dim-note small", role: "status" });
  let viewer = null;
  let selected = null; // etiqueta de la fila señalada
  let current = [];

  const locatable = (row) => row.modelled !== null && Array.isArray(row.ends);

  /** Señala la fila en el visor y marca su fila de la tabla; sin fila, quita la cota. */
  function select(label) {
    selected = label;
    const row = current.find((entry) => entry.label === label);
    viewer?.setDimension(
      row && locatable(row) ? { label: row.label, value: row.modelled, ends: row.ends } : null
    );
    node.querySelectorAll(".dim-pick").forEach((button) => {
      const on = button.dataset.label === selected;
      button.setAttribute("aria-pressed", String(on));
      button.closest("tr").classList.toggle("selected", on);
    });
  }

  function update(dimensions, custom = false) {
    const rows = dimensions?.rows || [];
    current = rows;
    if (!rows.length) {
      selected = null;
      viewer?.setDimension(null);
      node.replaceChildren(
        el(
          "div",
          { class: "empty" },
          "El README de esta pieza no tiene tabla de medidas críticas."
        )
      );
      return;
    }
    const measured = rows.filter((row) => row.modelled !== null).length;
    const located = rows.filter(locatable).length;
    const table = el(
      "table",
      { class: "dims-table" },
      el(
        "thead",
        {},
        el(
          "tr",
          {},
          ["Medida", "Especificado", "Modelado", "Δ"].map((name) => el("th", {}, name))
        )
      ),
      el(
        "tbody",
        {},
        rows.map((row) => {
          const verdict = DIM_VERDICTS[row.status];
          const modelled = el("td", { class: `num ${row.status || "none"}` });
          if (row.modelled === null) {
            modelled.append("—");
            modelled.title = "No se mide sobre el sólido: solo especificado";
          } else {
            modelled.append(fmtNumber(row.modelled), verdict ? ` ${verdict[0]}` : "");
            if (verdict) modelled.title = verdict[1];
          }
          const name = locatable(row)
            ? el(
                "td",
                { title: PLAIN(row.note) },
                el(
                  "button",
                  {
                    class: "dim-pick",
                    type: "button",
                    "data-label": row.label,
                    "aria-pressed": "false",
                    onclick: () => select(selected === row.label ? null : row.label),
                  },
                  el("span", { class: "dim-glyph", "aria-hidden": "true" }, "⟷"),
                  PLAIN(row.label)
                )
              )
            : el(
                "td",
                {
                  class: "no-loc",
                  title: [
                    PLAIN(row.note),
                    row.modelled === null
                      ? "Sin medida sobre el sólido: no hay nada que señalar"
                      : "Sin ubicación: es una constante o sale de varias medidas, no de un par de puntos",
                  ]
                    .filter(Boolean)
                    .join(" — "),
                },
                PLAIN(row.label)
              );
          return el(
            "tr",
            { class: row.status === "off" ? "off" : "" },
            name,
            el(
              "td",
              { class: "num" },
              PLAIN(row.value) || "—",
              PLAIN(row.tolerance) ? el("span", { class: "tol" }, PLAIN(row.tolerance)) : null
            ),
            modelled,
            el(
              "td",
              { class: "num" },
              row.delta === null ? "" : `${row.delta > 0 ? "+" : ""}${fmtNumber(row.delta)}`
            )
          );
        })
      )
    );
    node.replaceChildren(
      ...[
        custom
          ? el("p", { class: "banner" }, "Modelado con tus parámetros; la especificación no cambia.")
          : null,
        located
          ? el(
              "p",
              { class: "muted small" },
              el("span", { class: "dim-glyph", "aria-hidden": "true" }, "⟷"),
              ` Pulsa una medida para verla sobre el modelo (${located} de ${rows.length}); ` +
                "las demás no tienen un par de puntos medido."
            )
          : null,
        note,
        el("div", { class: "table-wrap" }, table),
        el(
          "p",
          { class: "muted small" },
          `${measured} de ${rows.length} medidas se comprueban sobre el sólido (light_cad/measure.py); ` +
            "el resto es solo la especificación, a comprobar con calibre sobre la impresión."
        ),
        dimensions.error
          ? el("p", { class: "banner warn" }, `No se pudo medir: ${dimensions.error}`)
          : null,
      ].filter(Boolean)
    );
    // La cota señalada sigue al modelo regenerado; si ya no se puede medir, se quita y se dice.
    const lost = selected && !locatable(rows.find((row) => row.label === selected) || {});
    const lostLabel = selected;
    select(lost ? null : selected);
    if (lost) {
      note.textContent = `La cota «${lostLabel}» ya no se puede señalar con estos parámetros.`;
      note.className = "dim-note small warn";
    }
  }

  return {
    node,
    update,
    /** Conecta el visor: señala la cota elegida y cuenta si está oculta. */
    bind(value, canvas) {
      viewer = value;
      canvas.addEventListener("dimension-changed", (event) => {
        const { label, text, shown, exploded } = event.detail;
        note.className = "dim-note small";
        if (exploded) {
          note.textContent =
            `La cota «${label}» se oculta con los bloques separados (Separar): ` +
            "sus puntos son del modelo montado. Júntalos para verla.";
          note.classList.add("warn");
        } else if (shown) {
          note.textContent = `Señalada: ${label} = ${text}.`;
        } else {
          note.textContent = "";
        }
      });
      select(selected);
    },
  };
}

/**
 * El número que cabe en un campo de parámetro: ni vacío, ni no finito, ni fuera de su `min` y
 * `max`. Lo que no pasa esto no se escribe en la URL ni se abre desde ella.
 */
function paramNumber(input, text) {
  const source = String(text).trim();
  if (!source) return null;
  const value = Number(source);
  if (!Number.isFinite(value)) return null;
  if (value < Number(input.min) || value > Number(input.max)) return null;
  return value;
}

/**
 * Parámetros de diseño de la pieza (las constantes en mayúsculas de su script) y el botón que
 * pide al servidor local reconstruirla. No toca el script: solo cambia el modelo del visor.
 */
function buildParams(piece) {
  const list = piece.params || [];
  if (!list.length) {
    return { node: el("div", { hidden: "" }), bind() {}, fill() {}, values: () => ({}) };
  }

  let hooks = null;
  let filling = false; // rellenando desde la URL: esos valores ya están en el hash
  const status = el("p", { class: "params-status muted", role: "status" });
  const submit = el("button", { class: "btn primary", type: "submit" }, "Regenerar");
  const inputs = new Map();

  const rows = list.map((param) => {
    const input = el("input", {
      type: "number",
      step: param.integer ? "1" : "any",
      min: String(param.min),
      max: String(param.max),
      value: String(param.default),
      id: `param-${param.name}`,
      "aria-describedby": `hint-${param.name}`,
    });
    inputs.set(param.name, input);
    const row = el(
      "div",
      { class: "param" },
      el(
        "label",
        { for: `param-${param.name}`, title: param.description },
        el("code", {}, param.name),
        param.unit ? el("span", { class: "unit" }, param.unit) : null
      ),
      input,
      el(
        "span",
        { class: "hint", id: `hint-${param.name}` },
        `${param.description || ""} (por defecto ${fmtNumber(param.default)}; ` +
          `${fmtNumber(param.min)} a ${fmtNumber(param.max)})`
      )
    );
    input.addEventListener("input", () => {
      row.classList.toggle("changed", Number(input.value) !== param.default);
      row.classList.toggle("invalid", !input.checkValidity());
      // Lo que se puede compartir viaja en la URL de la ficha, sin crear historial.
      if (!filling) setHashQuery(valuesQuery());
    });
    return row;
  });
  const rowByName = new Map(list.map((param, index) => [param.name, rows[index]]));

  /** `?TOP_HEIGHT=70&WIDTH=20`: solo los valores distintos del defecto, y solo los usables. */
  function valuesQuery() {
    const parts = [];
    for (const param of list) {
      const input = inputs.get(param.name);
      const value = paramNumber(input, input.value);
      if (value !== null && value !== param.default) parts.push(`${param.name}=${value}`);
    }
    return parts.join("&");
  }

  /**
   * Los grupos del panel, o null si con 6 o menos parámetros se queda en una sola lista. Un grupo
   * es la primera palabra del nombre cuando al menos 2 parámetros la comparten (`LIP_HEIGHT` y
   * `LIP_ANCHOR` -> `LIP`); los que no entran en ninguno van al final, en «General». El orden es
   * el del script, por primera aparición.
   */
  function groupParams() {
    if (list.length <= 6) return null;
    const first = (param) => param.name.split("_")[0];
    const tally = new Map();
    for (const param of list) tally.set(first(param), (tally.get(first(param)) || 0) + 1);
    const grouped = new Map();
    const rest = [];
    for (const param of list) {
      const key = first(param);
      if (tally.get(key) > 1) {
        if (!grouped.has(key)) grouped.set(key, []);
        grouped.get(key).push(param);
      } else {
        rest.push(param);
      }
    }
    if (rest.length) grouped.set("General", [...(grouped.get("General") || []), ...rest]);
    return [...grouped];
  }

  /** {nombre: valor} de lo cambiado, o null si algún campo no es válido. */
  function collect() {
    const changed = {};
    for (const param of list) {
      const input = inputs.get(param.name);
      if (!input.checkValidity() || input.value === "") {
        input.reportValidity();
        return null;
      }
      if (Number(input.value) !== param.default) changed[param.name] = Number(input.value);
    }
    return changed;
  }

  function setStatus(text, kind = "") {
    status.textContent = text;
    status.className = `params-status ${kind || "muted"}`;
  }

  function restoreDefaults() {
    hooks.loadBlocks(piece.blocks);
    hooks.setDimensions(piece.dimensions);
    hooks.setDownload(null);
    setStatus("Mostrando los valores del script.");
  }

  async function regenerate(event) {
    event.preventDefault();
    if (!hooks) return;
    const changed = collect();
    if (changed === null) return;
    if (!Object.keys(changed).length) return restoreDefaults();
    submit.disabled = true;
    setStatus("Regenerando… (unos segundos)");
    try {
      const response = await fetch("/api/regenerate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ piece: piece.id, params: changed }),
      });
      let data = null;
      try {
        data = await response.json();
      } catch {
        /* respuesta que no es JSON: la cubre el mensaje de abajo */
      }
      if (!response.ok) {
        throw new Error(
          data?.error ||
            `${response.status}: este servidor no regenera piezas; abre el catálogo con scripts/serve_catalog.py`
        );
      }
      await hooks.loadBlocks(data.blocks, { compare: true });
      hooks.setDimensions(data.dimensions, true);
      hooks.setDownload(data.stl);
      const count = Object.keys(changed).length;
      setStatus(
        `Modelo regenerado con ${count} ${count === 1 ? "parámetro cambiado" : "parámetros cambiados"}. ` +
          "El modelo de antes queda en ámbar (casilla «Modelo anterior»). " +
          "El script de la pieza no se ha modificado.",
        "ok"
      );
    } catch (error) {
      setStatus(`No se pudo regenerar: ${error.message}`, "error");
    } finally {
      submit.disabled = false;
    }
  }

  const reset = el(
    "button",
    {
      class: "btn",
      type: "button",
      onclick: () => {
        for (const param of list) {
          const input = inputs.get(param.name);
          input.value = String(param.default);
          input.dispatchEvent(new Event("input"));
        }
        if (hooks) restoreDefaults();
      },
    },
    "Valores por defecto"
  );

  const groups = groupParams();
  const fields = groups
    ? groups.map(([title, params]) =>
        el(
          "div",
          { class: "param-group" },
          el("h3", { class: "param-group-title" }, title),
          el("div", { class: "params-list" }, params.map((param) => rowByName.get(param.name)))
        )
      )
    : rows;

  const node = el(
    "details",
    { class: "params-card", ...(list.length <= 6 ? { open: "" } : {}) },
    el("summary", {}, `Parámetros de diseño (${list.length})`),
    el(
      "p",
      { class: "muted small" },
      "Leídos del script de la pieza. Cambiar un valor reconstruye el modelo de este visor; no se guarda en el script."
    ),
    el(
      "form",
      { class: "params-form", onsubmit: regenerate },
      groups
        ? el("div", { class: "params-groups" }, fields)
        : el("div", { class: "params-list" }, fields),
      el("div", { class: "params-actions" }, submit, reset),
      status
    )
  );
  return {
    node,
    /** {nombre: valor} de lo cambiado en el formulario, o null si algún campo no es válido. */
    values: collect,
    bind(value) {
      hooks = value;
    },
    /**
     * Rellena los campos con una consulta `?TOP_HEIGHT=70` sin regenerar: abrir un enlace no pone
     * a trabajar al servidor, el usuario sigue pulsando «Regenerar». Los nombres que no son
     * parámetros de esta pieza se ignoran, y el texto de la URL nunca toca el HTML: solo se asigna
     * `input.value` de campos conocidos. Al final la URL se queda como los campos.
     */
    fill(query) {
      filling = true;
      let filled = false;
      try {
        for (const [name, raw] of new URLSearchParams(query)) {
          const input = inputs.get(name);
          if (!input) continue;
          const value = paramNumber(input, raw);
          if (value === null) continue;
          input.value = String(value);
          input.dispatchEvent(new Event("input"));
          filled = true;
        }
      } finally {
        filling = false;
      }
      if (filled) node.open = true;
      setHashQuery(valuesQuery());
    },
  };
}

/** Tabla de impresiones del README, con un estado vacío claro mientras no se haya impreso. */
function buildPrints(piece, base) {
  const log = piece.prints;
  if (!log) {
    return el(
      "div",
      { class: "empty" },
      "El README de esta pieza no tiene tabla de impresiones. Añade la sección «Prints» de la plantilla."
    );
  }
  if (!log.rows.length) {
    return el(
      "div",
      { class: "empty prints-empty" },
      el("strong", {}, "Aún no se ha impreso."),
      el(
        "p",
        {},
        "Cuando se imprima y se mida con calibre, anota una fila en la tabla de impresiones del " +
          `README (${log.columns.join(" · ")}): qué se midió y qué se corrige.`
      )
    );
  }
  const table = el(
    "table",
    { class: "prints-table" },
    el("thead", {}, el("tr", {}, log.columns.map((name) => el("th", {}, name)))),
    el(
      "tbody",
      {},
      log.rows.map((cells) =>
        el(
          "tr",
          {},
          cells.map((cell) => {
            const td = el("td", {});
            renderInline(cell, td, base);
            return td;
          })
        )
      )
    )
  );
  return el("div", { class: "table-wrap" }, table);
}

let galleryController = null;

/** Crea (una sola vez) el diálogo modal de galería para recorrer vistas página a página. */
function getGallery() {
  if (galleryController) return galleryController;

  let slides = [];
  let current = 0;
  let thumbButtons = [];

  const titleNode = el("strong", { class: "gallery-title" });
  const subtitleNode = el("span", { class: "gallery-sub muted" });
  const countNode = el("span", { class: "gallery-count" });
  const rawLink = el(
    "a",
    { class: "btn small", target: "_blank", rel: "noopener" },
    "Abrir original ↗"
  );
  const closeBtn = el(
    "button",
    {
      type: "button",
      class: "btn",
      "aria-label": "Cerrar galería",
      onclick: () => dialog.close(),
    },
    "✕"
  );
  const prevBtn = el(
    "button",
    {
      type: "button",
      class: "btn gallery-nav",
      "aria-label": "Vista anterior",
      onclick: () => step(-1),
    },
    "‹"
  );
  const nextBtn = el(
    "button",
    {
      type: "button",
      class: "btn gallery-nav",
      "aria-label": "Vista siguiente",
      onclick: () => step(1),
    },
    "›"
  );
  const img = el("img", { class: "gallery-img", alt: "" });
  const thumbs = el("div", { class: "gallery-thumbs" });

  const dialog = el(
    "dialog",
    { class: "gallery-dialog", "aria-label": "Galería de vistas" },
    el(
      "div",
      { class: "gallery-shell" },
      el(
        "div",
        { class: "gallery-head" },
        el("div", { class: "gallery-meta" }, titleNode, subtitleNode),
        el("div", { class: "gallery-actions" }, countNode, rawLink, closeBtn)
      ),
      el("div", { class: "gallery-stage" }, prevBtn, img, nextBtn),
      thumbs
    )
  );

  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener("keydown", (event) => {
    if (!slides.length) return;
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      step(-1);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      step(1);
    } else if (event.key === "Home") {
      event.preventDefault();
      go(0);
    } else if (event.key === "End") {
      event.preventDefault();
      go(slides.length - 1);
    }
  });
  window.addEventListener("hashchange", () => {
    if (dialog.open) dialog.close();
  });
  document.body.append(dialog);

  function go(index) {
    if (!slides.length) return;
    current = ((index % slides.length) + slides.length) % slides.length;
    const slide = slides[current];
    img.src = slide.src;
    img.alt = [slide.title, slide.subtitle, slide.label].filter(Boolean).join(" — ");
    titleNode.textContent = slide.title || "";
    subtitleNode.textContent = [slide.subtitle, slide.label].filter(Boolean).join(" · ");
    countNode.textContent = `${current + 1} / ${slides.length}`;
    rawLink.href = slide.src;
    const single = slides.length <= 1;
    prevBtn.hidden = single;
    nextBtn.hidden = single;
    thumbButtons.forEach((btn, idx) => {
      const active = idx === current;
      btn.classList.toggle("active", active);
      if (active) {
        btn.setAttribute("aria-current", "true");
        btn.scrollIntoView({ block: "nearest", inline: "center" });
      } else {
        btn.removeAttribute("aria-current");
      }
    });
  }

  function step(delta) {
    go(current + delta);
  }

  function open(nextSlides, startIndex = 0) {
    if (!nextSlides.length) return;
    slides = nextSlides;
    thumbButtons = slides.map((slide, idx) =>
      el(
        "button",
        {
          type: "button",
          class: "gallery-thumb",
          title: [slide.subtitle, slide.label].filter(Boolean).join(" · "),
          onclick: () => go(idx),
        },
        el("img", { src: slide.src, alt: slide.thumbLabel || slide.label, loading: "lazy" }),
        el("span", {}, slide.thumbLabel || slide.label)
      )
    );
    thumbs.replaceChildren(...thumbButtons);
    thumbs.hidden = slides.length <= 1;
    go(startIndex);
    if (!dialog.open) dialog.showModal();
  }

  galleryController = { open };
  return galleryController;
}

function openGallery(slides, startIndex = 0) {
  getGallery().open(slides, startIndex);
}

function renderFigureGrid(slides, onOpen) {
  return el(
    "div",
    { class: "renders renders-sheet" },
    slides.map((slide, index) =>
      el(
        "figure",
        {},
        el(
          "a",
          {
            href: slide.src,
            target: "_blank",
            rel: "noopener",
            onclick: (event) => {
              if (
                event.metaKey ||
                event.ctrlKey ||
                event.shiftKey ||
                event.altKey ||
                event.button !== 0
              ) {
                return;
              }
              event.preventDefault();
              onOpen(index);
            },
          },
          el("img", {
            src: slide.src,
            alt: `${slide.title}: vista ${slide.label}`,
            loading: "lazy",
          })
        ),
        el("figcaption", {}, slide.label)
      )
    )
  );
}

function makeRenderSlides(paths, title, subtitle, blockName = "") {
  return paths.map((path) => {
    const view = path.split("/").pop().replace(/\.png$/, "");
    const label = VIEW_NAMES[view] || view;
    return {
      src: path,
      title,
      subtitle,
      label,
      thumbLabel: blockName ? `${blockName} · ${label}` : label,
    };
  });
}

function buildRenders(piece) {
  const clean = piece.renders || [];
  const dimensioned = piece.renders_dimensioned || [];
  const blocks = piece.block_renders || [];
  if (!clean.length && !dimensioned.length) {
    return el("div", { class: "empty" }, "Sin renders.");
  }

  let mode = dimensioned.length ? "dimensioned" : "clean";
  let scope = "assembly";

  const toolbar = el("div", { class: "illo-bar renders-bar" });
  const content = el("div", {});

  function makeSwitcher(options, getValue, setValue) {
    const group = el("div", { class: "subtabs" });
    const buttons = options.map(([key, label]) => {
      const btn = el(
        "button",
        {
          type: "button",
          class: getValue() === key ? "active" : "",
          "aria-pressed": String(getValue() === key),
          onclick: () => {
            if (getValue() === key) return;
            setValue(key);
            syncButtons();
            renderContent();
          },
        },
        label
      );
      return [key, btn];
    });

    function syncButtons() {
      const active = getValue();
      for (const [key, btn] of buttons) {
        const isOn = key === active;
        btn.classList.toggle("active", isOn);
        btn.setAttribute("aria-pressed", String(isOn));
      }
    }

    group.append(...buttons.map(([, btn]) => btn));
    return group;
  }

  if (dimensioned.length && clean.length) {
    toolbar.append(
      makeSwitcher(
        [
          ["dimensioned", "Con cotas"],
          ["clean", "Limpios"],
        ],
        () => mode,
        (value) => {
          mode = value;
        }
      )
    );
  }

  if (blocks.length > 1) {
    toolbar.append(
      makeSwitcher(
        [
          ["assembly", "Conjunto"],
          ["blocks", `Por piezas (${blocks.length})`],
        ],
        () => scope,
        (value) => {
          scope = value;
        }
      )
    );
  }

  function renderContent() {
    if (scope === "blocks" && blocks.length > 1) {
      const intro = el(
        "p",
        { class: "muted small" },
        `${blocks.length} piezas impresas por separado. Haz clic en una vista para abrir la galería y recorrer todas las piezas.`
      );
      const allSlides = [];
      const sections = blocks.map((block) => {
        const paths =
          mode === "dimensioned" && block.renders_dimensioned?.length
            ? block.renders_dimensioned
            : block.renders || [];
        const dims = Array.isArray(block.size_mm)
          ? `${block.size_mm.map((v) => fmtNumber(v)).join(" × ")} mm`
          : "";
        const heading = dims ? `${block.name} — ${dims}` : block.name;
        const offset = allSlides.length;
        const slides = makeRenderSlides(paths, piece.title, heading, block.name);
        allSlides.push(...slides);
        return el(
          "section",
          { class: "render-block" },
          el("h3", {}, heading),
          renderFigureGrid(slides, (idx) => openGallery(allSlides, offset + idx))
        );
      });
      content.replaceChildren(intro, ...sections);
      return;
    }
    const paths = mode === "dimensioned" && dimensioned.length ? dimensioned : clean;
    const modeLabel = mode === "dimensioned" && dimensioned.length ? "Con cotas" : "Limpios";
    const slides = makeRenderSlides(paths, piece.title, modeLabel);
    const hint = el(
      "p",
      { class: "muted small" },
      "Haz clic en una vista para abrir la galería (flechas ← → para pasar de página)."
    );
    content.replaceChildren(
      hint,
      renderFigureGrid(slides, (idx) => openGallery(slides, idx))
    );
  }

  renderContent();
  return toolbar.children.length ? el("div", {}, toolbar, content) : content;
}

/** Imágenes que el README de la pieza enlaza (bocetos y fotos), en su propia pestaña. */
function buildReferences(piece) {
  const list = piece.references || [];
  if (!list.length) return el("div", { class: "empty" }, "Sin referencias.");
  return el(
    "div",
    { class: "renders" },
    list.map((ref) =>
      el(
        "figure",
        {},
        el(
          "a",
          { href: ref.path, target: "_blank", rel: "noopener" },
          el("img", {
            src: ref.path,
            alt: `Referencia de ${piece.title}: ${ref.name}`,
            loading: "lazy",
          })
        ),
        el("figcaption", {}, ref.name)
      )
    )
  );
}

/** Pestaña de ilustraciones de la pieza: selector por dibujo y un solo iframe, que se carga al
 * elegirla (select). Devuelve el panel con ese método; vacío si la pieza no tiene dibujos. */
function buildIllustrations(piece, list) {
  const pane = el("div", { class: "illos" });
  if (!list.length) {
    pane.select = () => {};
    return pane;
  }
  const switcher = el("div", { class: "subtabs" });
  const open = el(
    "a",
    { class: "hint", target: "_blank", rel: "noopener" },
    "abrir en una pestaña nueva ↗"
  );
  const frame = el("iframe", { class: "illo-frame", sandbox: "allow-scripts" });
  list.forEach((illo) => {
    switcher.append(
      el(
        "a",
        { href: `#/piece/${piece.id}/illustrations/${illo.name}`, "data-illo": illo.name },
        illo.name
      )
    );
  });
  pane.append(
    el(
      "p",
      { class: "muted" },
      "Dibujos del montaje hechos a partir de las cotas del README; la geometría la lleva el visor 3D."
    ),
    el("div", { class: "illo-bar" }, switcher, open),
    frame
  );
  pane.select = (name) => {
    const illo = list.find((entry) => entry.name === name) || list[0];
    switcher.querySelectorAll("a").forEach((link) => {
      link.classList.toggle("active", link.dataset.illo === illo.name);
    });
    if (frame.getAttribute("src") !== illo.html) frame.src = illo.html;
    frame.title = `Ilustración ${illo.name}`;
    open.href = illo.html;
  };
  return pane;
}

function pageIllustrations() {
  setActiveNav("illustrations");
  const list = manifest.illustrations;
  app.replaceChildren(
    el("h1", {}, "Ilustraciones"),
    el(
      "p",
      { class: "lead" },
      "Dibujos isométricos hechos con la skill anatomy a partir de las cotas del README. Explican el montaje; la geometría la lleva el visor 3D."
    ),
    list.length
      ? el(
          "div",
          { class: "list" },
          list.map((illo) =>
            el(
              "a",
              { class: "list-item", href: `#/piece/${illo.piece}/illustrations/${illo.name}` },
              el(
                "span",
                {},
                el("strong", {}, illo.name),
                " — ",
                manifest.pieces.find((piece) => piece.id === illo.piece)?.title || illo.piece
              ),
              el("span", { class: "hint" }, fmtBytes(illo.bytes))
            )
          )
        )
      : el(
          "div",
          { class: "empty" },
          "No hay ilustraciones generadas. Ejecuta los build.mjs de las piezas y después scripts/build_catalog.py."
        )
  );
}

/** Ruta antigua #/illustration/<html>: ahora cada dibujo vive en la pestaña de su pieza. */
function pageIllustration(htmlPath) {
  const illo = manifest.illustrations.find((entry) => entry.html === htmlPath);
  if (!illo) return pageMissing("No existe esa ilustración.");
  location.replace(`#/piece/${illo.piece}/illustrations/${illo.name}`);
}

function pageDocs() {
  setActiveNav("docs");
  const groups = [
    ["Documentación", manifest.docs.filter((doc) => doc.group === "docs")],
    ["Probes — mediciones", manifest.docs.filter((doc) => doc.group === "probes")],
  ];
  app.replaceChildren(
    el("h1", {}, "Documentos"),
    el("p", { class: "lead" }, "status, roadmap, decisions y probes, tal como están en docs/."),
    ...groups
      .filter(([, docs]) => docs.length)
      .map(([title, docs]) =>
        el(
          "div",
          {},
          el("h2", {}, title),
          el(
            "div",
            { class: "list" },
            docs.map((doc) =>
              el(
                "a",
                { class: "list-item", href: `#/doc/${doc.id}` },
                el("span", {}, doc.title),
                el("span", { class: "hint" }, doc.path)
              )
            )
          )
        )
      )
  );
}

async function pageDoc(id) {
  setActiveNav("docs");
  const doc = docById(id);
  if (!doc) return pageMissing(`No existe el documento "${id}".`);
  document.title = `${doc.title} — light-cad`;
  const container = el("div", { class: "md" }, el("p", { class: "muted" }, "Cargando…"));
  app.replaceChildren(
    el("a", { class: "back", href: "#/docs" }, "← Documentos"),
    el("h1", {}, doc.title),
    container
  );
  try {
    const md = await fetchText(doc.path);
    renderMarkdown(md, container, doc.path.split("/").slice(0, -1).join("/"), { stripTitle: true });
    const anchor = location.hash.split("#")[2];
    if (anchor) document.getElementById(anchor)?.scrollIntoView();
  } catch {
    container.replaceChildren(el("p", { class: "muted" }, "No se pudo cargar el documento."));
  }
}

/* ---------- papelera ---------- */

/** POST/GET de la papelera (light_cad/trash.py); el servidor valida todo, esto solo muestra. */
async function trashApi(url, body) {
  const response = await fetch(
    url,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
  );
  let data = null;
  try {
    data = await response.json();
  } catch {
    /* respuesta que no es JSON */
  }
  if (!response.ok) {
    throw new Error(
      data?.error || `${response.status}: requiere abrir el catálogo con scripts/serve_catalog.py`
    );
  }
  return data;
}

async function reloadManifest() {
  manifest = await (await fetch("manifest.json", { cache: "no-store" })).json();
  piecePage = null;
}

/** Botón «Eliminar» de la ficha: confirma y mueve la pieza a la papelera (se puede restaurar). */
function buildTrashButton(piece) {
  const status = el("span", { class: "params-status", role: "status" });
  const button = el(
    "button",
    {
      class: "btn danger",
      type: "button",
      onclick: async () => {
        const confirmed = window.confirm(
          `¿Eliminar «${piece.title}»?\n\n` +
            `La carpeta projects/${piece.id}/ se mueve a la papelera (artifacts/trash/): no se borra y ` +
            "se puede restaurar desde Papelera."
        );
        if (!confirmed) return;
        button.disabled = true;
        status.className = "params-status muted";
        status.textContent = "Moviendo a la papelera…";
        try {
          await trashApi("/api/trash", { piece: piece.id });
          await reloadManifest();
          location.hash = "#/trash";
        } catch (error) {
          status.className = "params-status error";
          status.textContent = error.message;
          button.disabled = false;
        }
      },
    },
    "Eliminar"
  );
  return el("div", { class: "trash-action" }, button, status);
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} kB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

async function pageTrash() {
  setActiveNav("trash");
  document.title = "Papelera — light-cad";
  const status = el("p", { class: "params-status", role: "status" });
  const list = el("div", { class: "list" });
  const emptyButton = el("button", { class: "btn danger", type: "button" }, "Vaciar papelera");
  const none = el(
    "p",
    { class: "muted" },
    "La papelera está vacía. Al eliminar una pieza desde su ficha, aparece aquí."
  );
  app.replaceChildren(
    el("div", { class: "page-head" }, el("h1", {}, "Papelera"), emptyButton),
    el(
      "p",
      { class: "lead" },
      "Piezas eliminadas del catálogo. Siguen en artifacts/trash/ (fuera de git) hasta que se vacía la papelera; restaurar nunca sobrescribe una carpeta existente."
    ),
    status,
    none,
    list
  );

  function say(text, kind = "muted") {
    status.className = `params-status ${kind}`;
    status.textContent = text;
  }

  function render(items) {
    none.hidden = items.length > 0;
    emptyButton.hidden = items.length === 0;
    list.replaceChildren(
      ...items.map((item) => {
        const restore = el(
          "button",
          {
            class: "btn",
            type: "button",
            onclick: async () => {
              restore.disabled = true;
              say(`Restaurando ${item.piece}…`);
              try {
                const data = await trashApi("/api/trash/restore", { id: item.id });
                await reloadManifest();
                render(data.trash);
                say(
                  data.catalog_rebuilt === false
                    ? `«${item.piece}» restaurada en projects/, pero no se pudo reconstruir su ficha: ejecuta scripts/build_catalog.py.`
                    : `«${item.piece}» restaurada en projects/${item.piece}/.`,
                  data.catalog_rebuilt === false ? "error" : "ok"
                );
              } catch (error) {
                say(error.message, "error");
                restore.disabled = false;
              }
            },
          },
          "Restaurar"
        );
        const when = item.trashed_at ? new Date(item.trashed_at).toLocaleString("es-ES") : "fecha desconocida";
        return el(
          "div",
          { class: "list-item trash-item" },
          el("span", {}, el("strong", {}, item.piece), ` · eliminada ${when}`),
          el("span", { class: "hint" }, `${item.files} ficheros, ${formatBytes(item.bytes)} · ${item.id}`),
          restore
        );
      })
    );
  }

  emptyButton.addEventListener("click", async () => {
    const confirmed = window.confirm(
      "¿Vaciar la papelera?\n\nSe borrarán para siempre todas las piezas que contiene. " +
        "Esta es la única acción que borra piezas de verdad y no se puede deshacer."
    );
    if (!confirmed) return;
    emptyButton.disabled = true;
    try {
      const data = await trashApi("/api/trash/empty", { confirm: "empty" });
      render(data.trash);
      say(`Papelera vaciada (${data.removed} ${data.removed === 1 ? "pieza borrada" : "piezas borradas"}).`, "ok");
    } catch (error) {
      say(error.message, "error");
    } finally {
      emptyButton.disabled = false;
    }
  });

  try {
    render((await trashApi("/api/trash")).trash);
  } catch (error) {
    emptyButton.hidden = true;
    none.hidden = true;
    say(error.message, "error");
  }
}

function pageMissing(message) {
  app.replaceChildren(
    el("a", { class: "back", href: "#/" }, "← Catálogo"),
    el("h1", {}, "No encontrado"),
    el("p", { class: "lead" }, message)
  );
}

/* ---------- nueva pieza ---------- */

// Mismas reglas que light_cad/newpiece.py (el servidor es quien decide; esto solo avisa antes).
const NEW_SLUG = /^[a-z0-9]+(-[a-z0-9]+)*$/;
const NEW_SLUG_MAX = 50;
const NEW_RESERVED = new Set([
  "con", "prn", "aux", "nul",
  ...Array.from({ length: 9 }, (_, i) => `com${i + 1}`),
  ...Array.from({ length: 9 }, (_, i) => `lpt${i + 1}`),
]);
const NEW_MAX_IMAGES = 10;
const NEW_MAX_IMAGE_BYTES = 10 * 1024 * 1024;
const NEW_MAX_MODELS = 3;
const NEW_MAX_MODEL_BYTES = 25 * 1024 * 1024;
const NEW_MODEL_EXTENSIONS = [".stl", ".step", ".stp"];
// 40 MB de texto e imágenes, más lo que ocupan los modelos ya convertidos a base64, más holgura.
const NEW_MAX_BODY_BYTES =
  40 * 1024 * 1024 + Math.ceil((NEW_MAX_MODELS * NEW_MAX_MODEL_BYTES * 4) / 3) + 1024 * 1024;
const NEW_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];
const NEW_MATERIALS = [
  ["PLA", "PLA"],
  ["PETG", "PETG"],
  ["other", "Otro"],
  ["unknown", "No lo sé"],
];

/** «Soporte para tubo Ø20» -> «soporte-para-tubo-20» (minúsculas, sin acentos, guiones simples). */
function slugify(text) {
  return text
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, NEW_SLUG_MAX)
    .replace(/-+$/g, "");
}

/** Por qué este identificador no sirve como carpeta, o "" si sirve. */
function slugProblem(slug) {
  if (!slug) return "Escribe un identificador.";
  if (slug.length > NEW_SLUG_MAX) return `Como mucho ${NEW_SLUG_MAX} caracteres.`;
  if (!NEW_SLUG.test(slug)) return "Solo minúsculas, números y guiones simples entre ellos (sin espacios ni acentos).";
  if (NEW_RESERVED.has(slug)) return "Ese nombre está reservado en Windows (con, nul, com1…). Elige otro.";
  if (manifest.pieces.some((piece) => piece.id.toLowerCase() === slug)) return "Ya existe una pieza con ese identificador.";
  return "";
}

/** Número de un campo de texto con coma o punto decimal; null si está vacío, NaN si no es un número. */
function parseMeasure(text) {
  const clean = text.trim().replace(",", ".");
  if (!clean) return null;
  return /^\d+(\.\d+)?$|^\.\d+$/.test(clean) ? Number(clean) : NaN;
}

function readBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
    reader.onerror = () => reject(new Error(`No se pudo leer ${file.name}`));
    reader.readAsDataURL(file);
  });
}

/** Si `name` acaba en una extensión de modelo 3D, sin distinguir mayúsculas. */
function isModelName(name) {
  const lower = (name || "").toLowerCase();
  return NEW_MODEL_EXTENSIONS.some((extension) => lower.endsWith(extension));
}

/** Si el navegador dice que `file` es una imagen JPEG, PNG o WebP. */
function isImageFile(file) {
  return NEW_IMAGE_TYPES.includes(file.type);
}

/** Mensaje en español para un fallo al crear el borrador; el texto del servidor va en el detalle. */
function newPieceFailure(status) {
  if (status === 0) {
    return location.protocol === "file:"
      ? "Has abierto el catálogo como fichero, sin servidor, y así no se pueden crear piezas. Ábrelo con scripts/serve_catalog.py."
      : "No se pudo hablar con el servidor local. Comprueba que scripts/serve_catalog.py sigue en marcha y vuelve a intentarlo; lo que has escrito sigue aquí.";
  }
  if (status === 404 || status === 405 || status === 501) {
    return "Este servidor no crea piezas. Abre el catálogo con scripts/serve_catalog.py.";
  }
  if (status === 409) return "Ya hay una carpeta con ese identificador en projects/. Cambia el identificador; no se ha tocado nada.";
  if (status === 413) return "Las imágenes o los modelos pesan demasiado. Quita alguno o usa versiones más pequeñas.";
  if (status === 415) return "Algún fichero no es una imagen JPEG, PNG o WebP ni un modelo STL o STEP. Quítalo o conviértelo.";
  if (status === 429) return "Hay otra operación en curso. Espera a que termine y pulsa «Crear borrador» otra vez.";
  if (status === 422) return "El servidor no acepta algún dato, alguna imagen o algún modelo. Mira el detalle técnico y corrígelo.";
  if (status >= 400 && status < 500) return "El servidor rechazó la petición. Recarga la página y vuelve a intentarlo.";
  return "No se pudo guardar el borrador. No se ha creado nada; vuelve a intentarlo.";
}

/** Copia `text` al portapapeles; false si el navegador no lo permite. */
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const area = el("textarea", { "aria-hidden": "true", tabindex: "-1" });
    area.value = text;
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.append(area);
    area.select();
    let done = false;
    try {
      done = document.execCommand("copy");
    } catch {
      done = false;
    }
    area.remove();
    return done;
  }
}

/**
 * Formulario «Nueva pieza»: nombre, para qué sirve, material, medidas críticas e imágenes. El
 * servidor local (POST /api/new-piece) escribe projects/<slug>/README.md con las imágenes limpias;
 * el agente IA lo completa después con la skill `new-piece` (`/new-piece <slug>` en Claude Code).
 * Si la petición falla, el formulario se queda como estaba.
 */
function pageNewPiece() {
  setActiveNav("pieces");
  document.title = "Nueva pieza — light-cad";
  const images = []; // { id, file, url, caption }
  const models = []; // { id, file, role, caption }
  let imageSeq = 0;
  let modelSeq = 0;
  let measureSeq = 0;
  let slugTouched = false;

  const field = (id, label, control, hint) =>
    el(
      "div",
      { class: "nm-field" },
      el("label", { for: id }, label),
      control,
      hint ? el("p", { class: "muted small", id: `${id}-hint` }, hint) : null
    );

  /* nombre e identificador */
  const name = el("input", { id: "nm-name", type: "text", maxlength: "80", autocomplete: "off", required: "", "aria-describedby": "nm-name-hint" });
  const slug = el("input", { id: "nm-slug", type: "text", maxlength: String(NEW_SLUG_MAX), autocomplete: "off", spellcheck: "false", "aria-describedby": "nm-slug-hint nm-slug-error" });
  const slugError = el("p", { class: "nm-error small", id: "nm-slug-error" });
  const slugPath = el("code", {}, "projects/…/");
  function showSlug() {
    slugPath.textContent = `projects/${slug.value || "…"}/`;
  }
  name.addEventListener("input", () => {
    if (!slugTouched) slug.value = slugify(name.value);
    showSlug();
    slugError.textContent = "";
  });
  slug.addEventListener("input", () => {
    slugTouched = slug.value !== "" && slug.value !== slugify(name.value);
    showSlug();
    slugError.textContent = "";
  });

  const purpose = el("textarea", { id: "nm-purpose", rows: "4", maxlength: "4000", "aria-describedby": "nm-purpose-hint" });
  const material = el(
    "fieldset",
    { class: "nm-fieldset" },
    el("legend", {}, "Material"),
    el(
      "div",
      { class: "nm-radios" },
      NEW_MATERIALS.map(([value, text]) =>
        el(
          "label",
          { class: "nm-radio" },
          el("input", { type: "radio", name: "nm-material", value, ...(value === "unknown" ? { checked: "" } : {}) }),
          text
        )
      )
    )
  );

  /* medidas críticas */
  const measureList = el("div", { class: "nm-measures" });
  function renumberMeasures() {
    [...measureList.children].forEach((row, index) => {
      row.setAttribute("aria-label", `Medida ${index + 1}`);
      row.querySelector("button").setAttribute("aria-label", `Quitar la medida ${index + 1}`);
    });
  }
  function addMeasure(focus = false) {
    const id = `nm-m${++measureSeq}`;
    const input = (suffix, label, extra = {}) =>
      el(
        "div",
        { class: "nm-field" },
        el("label", { for: `${id}-${suffix}` }, label),
        el("input", { id: `${id}-${suffix}`, type: "text", autocomplete: "off", "data-key": suffix, ...extra })
      );
    const row = el(
      "div",
      { class: "nm-measure", role: "group" },
      input("what", "Qué se mide", { maxlength: "120", placeholder: "p. ej. diámetro interior" }),
      input("value", "Valor (mm)", { inputmode: "decimal", placeholder: "20.4" }),
      input("tolerance", "Tol. ± (mm)", { inputmode: "decimal", placeholder: "0.2" }),
      input("why", "Por qué importa", { maxlength: "300", placeholder: "p. ej. encaja con un tubo" }),
      el("button", { class: "btn", type: "button", onclick: () => { row.remove(); renumberMeasures(); } }, "Quitar")
    );
    measureList.append(row);
    renumberMeasures();
    if (focus) row.querySelector("input").focus();
  }
  addMeasure();

  /* imágenes */
  const fileInput = el("input", {
    id: "nm-files",
    type: "file",
    multiple: "",
    accept: NEW_IMAGE_TYPES.join(","),
    class: "nm-file-input",
    "aria-describedby": "nm-files-hint",
  });
  const imageStatus = el("p", { class: "muted small nm-status", role: "status" });
  const imageList = el("ol", { class: "nm-images" });
  const drop = el(
    "div",
    { class: "nm-drop" },
    el("label", { class: "btn", for: "nm-files" }, "Elegir imágenes…"),
    fileInput,
    el(
      "p",
      { class: "muted small", id: "nm-files-hint" },
      `O suelta aquí las imágenes, o pégalas con Ctrl+V. JPEG, PNG o WebP; hasta ${NEW_MAX_IMAGES}, de ${NEW_MAX_IMAGE_BYTES / 1024 / 1024} MB como máximo cada una. La primera es el boceto principal. Se guardan sin metadatos (ubicación incluida) y reducidas a 2400 px.`
    )
  );

  function renderImages() {
    imageList.replaceChildren(
      ...images.map((image, index) => {
        const label = index === 0 ? "Boceto principal" : `Referencia ${index + 1}`;
        const captionId = `nm-cap-${image.id}`;
        return el(
          "li",
          { class: "nm-image" },
          el("img", { src: image.url, alt: `Vista previa: ${image.file.name || label}`, width: "96", height: "96" }),
          el(
            "div",
            { class: "nm-image-body" },
            el("p", { class: "nm-image-title" }, el("strong", {}, label), ` · ${fmtBytes(image.file.size)}`),
            el("label", { for: captionId, class: "small" }, `Pie de la imagen ${index + 1} (opcional)`),
            el("input", {
              id: captionId,
              type: "text",
              maxlength: "200",
              value: image.caption,
              oninput: (event) => { image.caption = event.target.value; },
            }),
            el(
              "div",
              { class: "nm-image-actions" },
              index > 0
                ? el("button", { class: "btn", type: "button", onclick: () => makeMain(image) }, "Hacer principal")
                : null,
              el("button", { class: "btn", type: "button", "aria-label": `Quitar la imagen ${index + 1}`, onclick: () => removeImage(image) }, "Quitar")
            )
          )
        );
      })
    );
  }
  function makeMain(image) {
    images.splice(images.indexOf(image), 1);
    images.unshift(image);
    imageStatus.textContent = "Boceto principal cambiado.";
    renderImages();
  }
  function removeImage(image) {
    images.splice(images.indexOf(image), 1);
    URL.revokeObjectURL(image.url);
    imageStatus.textContent = `Imagen quitada. ${images.length} ${images.length === 1 ? "imagen" : "imágenes"}.`;
    renderImages();
  }

  /**
   * Reparte los ficheros soltados o elegidos: una extensión de modelo va a la lista de modelos,
   * el resto (imágenes y lo que no sirva) a la de imágenes, que es quien sabe avisar de esto.
   */
  function addFiles(files) {
    const modelFiles = files.filter((file) => isModelName(file.name));
    const rest = files.filter((file) => !isModelName(file.name));
    if (modelFiles.length) addModels(modelFiles);
    addImages(rest);
  }
  function addImages(files) {
    const problems = [];
    let added = 0;
    for (const file of files) {
      if (!NEW_IMAGE_TYPES.includes(file.type)) {
        problems.push(`${file.name || "Imagen"}: solo JPEG, PNG o WebP.`);
      } else if (file.size > NEW_MAX_IMAGE_BYTES) {
        problems.push(`${file.name || "Imagen"}: pesa ${fmtBytes(file.size)}; el máximo es 10 MB.`);
      } else if (images.length >= NEW_MAX_IMAGES) {
        problems.push(`Ya hay ${NEW_MAX_IMAGES} imágenes; la sobrante no se ha añadido.`);
        break;
      } else {
        images.push({ id: ++imageSeq, file, url: URL.createObjectURL(file), caption: "" });
        added += 1;
      }
    }
    imageStatus.classList.toggle("nm-error", problems.length > 0);
    imageStatus.textContent = [added ? `${added} ${added === 1 ? "imagen añadida" : "imágenes añadidas"}.` : "", ...problems].filter(Boolean).join(" ");
    renderImages();
  }
  fileInput.addEventListener("change", () => {
    addFiles([...fileInput.files]);
    fileInput.value = "";
  });
  for (const type of ["dragenter", "dragover"]) {
    drop.addEventListener(type, (event) => {
      event.preventDefault();
      drop.classList.add("over");
    });
  }
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (event) => {
    event.preventDefault();
    drop.classList.remove("over");
    addFiles([...(event.dataTransfer?.files || [])]);
  });
  // Pegar una captura: solo cuando hay ficheros en el portapapeles (el texto pegado no se toca).
  function onPaste(event) {
    if (!form.isConnected) {
      document.removeEventListener("paste", onPaste);
      return;
    }
    const files = [...(event.clipboardData?.files || [])];
    if (!files.length) return;
    event.preventDefault();
    addFiles(files);
  }
  document.addEventListener("paste", onPaste);

  /* modelos 3D */
  const modelInput = el("input", {
    id: "nm-models",
    type: "file",
    multiple: "",
    accept: NEW_MODEL_EXTENSIONS.join(","),
    class: "nm-file-input",
    "aria-describedby": "nm-models-hint",
  });
  const modelStatus = el("p", { class: "muted small nm-status", role: "status" });
  const modelList = el("ol", { class: "nm-models" });
  const modelDrop = el(
    "div",
    { class: "nm-drop" },
    el("label", { class: "btn", for: "nm-models" }, "Elegir modelos…"),
    modelInput,
    el(
      "p",
      { class: "muted small", id: "nm-models-hint" },
      `O suéltalos aquí. STL o STEP, hasta ${NEW_MAX_MODELS}, de ${NEW_MAX_MODEL_BYTES / 1024 / 1024} MB como máximo cada uno. Sobre todo el objeto que la pieza tiene que sostener o con el que encaja. Un STL no tiene unidades: se asume mm. Se guardan en projects/<id>/modelos/ y no se suben a git (licencia y tamaño).`
    )
  );

  function renderModels() {
    modelList.replaceChildren(
      ...models.map((model, index) => {
        const position = index + 1;
        const roleId = `nm-role-${model.id}`;
        const captionId = `nm-ncap-${model.id}`;
        const option = (value, text) =>
          el("option", { value, ...(model.role === value ? { selected: "" } : {}) }, text);
        return el(
          "li",
          { class: "nm-model" },
          el("p", { class: "nm-image-title" }, model.file.name || `Modelo ${position}`, ` · ${fmtBytes(model.file.size)}`),
          el("label", { for: roleId, class: "small" }, "Qué es"),
          el(
            "select",
            { id: roleId, onchange: (event) => { model.role = event.target.value; } },
            option("fit", "Lo que la pieza sostiene o con lo que encaja"),
            option("reference", "Diseño de referencia (ideas, no se copia)")
          ),
          el("label", { for: captionId, class: "small" }, `Nota sobre el modelo ${position} (opcional)`),
          el("input", {
            id: captionId,
            type: "text",
            maxlength: "200",
            value: model.caption,
            oninput: (event) => { model.caption = event.target.value; },
          }),
          el(
            "div",
            { class: "nm-image-actions" },
            el("button", { class: "btn", type: "button", "aria-label": `Quitar el modelo ${position}`, onclick: () => removeModel(model) }, "Quitar")
          )
        );
      })
    );
  }
  function removeModel(model) {
    models.splice(models.indexOf(model), 1);
    modelStatus.classList.remove("nm-error");
    modelStatus.textContent = `Modelo quitado. ${models.length} ${models.length === 1 ? "modelo" : "modelos"}.`;
    renderModels();
  }
  function addModels(files) {
    const imageFiles = files.filter((file) => isImageFile(file));
    if (imageFiles.length) addImages(imageFiles);
    const problems = [];
    let added = 0;
    for (const file of files.filter((file) => !isImageFile(file))) {
      if (!isModelName(file.name)) {
        problems.push(`${file.name || "Modelo"}: solo STL o STEP.`);
      } else if (file.size > NEW_MAX_MODEL_BYTES) {
        problems.push(`${file.name || "Modelo"}: pesa ${fmtBytes(file.size)}; el máximo es 25 MB.`);
      } else if (models.length >= NEW_MAX_MODELS) {
        problems.push(`Ya hay ${NEW_MAX_MODELS} modelos; el sobrante no se ha añadido.`);
        break;
      } else {
        models.push({ id: ++modelSeq, file, role: "fit", caption: "" });
        added += 1;
      }
    }
    modelStatus.classList.toggle("nm-error", problems.length > 0);
    modelStatus.textContent = [added ? `${added} ${added === 1 ? "modelo añadido" : "modelos añadidos"}.` : "", ...problems].filter(Boolean).join(" ");
    renderModels();
  }
  modelInput.addEventListener("change", () => {
    addModels([...modelInput.files]);
    modelInput.value = "";
  });
  for (const type of ["dragenter", "dragover"]) {
    modelDrop.addEventListener(type, (event) => {
      event.preventDefault();
      modelDrop.classList.add("over");
    });
  }
  modelDrop.addEventListener("dragleave", () => modelDrop.classList.remove("over"));
  modelDrop.addEventListener("drop", (event) => {
    event.preventDefault();
    modelDrop.classList.remove("over");
    addModels([...(event.dataTransfer?.files || [])]);
  });

  /* envío */
  const status = el("p", { class: "params-status muted", role: "status" });
  const detail = el("div", {});
  const submit = el("button", { class: "btn primary", type: "submit" }, "Crear borrador");

  function collect() {
    if (!name.value.trim()) {
      name.focus();
      return { error: "Escribe un nombre para la pieza." };
    }
    const problem = slugProblem(slug.value);
    if (problem) {
      slugError.textContent = problem;
      slug.focus();
      return { error: problem };
    }
    const measures = [];
    for (const [index, row] of [...measureList.children].entries()) {
      const get = (key) => row.querySelector(`[data-key="${key}"]`);
      const value = parseMeasure(get("value").value);
      const tolerance = parseMeasure(get("tolerance").value);
      if (Number.isNaN(value) || Number.isNaN(tolerance)) {
        (Number.isNaN(value) ? get("value") : get("tolerance")).focus();
        return { error: `Medida ${index + 1}: el valor y la tolerancia son números en mm (por ejemplo 20,4).` };
      }
      const what = get("what").value.trim();
      const why = get("why").value.trim();
      if (!what && !why && value === null && tolerance === null) continue;
      measures.push({ what, value, tolerance, why });
    }
    const weight = [...images, ...models].reduce((sum, item) => sum + (item.file.size * 4) / 3, 0);
    if (weight > NEW_MAX_BODY_BYTES - 1024 * 1024) {
      return { error: "Las imágenes y los modelos pesan demasiado en total. Quita alguno o usa versiones más pequeñas." };
    }
    const checked = form.querySelector('input[name="nm-material"]:checked');
    return {
      body: {
        name: name.value.trim(),
        slug: slug.value,
        purpose: purpose.value.trim(),
        material: checked ? checked.value : "unknown",
        measures,
      },
    };
  }

  const form = el(
    "form",
    { class: "nm-form", novalidate: "" },
    field("nm-name", "Nombre de la pieza", name, "Cómo la llamas tú: «Soporte para el tubo del manillar»."),
    el(
      "div",
      { class: "nm-field" },
      el("label", { for: "nm-slug" }, "Identificador (nombre de la carpeta)"),
      slug,
      el("p", { class: "muted small", id: "nm-slug-hint" }, "Se deriva del nombre; puedes cambiarlo. Se guardará en ", slugPath, "."),
      slugError
    ),
    field("nm-purpose", "Para qué sirve", purpose, "Qué tiene que hacer, con qué objeto encaja y dónde se usa. Cuanto más concreto, menos preguntas."),
    material,
    el(
      "fieldset",
      { class: "nm-fieldset" },
      el("legend", {}, "Medidas críticas (opcional)"),
      el("p", { class: "muted small" }, "Las que tienen que salir exactas porque encajan con otra cosa. Lo que no sepas, déjalo vacío: el agente te lo preguntará, no lo inventa."),
      measureList,
      el("button", { class: "btn", type: "button", onclick: () => addMeasure(true) }, "Añadir medida")
    ),
    el(
      "fieldset",
      { class: "nm-fieldset" },
      el("legend", {}, "Imágenes (opcional)"),
      drop,
      imageStatus,
      imageList
    ),
    el(
      "fieldset",
      { class: "nm-fieldset" },
      el("legend", {}, "Modelos 3D (opcional)"),
      modelDrop,
      modelStatus,
      modelList
    ),
    el("div", { class: "params-actions" }, submit, el("a", { class: "btn", href: "#/" }, "Cancelar")),
    status,
    detail
  );

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    detail.replaceChildren();
    const { body, error } = collect();
    if (error) {
      status.className = "params-status error";
      status.textContent = error;
      return;
    }
    submit.disabled = true;
    status.className = "params-status muted";
    status.textContent = "Guardando el borrador…";
    let httpStatus = 0;
    try {
      body.images = await Promise.all(
        images.map(async (image) => ({ data: await readBase64(image.file), caption: image.caption.trim() }))
      );
      if (models.length) {
        body.models = await Promise.all(
          models.map(async (model) => ({
            data: await readBase64(model.file),
            name: model.file.name,
            role: model.role,
            caption: model.caption.trim(),
          }))
        );
      }
      const response = await fetch("/api/new-piece", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      httpStatus = response.status;
      let data = null;
      try {
        data = await response.json();
      } catch {
        /* respuesta que no es JSON: la cubre el mensaje de abajo */
      }
      if (!response.ok) throw new Error(data?.error || `HTTP ${response.status}`);
      images.forEach((image) => URL.revokeObjectURL(image.url));
      document.removeEventListener("paste", onPaste);
      showSaved(data);
    } catch (failure) {
      status.className = "params-status error";
      status.textContent = newPieceFailure(httpStatus);
      if (httpStatus === 409) {
        slugError.textContent = "Ya existe una carpeta con ese identificador.";
        slug.focus();
      }
      detail.append(
        el(
          "details",
          { class: "error-detail" },
          el("summary", {}, "Detalle técnico"),
          el("pre", {}, httpStatus ? `HTTP ${httpStatus}: ${failure.message}` : failure.message)
        )
      );
    } finally {
      submit.disabled = false;
    }
  });

  function showSaved(data) {
    const agentPrompt = `Follow the new-piece skill for ${data.folder}/`;
    const copyStatus = el("p", { class: "params-status muted", role: "status" });
    const copyAgent = el("button", { class: "btn primary", type: "button" }, "Copiar prompt");
    copyAgent.addEventListener("click", async () => {
      const done = await copyText(agentPrompt);
      copyStatus.className = `params-status ${done ? "ok" : "error"}`;
      copyStatus.textContent = done ? "Copiado. Pégalo en tu agente IA." : "No se pudo copiar: selecciona el texto y cópialo a mano.";
    });
    const copyClaude = el("button", { class: "btn", type: "button" }, "Copiar comando");
    copyClaude.addEventListener("click", async () => {
      const done = await copyText(data.prompt);
      copyStatus.className = `params-status ${done ? "ok" : "error"}`;
      copyStatus.textContent = done ? "Copiado. Pégalo en Claude Code." : "No se pudo copiar: selecciona el texto y cópialo a mano.";
    });
    const written = data.files.filter((name) => name !== "README.md");
    const writtenImages = written.filter((name) => !name.startsWith("modelos/")).length;
    const writtenModels = written.filter((name) => name.startsWith("modelos/")).length;
    const parts = ["README.md"];
    if (writtenImages) parts.push(`${writtenImages} ${writtenImages === 1 ? "imagen" : "imágenes"}`);
    if (writtenModels) parts.push(`${writtenModels} ${writtenModels === 1 ? "modelo 3D" : "modelos 3D"}`);
    const summary = parts.length === 1 ? parts[0] : `${parts.slice(0, -1).join(", ")} y ${parts[parts.length - 1]}`;
    app.replaceChildren(
      el("a", { class: "back", href: "#/" }, "← Piezas"),
      el("h1", {}, "Borrador guardado"),
      el(
        "div",
        { class: "nm-saved" },
        el(
          "p",
          { role: "status" },
          "Guardado en ",
          el("code", {}, `${data.folder}/`),
          `: ${summary}. Todavía no es una pieza del catálogo: no tiene script.`
        ),
        el("p", {}, "Siguiente paso: pega el prompt en tu agente IA (Antigravity, Codex, Claude Code…), en este repositorio. Leerá el borrador, te preguntará lo que falte y esperará tu visto bueno antes de modelar."),
        el("p", { class: "muted small" }, "Antigravity, Codex u otro agente:"),
        el("div", { class: "nm-prompt" }, el("code", { class: "nm-prompt-text" }, agentPrompt), copyAgent),
        el("p", { class: "muted small" }, "Claude Code:"),
        el("div", { class: "nm-prompt" }, el("code", { class: "nm-prompt-text" }, data.prompt), copyClaude),
        copyStatus,
        el(
          "div",
          { class: "params-actions" },
          el("button", { class: "btn", type: "button", onclick: () => pageNewPiece() }, "Crear otra pieza"),
          el("a", { class: "btn", href: "#/" }, "Volver a Piezas")
        )
      )
    );
  }

  showSlug();
  app.replaceChildren(
    el("a", { class: "back", href: "#/" }, "← Piezas"),
    el("h1", {}, "Nueva pieza"),
    el(
      "p",
      { class: "lead" },
      "Cuenta qué necesitas y adjunta un boceto o fotos. Se guarda un borrador en projects/ y tu agente IA lo termina de especificar contigo antes de modelar."
    ),
    form
  );
  name.focus();
}

/* ---------- router ---------- */

/** Ruta y consulta de un hash: `#/piece/x?A=1#ancla` -> [`/piece/x`, `A=1`]. El ancla queda fuera. */
function splitQuery(hash) {
  const [beforeAnchor] = hash.split("#");
  const cut = beforeAnchor.indexOf("?");
  return cut === -1
    ? [beforeAnchor, ""]
    : [beforeAnchor.slice(0, cut), beforeAnchor.slice(cut + 1)];
}

/** Deja `query` en la parte `?…` del hash, con `history.replaceState`: sin entrada de historial. */
function setHashQuery(query) {
  pieceQuery = query;
  const [path] = splitQuery(location.hash.replace(/^#/, ""));
  const next = `#${path || "/"}${query ? `?${query}` : ""}`;
  if (next !== (location.hash || "#/")) history.replaceState(null, "", next);
}

function route() {
  const hash = location.hash.replace(/^#/, "") || "/";
  const [path, query] = splitQuery(hash);
  const segments = path.split("/").filter(Boolean).map(decodeURIComponent);
  const [head, ...rest] = segments;

  // Misma pieza, otra pestaña: no se desmonta nada. Los enlaces de las pestañas no llevan la
  // consulta, así que aquí se repone la que había (o se aplican los valores de una URL nueva).
  if (head === "piece" && piecePage && piecePage.id === rest[0]) {
    if (query) piecePage.fill(query);
    else if (pieceQuery) history.replaceState(null, "", `#${path}?${pieceQuery}`);
    return piecePage.show(rest[1], rest.slice(2).join("/"));
  }
  piecePage = null;
  pieceQuery = "";
  if (disposeViewer) {
    disposeViewer();
    disposeViewer = null;
  }
  document.title = "Catálogo — light-cad";

  if (!segments.length) return pageCatalog();
  if (head === "piece") return pagePiece(rest[0], rest[1], rest.slice(2).join("/"), query);
  if (head === "new") return pageNewPiece();
  if (head === "trash") return pageTrash();
  if (head === "illustrations") return pageIllustrations();
  if (head === "illustration") return pageIllustration(rest.join("/"));
  if (head === "docs") return pageDocs();
  if (head === "doc") return pageDoc(rest.join("/"));
  return pageMissing("Esa página no existe.");
}

/* ---------- arranque ---------- */

async function boot() {
  try {
    manifest = await (await fetch("manifest.json")).json();
  } catch {
    app.replaceChildren(
      el("h1", {}, "Catálogo sin construir"),
      el(
        "p",
        { class: "lead" },
        "No hay manifest.json. Ejecuta ",
        el("code", {}, "python scripts/build_catalog.py"),
        " y vuelve a cargar."
      )
    );
    return;
  }
  document.getElementById("generated").textContent = `Catálogo generado el ${manifest.generated}`;
  window.addEventListener("hashchange", route);
  route();
}

boot();
