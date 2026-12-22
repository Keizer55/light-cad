// Visor 3D autónomo: no depende de app.js, del manifiesto ni del router, y solo importa three.
// light-cad-server lo copia byte a byte.
//
// Bloque: { name, color, alpha, glb } o { name, color, alpha, object } (Object3D en metros).
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const loader = new GLTFLoader();

/* ---------- utilities ---------- */

export function el(tag, attrs = {}, ...children) {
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

export function fmtNumber(value) {
  return String(Number(Number(value).toFixed(3)));
}

export function plural(count, singular, pluralWord = `${singular}s`) {
  return `${count} ${count === 1 ? singular : pluralWord}`;
}

/* ---------- 3D viewer ---------- */

// glTF is Y-up: CAD point (x, y, z) maps to viewer (x, z, -y).
const CAD_AXES = {
  X: new THREE.Vector3(1, 0, 0),
  Y: new THREE.Vector3(0, 0, -1),
  Z: new THREE.Vector3(0, 1, 0),
};

const VIEW_DIRECTIONS = {
  iso: new THREE.Vector3(1, 1, 1),
  front: new THREE.Vector3(0, 0, 1),
  top: new THREE.Vector3(0, 1, 0.001),
  side: new THREE.Vector3(1, 0, 0),
};

const VIEW_LABELS = [
  ["iso", "Iso"],
  ["front", "Front"],
  ["top", "Top"],
  ["side", "Side"],
];

const INITIAL_VIEW = new THREE.Vector3(0.7, 0.5, 1);
const EDGE_ANGLE = 30;
const XRAY_OPACITY = 0.22;
const GHOST_COLOR = 0xf59e0b;
const GHOST_OPACITY = 0.3;
const DEFAULT_COLOR = 0xc4cad2;
const SVG_NS = "http://www.w3.org/2000/svg";

function cadToViewer([x, y, z]) {
  return new THREE.Vector3()
    .addScaledVector(CAD_AXES.X, x)
    .addScaledVector(CAD_AXES.Y, y)
    .addScaledVector(CAD_AXES.Z, z);
}

function viewerToCad(point) {
  return [CAD_AXES.X, CAD_AXES.Y, CAD_AXES.Z].map(
    (axis) => Math.round(point.dot(axis) * 1e4) / 1e4
  );
}

export function svgEl(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
}

function defaultMaterial() {
  return new THREE.MeshStandardMaterial({
    color: DEFAULT_COLOR,
    roughness: 0.55,
    metalness: 0.05,
  });
}

function blockColor(block) {
  if (block.color) return new THREE.Color(block.color);
  let own = null;
  block.object?.traverse((child) => {
    if (!own && child.isMesh && child.material?.color) own = child.material.color;
  });
  return own ? own.clone() : new THREE.Color(DEFAULT_COLOR);
}

// Raíz en mm de un bloque: GLB por URL, o un Object3D ya cargado (en metros) que pasa a ser del visor.
async function loadRoot(block) {
  let root;
  if (block.object) {
    root = new THREE.Group();
    root.add(block.object);
  } else {
    root = (await loader.loadAsync(block.glb)).scene;
  }
  root.scale.setScalar(1000);
  return root;
}

function disposeRoot(root) {
  root.traverse((object) => object.geometry?.dispose());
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

export function createViewer(canvas, piece) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, stencil: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

  const scene = new THREE.Scene();
  const isDark = () => document.documentElement.dataset.theme !== "light";
  scene.background = new THREE.Color(isDark() ? 0x0b0f16 : 0xf8fafc);

  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 5000);
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;

  scene.add(new THREE.AmbientLight(0xffffff, 0.6));
  const sun = new THREE.DirectionalLight(0xffffff, 1.35);
  sun.position.set(1, 2, 1.5);
  scene.add(sun);
  const fill = new THREE.DirectionalLight(0xffffff, 0.55);
  fill.position.set(-1.5, -0.5, -1);
  scene.add(fill);

  const group = new THREE.Group();
  scene.add(group);

  let grid = null;
  let lastGridSize = 100;
  let lastGridY = 0;

  function buildGrid(size, yPos) {
    lastGridSize = size;
    lastGridY = yPos;
    if (grid) {
      scene.remove(grid);
      grid.geometry.dispose();
      grid.material.dispose();
    }
    const dark = isDark();
    grid = new THREE.GridHelper(
      size,
      Math.max(size / 10, 4),
      dark ? 0x3b63a8 : 0x94a3b8,
      dark ? 0x1d293e : 0xdbe4f0
    );
    grid.position.y = yPos;
    const materials = Array.isArray(grid.material) ? grid.material : [grid.material];
    for (const mat of materials) {
      mat.transparent = true;
      mat.opacity = dark ? 0.42 : 0.85;
      mat.needsUpdate = true;
    }
    scene.add(grid);
  }

  const isShown = (name) => (isolated !== null ? name === isolated : !hidden.has(name));
  const explodeNow = () => (isolated !== null ? 0 : explodeFactor);

  // Box3.setFromObject también cuenta lo invisible: se suman solo los bloques visibles.
  function visibleBox() {
    const box = new THREE.Box3();
    blockRoots.forEach((root, index) => {
      if (isShown(blockNames[index])) box.union(new THREE.Box3().setFromObject(root));
    });
    return box.isEmpty() ? box.setFromObject(group) : box;
  }

  function frameFrom(direction) {
    const box = visibleBox();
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

    const size = Math.ceil((radius * 4) / 10) * 10;
    buildGrid(size, box.min.y);
    controls.update();
  }

  function onThemeChange() {
    scene.background.set(isDark() ? 0x0b0f16 : 0xf8fafc);
    if (grid) buildGrid(lastGridSize, lastGridY);
  }
  window.addEventListener("theme-changed", onThemeChange);

  function fitView() {
    frameFrom(camera.position.clone().sub(controls.target));
  }

  function setView(name) {
    if (VIEW_DIRECTIONS[name]) frameFrom(VIEW_DIRECTIONS[name]);
  }

  // Section cut plane with stencil-capped solid faces.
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
    color: 0x0d1117,
    transparent: true,
    opacity: 0.55,
    clippingPlanes: [cutPlane],
  });

  function buildCaps(entry, index) {
    const base = entry.block.color
      ? new THREE.Color(entry.block.color)
      : (entry.materials[0]?.color?.clone() ?? new THREE.Color(DEFAULT_COLOR));
    const color = base.lerp(new THREE.Color(0xf59e0b), 0.5);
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
    cap.visible = isShown(entry.block.name);
    cap.onAfterRender = (renderingContext) => renderingContext.clearStencil();
    caps.push(cap);
    capGroup.add(cap);
  }

  function updateCut() {
    const active = cut.axis !== null && blockRoots.length > 0;
    renderer.localClippingEnabled = active;
    capGroup.visible = active;
    stencilMeshes.forEach((mesh) => {
      mesh.visible = active;
    });
    let value = null;
    if (active) {
      const axis = CAD_AXES[cut.axis];
      const box = visibleBox();
      const ends = [axis.dot(box.min), axis.dot(box.max)];
      const range = [Math.min(...ends), Math.max(...ends)];
      value = range[0] + (range[1] - range[0]) * cut.fraction;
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
  let isolated = null;
  let firstLoad = true;
  const hidden = new Set();
  const EXPLODE_GAIN = 1.0;
  let blockNames = [];

  // 2D SVG dimension overlay synced with the 3D camera.
  const stage = canvas.parentElement;
  const dimSvg = svgEl("svg", { class: "dim-overlay", "aria-hidden": "true" });
  const dimLine = svgEl("line", { class: "dim-line" });
  const dimTicks = [svgEl("line", { class: "dim-tick" }), svgEl("line", { class: "dim-tick" })];
  const dimLabel = el("div", { class: "dim-label", "aria-hidden": "true" });
  dimSvg.append(dimLine, ...dimTicks);
  stage.append(dimSvg, dimLabel);
  dimSvg.style.display = dimLabel.style.display = "none";
  let dimension = null;
  let dimState = "";
  const screenEnds = [new THREE.Vector3(), new THREE.Vector3()];

  function refreshDimension() {
    const shown = dimension !== null && explodeNow() === 0 && isolated === null;
    dimSvg.style.display = dimLabel.style.display = shown ? "" : "none";
    const exploded = dimension !== null && explodeNow() > 0;
    const single = dimension !== null && isolated !== null;
    const state = `${dimension?.label}|${dimension?.text}|${shown}|${exploded}|${single}`;
    if (state === dimState) return;
    dimState = state;
    canvas.dispatchEvent(
      new CustomEvent("dimension-changed", {
        detail: {
          label: dimension?.label ?? null,
          text: dimension?.text ?? null,
          shown,
          exploded,
          isolated: single,
          ends: shown ? dimension.points.map(viewerToCad) : null,
        },
      })
    );
  }

  function updateDimension() {
    if (dimension === null || explodeNow() !== 0 || isolated !== null) return;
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
    const removed =
      cut.axis !== null && dimension.points.some((point) => cutPlane.distanceToPoint(point) < -1e-6);
    const text = removed ? `${dimension.text} (in cut section)` : dimension.text;
    dimSvg.classList.toggle("removed", removed);
    if (dimLabel.textContent !== text) dimLabel.textContent = text;
    dimLabel.style.left = `${(a.x + b.x) / 2}px`;
    dimLabel.style.top = `${(a.y + b.y) / 2}px`;
  }

  function setDimension(next) {
    dimension = next
      ? { label: next.label, text: `${fmtNumber(next.value)} mm`, points: next.ends.map(cadToViewer) }
      : null;
    refreshDimension();
  }

  // Ghost overlay for comparing previous build or historical version.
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
  let ghosts = [];
  let ghostOn = true;
  let ghostToken = 0;
  let shownBlocks = null;

  function placeGhosts() {
    ghosts.forEach((ghost) => {
      const index = blockNames.indexOf(ghost.name);
      ghost.root.position.copy(ghost.origin);
      if (offsets && index >= 0) {
        ghost.root.position.addScaledVector(offsets[index], explodeNow() * EXPLODE_GAIN);
      }
      ghost.root.visible = ghostOn && isShown(ghost.name);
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

  function loadGhost(blocks, label = "") {
    const token = ++ghostToken;
    return Promise.all(
      blocks.map(async (block) => {
        return { name: block.name, root: await loadRoot(block) };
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

  function explodeOffsets() {
    const whole = new THREE.Box3().setFromObject(group);
    const global = whole.getCenter(new THREE.Vector3());
    return blockRoots.map((root) =>
      new THREE.Box3().setFromObject(root).getCenter(new THREE.Vector3()).sub(global)
    );
  }

  function placeBlocks() {
    if (!offsets) return;
    blockRoots.forEach((root, index) => {
      root.position.copy(origins[index]).addScaledVector(offsets[index], explodeNow() * EXPLODE_GAIN);
    });
    placeGhosts();
    refreshDimension();
    updateCut();
  }

  function setExplode(factor) {
    explodeFactor = factor;
    placeBlocks();
  }

  function applyVisibility() {
    meshes.forEach((mesh) => {
      mesh.visible = isShown(mesh.userData.block);
    });
    caps.forEach((cap) => {
      cap.visible = isShown(cap.userData.block);
    });
    placeGhosts();
  }

  function emitIsolation() {
    canvas.dispatchEvent(new CustomEvent("isolation-changed", { detail: { name: isolated } }));
  }

  function isolate(name) {
    const next = blockNames.length > 1 && blockNames.includes(name) ? name : null;
    if (next === isolated) return;
    isolated = next;
    applyVisibility();
    placeBlocks();
    fitView();
    emitIsolation();
  }

  function step(delta) {
    const count = blockNames.length;
    if (count < 2) return;
    const index = blockNames.indexOf(isolated);
    const next = index < 0 ? (delta > 0 ? 0 : count - 1) : (index + delta + count) % count;
    isolate(blockNames[next]);
  }

  const raycaster = new THREE.Raycaster();
  function onDoubleClick(event) {
    if (blockNames.length < 2) return;
    const rect = canvas.getBoundingClientRect();
    raycaster.setFromCamera(
      new THREE.Vector2(
        ((event.clientX - rect.left) / rect.width) * 2 - 1,
        1 - ((event.clientY - rect.top) / rect.height) * 2
      ),
      camera
    );
    const hit = raycaster
      .intersectObjects(meshes.filter((mesh) => mesh.visible), false)
      .find(({ point }) => cut.axis === null || cutPlane.distanceToPoint(point) >= -1e-6);
    if (hit) isolate(isolated === null ? hit.object.userData.block : null);
  }
  canvas.addEventListener("dblclick", onDoubleClick);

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

  function loadBlocks(blocks, { compare = false } = {}) {
    const token = ++loadToken;
    canvas.dispatchEvent(new CustomEvent("blocks-loading"));
    const pending = blocks.map(async (block) => {
      const root = await loadRoot(block);
      const loaded = { root, block, meshes: [], materials: [] };
      root.traverse((child) => {
        if (!child.isMesh) return;
        let source = child.material || defaultMaterial();
        if (block.object) {
          // Los nodos de un mismo GLB pueden compartir material: cada bloque usa el suyo.
          source = source.clone();
          child.material?.dispose();
        }
        const material = applyBlockStyle(source, block);
        material.clippingPlanes = [cutPlane];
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
        if (token !== loadToken) {
          loaded.forEach((entry) => {
            disposeRoot(entry.root);
            entry.materials.forEach((material) => material.dispose());
          });
          return;
        }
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
        const lost = isolated !== null && !(blockNames.length > 1 && blockNames.includes(isolated));
        if (lost) isolated = null;
        applyVisibility();
        applyDisplayMode();
        offsets = explodeOffsets();
        const size = new THREE.Box3().setFromObject(group).getSize(new THREE.Vector3());
        modelSize = { x: size.x, y: size.z, z: size.y };
        placeBlocks();
        if (firstLoad) frameFrom(INITIAL_VIEW);
        else if (lost) fitView();
        firstLoad = false;
        const previous = shownBlocks;
        shownBlocks = blocks;
        const urls = (list) => list.map((block) => block.glb).join();
        // Los bloques `object` ya se han consumido y liberado: no se pueden recargar como fantasma.
        const reloadable = previous?.every((block) => !block.object);
        if (!compare) clearGhost();
        else if (reloadable && urls(previous) !== urls(blocks)) loadGhost(previous);
        if (lost) emitIsolation();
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
    getBlockNames: () => [...blockNames],
    getIsolated: () => isolated,
    getBlockSize(name) {
      const root = blockRoots[blockNames.indexOf(name)];
      if (!root) return null;
      const size = new THREE.Box3().setFromObject(root).getSize(new THREE.Vector3());
      return { x: size.x, y: size.z, z: size.y };
    },
    isolate,
    step,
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
      if (isolated !== null) {
        isolate(null);
        return;
      }
      applyVisibility();
      updateCut();
    },
    dispose() {
      loadToken += 1;
      cancelAnimationFrame(frame);
      window.removeEventListener("theme-changed", onThemeChange);
      canvas.removeEventListener("dblclick", onDoubleClick);
      observer.disconnect();
      controls.dispose();
      clearBlocks();
      clearGhost();
      if (grid) {
        scene.remove(grid);
        grid.geometry.dispose();
        grid.material.dispose();
      }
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

export function buildViewControls(viewer, canvas) {
  const views = el(
    "div",
    { class: "seg", role: "group", "aria-label": "Camera views" },
    VIEW_LABELS.map(([name, label], idx) =>
      el(
        "button",
        {
          class: "btn",
          type: "button",
          title: `${label} view (key ${idx + 1})`,
          onclick: () => viewer.setView(name),
        },
        label
      )
    ),
    el(
      "button",
      {
        class: "btn",
        type: "button",
        title: "Reset camera framing (key R)",
        onclick: () => viewer.fitView(),
      },
      "Reset"
    )
  );

  const cutRangeId = "viewer-cut-pos";
  const position = el("input", {
    id: cutRangeId,
    type: "range",
    min: "0",
    max: "1000",
    value: "500",
    disabled: "disabled",
    "aria-label": "Section cut position",
    oninput: (event) => viewer.setCut({ fraction: event.target.value / 1000 }),
  });
  const flip = el("input", {
    type: "checkbox",
    disabled: "disabled",
    onchange: (event) => viewer.setCut({ flip: event.target.checked }),
  });
  const readout = el("output", { class: "cut-value", for: cutRangeId }, "");
  const ghostBox = el("input", {
    type: "checkbox",
    disabled: "disabled",
    onchange: (event) => viewer.setGhost(event.target.checked),
  });
  const ghostHint = el("span", { class: "hint" }, "");
  const ghostToggle = el(
    "label",
    { title: "Available after regenerating with different parameters or comparing a version" },
    ghostBox,
    el("span", { class: "swatch ghost-swatch" }),
    "Previous model",
    ghostHint
  );
  canvas.addEventListener("ghost-changed", (event) => {
    const { available, label } = event.detail;
    ghostBox.disabled = !available;
    ghostBox.checked = available;
    ghostToggle.title = available
      ? "Overlays the previous build or selected version in translucent amber"
      : "Available after regenerating or comparing a version";
    ghostHint.textContent = available ? `${label ? `${label} in ` : ""}amber (uncapped cut)` : "";
  });
  const axisButtons = [
    ["No cut", null],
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
      el("div", { class: "seg", role: "group", "aria-label": "Section cut axis" }, axisButtons),
      el("label", { for: cutRangeId }, "Position", position),
      el("label", {}, flip, "Flip"),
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
        "Edges"
      ),
      el(
        "label",
        {},
        el("input", {
          type: "checkbox",
          onchange: (event) => viewer.setXray(event.target.checked),
        }),
        "X-ray"
      ),
      ghostToggle
    )
  );
}

/* ---------- block row ---------- */

export function buildBlockControls(viewer, canvas, blocks) {
  const node = el("div", { class: "viewer-block-controls" });
  const checked = new Map();
  let names = "";
  let slider = null;
  let showButtons = [];
  let explode = "0";

  function sync() {
    const isolated = viewer.getIsolated();
    showButtons.forEach(([name, button]) => {
      button.setAttribute("aria-pressed", String(name === isolated));
    });
    if (slider) slider.disabled = isolated !== null;
  }

  function render(list) {
    names = JSON.stringify(list.map((block) => block.name));
    slider = null;
    showButtons = [];
    node.replaceChildren();
    node.hidden = list.length < 2;
    if (node.hidden) return;

    const row = el("div", { class: "viewer-controls" });
    list.forEach((block) => {
      const checkbox = el("input", {
        type: "checkbox",
        onchange: (event) => {
          checked.set(block.name, event.target.checked);
          viewer.setVisible(block.name, event.target.checked);
        },
      });
      checkbox.checked = checked.get(block.name) ?? true;
      const color = `#${blockColor(block).getHexString()}`;
      row.append(
        el(
          "label",
          {},
          checkbox,
          el("span", { class: "swatch", style: `background:${color};opacity:${block.alpha ?? 1}` }),
          block.name
        )
      );
    });
    slider = el("input", {
      type: "range",
      min: "0",
      max: "100",
      "aria-label": "Explode distance",
      oninput: (event) => {
        explode = event.target.value;
        viewer.setExplode(explode / 100);
      },
      onchange: () => viewer.fitView(),
    });
    slider.value = explode;
    row.append(el("label", {}, "Explode", slider));

    const choice = (name, label) => {
      const button = el(
        "button",
        { class: "btn", type: "button", onclick: () => viewer.isolate(name) },
        label
      );
      showButtons.push([name, button]);
      return button;
    };
    const stepper = (delta, label, key) =>
      el(
        "button",
        { class: "btn", type: "button", title: `${label} block (key ${key})`, onclick: () => viewer.step(delta) },
        label
      );

    node.append(
      row,
      el(
        "div",
        { class: "viewer-controls" },
        el("span", { "aria-hidden": "true" }, "Show"),
        el(
          "div",
          { class: "seg block-seg", role: "group", "aria-label": "Show" },
          choice(null, "All"),
          list.map((block) => choice(block.name, block.name))
        ),
        el("div", { class: "seg" }, stepper(-1, "Previous", "["), stepper(1, "Next", "]"))
      )
    );
    sync();
  }

  render(blocks);
  canvas.addEventListener("isolation-changed", sync);
  canvas.addEventListener("blocks-ready", () => {
    const loaded = viewer.getBlockNames();
    if (JSON.stringify(loaded) !== names) {
      render(loaded.map((name) => blocks.find((block) => block.name === name) || { name }));
    }
    sync();
  });
  return node;
}

// Atajos de aislamiento ([ ] y Esc). Devuelve true si ha consumido la tecla.
export function isolationKey(viewer, event) {
  const target = event.target;
  const tag = target?.tagName || "";
  const typing =
    tag === "TEXTAREA" ||
    tag === "SELECT" ||
    target?.isContentEditable ||
    (tag === "INPUT" && !["checkbox", "radio", "range", "button"].includes(target.type));
  if (typing || event.metaKey || document.querySelector("dialog[open]")) return false;
  if (viewer.getBlockNames().length < 2) return false;
  if (event.key === "Escape") {
    if (viewer.getIsolated() === null) return false;
    viewer.isolate(null);
    return true;
  }
  if (event.key !== "[" && event.key !== "]") return false;
  // AltGr llega como Ctrl+Alt en Windows; Ctrl o Alt sueltos son atajos del navegador.
  if (event.ctrlKey !== event.altKey) return false;
  viewer.step(event.key === "]" ? 1 : -1);
  return true;
}
