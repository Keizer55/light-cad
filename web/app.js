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

  const meshes = [];
  let grid = null;
  const disposables = [];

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

  /** Bloque en su posición de montaje -> su desplazamiento respecto al centro del conjunto. */
  function explodeOffsets() {
    const whole = new THREE.Box3().setFromObject(group);
    const global = whole.getCenter(new THREE.Vector3());
    return blockRoots.map((root) =>
      new THREE.Box3().setFromObject(root).getCenter(new THREE.Vector3()).sub(global)
    );
  }

  let offsets = null;
  const origins = [];
  const blockRoots = [];
  const EXPLODE_GAIN = 1.0; // con el control al máximo, cada bloque dobla su distancia al centro

  function setExplode(factor) {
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

  const pending = piece.blocks.map(async (block) => {
    const gltf = await loader.loadAsync(block.glb);
    const root = gltf.scene;
    root.scale.setScalar(1000); // glTF en metros; el repo trabaja en mm
    root.traverse((child) => {
      if (!child.isMesh) return;
      const material = applyBlockStyle(child.material || defaultMaterial(), block);
      child.material = material;
      disposables.push(material);
      child.userData.block = block.name;
      meshes.push(child);
    });
    group.add(root);
    return root;
  });

  Promise.all(pending)
    .then((roots) => {
      blockRoots.push(...roots);
      offsets = explodeOffsets();
      roots.forEach((root) => origins.push(root.position.clone()));
      fitView();
      canvas.dispatchEvent(new CustomEvent("blocks-ready"));
    })
    .catch((error) => {
      canvas.dispatchEvent(
        new CustomEvent("blocks-error", { detail: String(error.message || error) })
      );
    });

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
    setVisible(blockName, visible) {
      meshes.forEach((mesh) => {
        if (mesh.userData.block === blockName) mesh.visible = visible;
      });
    },
    dispose() {
      cancelAnimationFrame(frame);
      observer.disconnect();
      controls.dispose();
      scene.traverse((object) => {
        if (object.geometry) object.geometry.dispose();
      });
      disposables.forEach((material) => material.dispose());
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

function pageCatalog() {
  setActiveNav("pieces");
  const grid = el("div", { class: "grid" });
  const count = manifest.pieces.length;
  app.replaceChildren(
    el("h1", {}, "Piezas"),
    el(
      "p",
      { class: "lead" },
      `${count} ${count === 1 ? "pieza" : "piezas"} de projects/, con su visor 3D, sus medidas y sus descargas.`
    ),
    count
      ? grid
      : el(
          "div",
          { class: "empty" },
          "No hay piezas todavía. Copia projects/_template/ y construye algo."
        )
  );
  for (const piece of manifest.pieces) {
    grid.append(
      el(
        "a",
        { class: "card", href: `#/piece/${piece.id}` },
        piece.thumbnail
          ? el("img", { src: piece.thumbnail, alt: `Render de ${piece.title}`, loading: "lazy" })
          : el("div", { class: "card-body" }, "Sin render"),
        el(
          "div",
          { class: "card-body" },
          el("div", { class: "card-title" }, piece.title),
          piece.description
            ? el("div", { class: "card-desc" }, piece.description)
            : null,
          piece.status ? el("span", { class: "badge" }, piece.status) : null
        )
      )
    );
  }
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
  const modelPane = el(
    "div",
    { class: "piece-layout" },
    viewerPanel,
    el(
      "div",
      { class: "side-panel" },
      buildMetaTable(piece),
      el("h2", {}, "Descargas"),
      buildDownloads(piece)
    )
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

  let viewer;
  try {
    viewer = createViewer(canvas, piece);
  } catch (error) {
    status.textContent = `No se pudo abrir WebGL: ${error.message}`;
  }
  disposeViewer = viewer ? () => viewer.dispose() : null;

  if (viewer) {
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
      .then((md) => renderMarkdown(md, readme, piece.readme.split("/").slice(0, -1).join("/")))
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
  if (!piece.downloads.length) {
    return el(
      "p",
      { class: "muted" },
      "Sin STL/STEP exportados todavía: ejecuta el script de la pieza."
    );
  }
  return el(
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
  );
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
