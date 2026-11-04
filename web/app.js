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
function renderMarkdown(md, container, base) {
  container.innerHTML = DOMPurify.sanitize(marked.parse(md));
  fixLinks(container, base);
}

/** Un fragmento de markdown en línea (una celda de tabla) dentro de `node`, ya saneado. */
function renderInline(md, node, base) {
  node.innerHTML = DOMPurify.sanitize(marked.parseInline(md));
  fixLinks(node, base);
}

function fixLinks(container, base) {
  for (const link of container.querySelectorAll("a[href]")) {
    const href = link.getAttribute("href");
    if (href.startsWith("#") || /^[a-z][a-z0-9+.-]*:/i.test(href)) continue;
    const [path, anchor] = href.split("#");

    if (path.endsWith(".py")) {
      // El script no se copia al catálogo: mejor texto plano que un enlace roto.
      link.replaceWith(document.createTextNode(link.textContent));
      continue;
    }

    const resolved = resolveHref(base, path);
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
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(
    matchMedia("(prefers-color-scheme: dark)").matches ? 0x1a1f26 : 0xffffff
  );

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

  function fitView() {
    const box = new THREE.Box3().setFromObject(group);
    if (box.isEmpty()) return;
    const center = box.getCenter(new THREE.Vector3());
    const radius = box.getBoundingSphere(new THREE.Sphere()).radius;
    const distance = radius / Math.sin((camera.fov * Math.PI) / 360);
    camera.position.copy(
      center.clone().add(new THREE.Vector3(0.7, 0.5, 1).normalize().multiplyScalar(distance * 1.15))
    );
    camera.near = Math.max(distance / 100, 0.01);
    camera.far = distance * 100;
    camera.updateProjectionMatrix();
    controls.target.copy(center);

    if (grid) scene.remove(grid);
    const size = Math.ceil(radius * 4 / 10) * 10;
    grid = new THREE.GridHelper(size, Math.max(size / 10, 4), 0x8a939d, 0xd7dce2);
    grid.position.y = box.min.y;
    if (matchMedia("(prefers-color-scheme: dark)").matches) {
      grid.material.opacity = 0.35;
      grid.material.transparent = true;
    }
    scene.add(grid);
    controls.update();
  }

  // Estado de los bloques cargados. `loadBlocks` los sustituye enteros (al regenerar con otros
  // parámetros); los toggles y el explode se conservan entre cargas.
  let blockRoots = [];
  let origins = [];
  let offsets = null;
  let meshes = [];
  let materials = [];
  let explodeFactor = 0;
  let loadToken = 0;
  let firstLoad = true;
  const hidden = new Set();
  const EXPLODE_GAIN = 1.0; // con el control al máximo, cada bloque dobla su distancia al centro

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
  }

  function clearBlocks() {
    blockRoots.forEach((root) => {
      group.remove(root);
      root.traverse((object) => {
        if (object.geometry) object.geometry.dispose();
      });
    });
    materials.forEach((material) => material.dispose());
    blockRoots = [];
    origins = [];
    offsets = null;
    meshes = [];
    materials = [];
  }

  /** Carga (o sustituye) los bloques del visor. Una carga más nueva descarta a la anterior. */
  function loadBlocks(blocks) {
    const token = ++loadToken;
    const pending = blocks.map(async (block) => {
      const gltf = await loader.loadAsync(block.glb);
      const root = gltf.scene;
      root.scale.setScalar(1000); // glTF en metros; el repo trabaja en mm
      const loaded = { root, meshes: [], materials: [] };
      root.traverse((child) => {
        if (!child.isMesh) return;
        const material = applyBlockStyle(child.material || defaultMaterial(), block);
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
        for (const entry of loaded) {
          group.add(entry.root);
          blockRoots.push(entry.root);
          origins.push(entry.root.position.clone());
          meshes.push(...entry.meshes);
          materials.push(...entry.materials);
        }
        meshes.forEach((mesh) => {
          mesh.visible = !hidden.has(mesh.userData.block);
        });
        offsets = explodeOffsets();
        setExplode(explodeFactor);
        // Al regenerar se conserva la cámara, para comparar; "Encuadre" la reencuadra.
        if (firstLoad) fitView();
        firstLoad = false;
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
    renderer.render(scene, camera);
  }
  loop();

  return {
    fitView,
    setExplode,
    loadBlocks,
    setVisible(blockName, visible) {
      if (visible) hidden.delete(blockName);
      else hidden.add(blockName);
      meshes.forEach((mesh) => {
        if (mesh.userData.block === blockName) mesh.visible = visible;
      });
    },
    dispose() {
      loadToken += 1; // una carga en vuelo ya no debe tocar la escena
      cancelAnimationFrame(frame);
      observer.disconnect();
      controls.dispose();
      clearBlocks();
      renderer.dispose();
    },
  };
}

/* ---------- páginas ---------- */

function setActiveNav(name) {
  document.querySelectorAll("#nav a").forEach((link) => {
    link.classList.toggle("active", link.dataset.nav === name);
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

// Filtros del catálogo: se conservan al ir a una pieza y volver.
const catalogFilter = { query: "", stage: "", printed: "", kind: "" };

function pieceMatches(piece, filter) {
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
      el("div", { class: "card-title" }, piece.title),
      piece.description ? el("div", { class: "card-desc" }, piece.description) : null,
      el(
        "div",
        { class: "badges" },
        piece.status ? el("span", { class: "badge" }, piece.status) : null,
        el(
          "span",
          { class: `badge ${prints ? "printed" : "unprinted"}` },
          prints ? `${prints} ${prints === 1 ? "impresión" : "impresiones"}` : "sin imprimir"
        )
      )
    )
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
      options.map(([value, text]) => el("option", { value }, text))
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
      ...STAGES.map(([emoji, name]) => [emoji, `${emoji} ${name} (${stageCounts[emoji]})`]),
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

  function clearFilters() {
    Object.assign(catalogFilter, { query: "", stage: "", printed: "", kind: "" });
    search.value = "";
    selects.forEach((control) => (control.value = ""));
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
    el("h1", {}, "Piezas"),
    el(
      "p",
      { class: "lead" },
      "Piezas de projects/, con su visor 3D, sus medidas críticas, su registro de impresión y sus descargas."
    ),
    total
      ? el(
          "div",
          {},
          el("div", { class: "filters" }, search, ...selects),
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
  ["illustrations", "Ilustraciones"],
];

// Ficha abierta: {id, show(tab, sub)}. Cambiar de pestaña dentro de la misma pieza no vuelve a
// montar la página (ni el visor WebGL): el router llama a show() y listo.
let piecePage = null;

function pagePiece(id, tab = "model", sub = "") {
  setActiveNav("pieces");
  const piece = manifest.pieces.find((entry) => entry.id === id);
  if (!piece) return pageMissing(`No existe la pieza "${id}".`);

  document.title = `${piece.title} — light-cad`;
  const illustrations = manifest.illustrations.filter((illo) => illo.piece === piece.id);

  // Modelo 3D: visor con sus controles y, al lado, la ficha y las descargas.
  const canvas = el("canvas", { id: "viewer-canvas" });
  const status = el("p", { class: "muted" }, "Cargando el modelo…");
  const blockControls = el("div", {});
  const viewerPanel = el("div", { class: "viewer-panel" }, canvas, blockControls, status);
  const readmeBase = piece.readme ? piece.readme.split("/").slice(0, -1).join("/") : "";
  const dimensions = buildDimensions(piece, readmeBase);
  const params = buildParams(piece);
  const downloads = buildDownloads(piece);
  const modelPane = el(
    "div",
    {},
    el(
      "div",
      { class: "piece-layout" },
      el("div", { class: "main-col" }, viewerPanel, params.node),
      el(
        "div",
        { class: "side-panel" },
        buildMetaTable(piece),
        el("h2", {}, "Medidas críticas"),
        dimensions.node,
        el("h2", {}, "Descargas"),
        downloads.node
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
    illustrations: illoPane,
  };

  const tabs = el(
    "nav",
    { class: "tabs", "aria-label": "Secciones de la pieza" },
    PIECE_TABS.filter(([key]) => key !== "illustrations" || illustrations.length).map(
      ([key, label]) =>
        el(
          "a",
          { href: `#/piece/${piece.id}/${key}`, "data-tab": key },
          label,
          key === "illustrations"
            ? el("span", { class: "count" }, String(illustrations.length))
            : null
        )
    )
  );

  function show(wanted, wantedSub) {
    const key =
      panes[wanted] && (wanted !== "illustrations" || illustrations.length) ? wanted : "model";
    tabs.querySelectorAll("a").forEach((link) => {
      link.classList.toggle("active", link.dataset.tab === key);
    });
    for (const [name, pane] of Object.entries(panes)) pane.hidden = name !== key;
    if (key === "illustrations") illoPane.select(wantedSub);
  }
  piecePage = { id: piece.id, show };

  app.replaceChildren(
    ...[
      el("a", { class: "back", href: "#/" }, "← Todas las piezas"),
      el("h1", {}, piece.title),
      piece.description ? el("p", { class: "lead" }, piece.description) : null,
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
      loadBlocks: (blocks) => viewer.loadBlocks(blocks),
      setDimensions: dimensions.update,
      setDownload: downloads.setCustom,
    });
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
      blockControls.append(
        el("label", {}, "Exploded", slider),
        el(
          "button",
          { class: "btn", type: "button", onclick: () => viewer.fitView() },
          "Encuadre"
        )
      );
    }
    canvas.addEventListener("blocks-ready", () => {
      status.textContent = `${piece.blocks.length} ${
        piece.blocks.length === 1 ? "bloque" : "bloques"
      } · arrastra para girar, rueda para acercar`;
    });
    canvas.addEventListener("blocks-error", (event) => {
      status.textContent = `No se pudo cargar el GLB: ${event.detail}. Ejecuta scripts/build_catalog.py.`;
    });
  }

  if (piece.readme) {
    fetchText(piece.readme)
      .then((md) => renderMarkdown(md, readme, readmeBase))
      .catch(() => readme.replaceChildren(el("p", { class: "muted" }, "No se pudo cargar el README.")));
  } else {
    readme.replaceChildren(el("p", { class: "muted" }, "Esta pieza no tiene README de especificación."));
  }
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
 * donde no hay medida se deja "—", no se estima.
 */
function buildDimensions(piece) {
  const node = el("div", { class: "dims" });

  function update(dimensions, custom = false) {
    const rows = dimensions?.rows || [];
    if (!rows.length) {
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
    const table = el(
      "table",
      { class: "dims-table" },
      el(
        "thead",
        {},
        el(
          "tr",
          {},
          ["Medida", "Especificado", "Tol.", "Modelado", "Δ"].map((name) => el("th", {}, name))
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
          return el(
            "tr",
            { class: row.status === "off" ? "off" : "" },
            el("td", { title: PLAIN(row.note) }, PLAIN(row.label)),
            el("td", { class: "num" }, PLAIN(row.value) || "—"),
            el("td", { class: "num" }, PLAIN(row.tolerance) || "—"),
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
        el("div", { class: "table-wrap" }, table),
        el(
          "p",
          { class: "muted small" },
          `${measured} de ${rows.length} medidas se comprueban sobre el sólido (common/measure.py); ` +
            "el resto es solo la especificación, a comprobar con calibre sobre la impresión."
        ),
        dimensions.error
          ? el("p", { class: "banner warn" }, `No se pudo medir: ${dimensions.error}`)
          : null,
      ].filter(Boolean)
    );
  }
  return { node, update };
}

/**
 * Parámetros de diseño de la pieza (las constantes en mayúsculas de su script) y el botón que
 * pide al servidor local reconstruirla. No toca el script: solo cambia el modelo del visor.
 */
function buildParams(piece) {
  const list = piece.params || [];
  if (!list.length) return { node: el("div", { hidden: "" }), bind() {} };

  let hooks = null;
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
    });
    return row;
  });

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
      await hooks.loadBlocks(data.blocks);
      hooks.setDimensions(data.dimensions, true);
      hooks.setDownload(data.stl);
      const count = Object.keys(changed).length;
      setStatus(
        `Modelo regenerado con ${count} ${count === 1 ? "parámetro cambiado" : "parámetros cambiados"}. ` +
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

  const node = el(
    "details",
    { class: "params-card", open: "" },
    el("summary", {}, `Parámetros de diseño (${list.length})`),
    el(
      "p",
      { class: "muted small" },
      "Leídos del script de la pieza. Cambiar un valor reconstruye el modelo de este visor; no se guarda en el script."
    ),
    el(
      "form",
      { class: "params-form", onsubmit: regenerate },
      el("div", { class: "params-list" }, rows),
      el("div", { class: "params-actions" }, submit, reset),
      status
    )
  );
  return {
    node,
    bind(value) {
      hooks = value;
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

function buildRenders(piece) {
  if (!piece.renders.length) return el("div", { class: "empty" }, "Sin renders.");
  return el(
    "div",
    { class: "renders" },
    piece.renders.map((path) => {
      const view = path.split("/").pop().replace(/\.png$/, "");
      return el(
        "figure",
        {},
        el("img", { src: path, alt: `Vista ${view}`, loading: "lazy" }),
        el("figcaption", {}, VIEW_NAMES[view] || view)
      );
    })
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
    groups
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
    renderMarkdown(md, container, doc.path.split("/").slice(0, -1).join("/"));
    const anchor = location.hash.split("#")[2];
    if (anchor) document.getElementById(anchor)?.scrollIntoView();
  } catch {
    container.replaceChildren(el("p", { class: "muted" }, "No se pudo cargar el documento."));
  }
}

function pageMissing(message) {
  app.replaceChildren(
    el("a", { class: "back", href: "#/" }, "← Catálogo"),
    el("h1", {}, "No encontrado"),
    el("p", { class: "lead" }, message)
  );
}

/* ---------- router ---------- */

function route() {
  const hash = location.hash.replace(/^#/, "") || "/";
  const [path] = hash.split("#");
  const segments = path.split("/").filter(Boolean).map(decodeURIComponent);
  const [head, ...rest] = segments;

  // Misma pieza, otra pestaña: no se desmonta nada.
  if (head === "piece" && piecePage && piecePage.id === rest[0]) {
    return piecePage.show(rest[1], rest.slice(2).join("/"));
  }
  piecePage = null;
  if (disposeViewer) {
    disposeViewer();
    disposeViewer = null;
  }
  document.title = "Catálogo — light-cad";

  if (!segments.length) return pageCatalog();
  if (head === "piece") return pagePiece(rest[0], rest[1], rest.slice(2).join("/"));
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
