/* light-cad local catalog: hash-routed SPA over manifest.json, zero build and zero CDN. */

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { marked } from "marked";
import DOMPurify from "dompurify";

const app = document.getElementById("app");
const loader = new GLTFLoader();

let manifest = null;
let disposeViewer = null;
const routeCleanups = [];

function registerCleanup(fn) {
  routeCleanups.push(fn);
}

function runRouteCleanups() {
  while (routeCleanups.length) {
    try {
      routeCleanups.pop()();
    } catch {
      /* ignore teardown errors */
    }
  }
}

const VIEW_NAMES = {
  iso: "Isometric",
  front: "Front",
  top: "Top",
  side: "Side",
};

marked.use({ gfm: true, breaks: false });

/* ---------- theme ---------- */

function getTheme() {
  return document.documentElement.dataset.theme === "light" ? "light" : "dark";
}

function syncThemeToggle() {
  const button = document.getElementById("theme-toggle");
  if (!button) return;
  const isDark = getTheme() === "dark";
  button.setAttribute("aria-pressed", String(isDark));
  const label = button.querySelector(".lc-lamp-switch__label");
  if (label) label.textContent = isDark ? "On" : "Off";
  const aria = isDark
    ? "Switch to light mode and turn the lamp off"
    : "Switch to dark mode and turn the lamp on";
  button.setAttribute("aria-label", aria);
  button.setAttribute("title", aria);
}

function initThemeToggle() {
  const button = document.getElementById("theme-toggle");
  syncThemeToggle();
  if (button) {
    button.addEventListener("click", () => {
      const next = getTheme() === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      try {
        localStorage.setItem("light-cad-theme", next);
      } catch {
        /* storage unavailable */
      }
      syncThemeToggle();
      window.dispatchEvent(new Event("theme-changed"));
    });
  }
  const media = matchMedia("(prefers-color-scheme: light)");
  media.addEventListener("change", () => {
    let saved = null;
    try {
      saved = localStorage.getItem("light-cad-theme");
    } catch {
      saved = null;
    }
    if (saved === "light" || saved === "dark") return;
    document.documentElement.dataset.theme = media.matches ? "light" : "dark";
    syncThemeToggle();
    window.dispatchEvent(new Event("theme-changed"));
  });
}

/* ---------- utilities ---------- */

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

function fmtNumber(value) {
  return String(Number(Number(value).toFixed(3)));
}

function plural(count, singular, pluralWord = `${singular}s`) {
  return `${count} ${count === 1 ? singular : pluralWord}`;
}

function startElapsedTimer(statusNode, message) {
  const started = Date.now();
  const render = () => {
    const secs = Math.floor((Date.now() - started) / 1000);
    const m = Math.floor(secs / 60);
    const s = String(secs % 60).padStart(2, "0");
    statusNode.textContent = secs > 0 ? `${message} (${m}:${s})` : message;
  };
  render();
  const timer = setInterval(render, 1000);
  return {
    stop() {
      clearInterval(timer);
    },
  };
}

/** Resolve href relative to `base` against the site root ('' = root). */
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

/* ---------- toast & confirmation dialog ---------- */

function clearToast() {
  const root = document.getElementById("toast-root");
  if (!root) return;
  root.hidden = true;
  root.replaceChildren();
}

function showUndoToast({ message, undoLabel = "Undo", onUndo, linkHref, linkLabel }) {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const actions = el("div", { class: "toast-actions" });
  if (onUndo) {
    const undoBtn = el("button", { class: "btn primary", type: "button" }, undoLabel);
    undoBtn.addEventListener("click", async () => {
      undoBtn.disabled = true;
      try {
        await onUndo();
      } finally {
        undoBtn.disabled = false;
      }
    });
    actions.append(undoBtn);
  }
  if (linkHref && linkLabel) {
    actions.append(el("a", { class: "btn", href: linkHref }, linkLabel));
  }
  actions.append(
    el(
      "button",
      {
        class: "btn",
        type: "button",
        "aria-label": "Dismiss notification",
        onclick: clearToast,
      },
      "Dismiss"
    )
  );
  root.replaceChildren(el("div", { class: "toast-bar" }, el("span", {}, message), actions));
  root.hidden = false;
}

let confirmController = null;

function confirmDialog({ title, message, confirmLabel = "Confirm", cancelLabel = "Cancel", danger = false }) {
  if (!confirmController) {
    const titleEl = el("h2", { id: "confirm-title" });
    const messageEl = el("p", { id: "confirm-message" });
    const cancelBtn = el("button", { class: "btn", type: "button" }, "Cancel");
    const okBtn = el("button", { class: "btn", type: "button" }, "Confirm");
    const dialog = el(
      "dialog",
      {
        class: "confirm-dialog",
        "aria-labelledby": "confirm-title",
        "aria-describedby": "confirm-message",
      },
      el(
        "div",
        { class: "confirm-shell" },
        titleEl,
        messageEl,
        el("div", { class: "confirm-actions" }, cancelBtn, okBtn)
      )
    );
    document.body.append(dialog);
    let resolver = null;
    const finish = (value) => {
      if (dialog.open) dialog.close();
      const cb = resolver;
      resolver = null;
      if (cb) cb(value);
    };
    cancelBtn.addEventListener("click", () => finish(false));
    okBtn.addEventListener("click", () => finish(true));
    dialog.addEventListener("cancel", (event) => {
      event.preventDefault();
      finish(false);
    });
    dialog.addEventListener("click", (event) => {
      if (event.target === dialog) finish(false);
    });
    confirmController = (opts) =>
      new Promise((resolve) => {
        if (resolver) resolver(false);
        resolver = resolve;
        titleEl.textContent = opts.title;
        messageEl.textContent = opts.message;
        cancelBtn.textContent = opts.cancelLabel || "Cancel";
        okBtn.textContent = opts.confirmLabel || "Confirm";
        okBtn.className = `btn ${opts.danger ? "danger" : "primary"}`;
        dialog.showModal();
        cancelBtn.focus();
      });
  }
  return confirmController({ title, message, confirmLabel, cancelLabel, danger });
}

/* ---------- markdown -> DOM, with catalog links ---------- */

function docById(id) {
  return manifest.docs.find((doc) => doc.id === id) || null;
}

function docByPath(path) {
  return manifest.docs.find((doc) => doc.path === path) || null;
}

function pieceByReadmePath(path) {
  return manifest.pieces.find((piece) => piece.readme === path) || null;
}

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

function renderInline(md, node, base) {
  node.innerHTML = DOMPurify.sanitize(marked.parseInline(md));
  fixLinks(node, base);
}

function plainInline(md) {
  const node = document.createElement("span");
  node.innerHTML = DOMPurify.sanitize(marked.parseInline(String(md ?? "")));
  return node.textContent;
}

const IMAGE_LINK = /\.(?:jpe?g|png|gif|webp|avif|svg)$/i;

function fixLinks(container, base) {
  for (const link of container.querySelectorAll("a[href]")) {
    const href = link.getAttribute("href");
    if (href.startsWith("#") || /^[a-z][a-z0-9+.-]*:/i.test(href)) continue;
    const [path, anchor] = href.split("#");

    if (/\.(?:py|mjs|js)$/i.test(path)) {
      link.replaceWith(document.createTextNode(link.textContent));
      continue;
    }

    const resolved = resolveHref(base, path);
    if (IMAGE_LINK.test(path)) {
      link.setAttribute("href", anchor ? `${resolved}#${anchor}` : resolved);
      continue;
    }
    const doc = docByPath(resolved);
    const piece = doc ? null : pieceByReadmePath(resolved);
    if (doc) {
      link.setAttribute("href", `#/doc/${doc.id}${anchor ? "#" + anchor : ""}`);
    } else if (piece) {
      link.setAttribute("href", pieceHref(piece.id));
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

/* ---------- projects, variants & lock helpers ---------- */

function pieceHref(id, tab = "", sub = "") {
  let href = `#/piece/${encodeURIComponent(id)}`;
  if (tab) href += `/${encodeURIComponent(tab)}`;
  if (sub) href += `/${sub.split("/").map(encodeURIComponent).join("/")}`;
  return href;
}

function createLockSvg(size = 12) {
  const svg = svgEl("svg", {
    class: "badge-lock-icon",
    viewBox: "0 0 16 16",
    width: String(size),
    height: String(size),
    fill: "none",
    "aria-hidden": "true",
  });
  svg.append(
    svgEl("rect", {
      x: "3",
      y: "7",
      width: "10",
      height: "7",
      rx: "1.6",
      stroke: "currentColor",
      "stroke-width": "1.6",
    }),
    svgEl("path", {
      d: "M5 7V5a3 3 0 0 1 6 0v2",
      stroke: "currentColor",
      "stroke-width": "1.6",
      "stroke-linecap": "round",
    })
  );
  return svg;
}

function makeFixedBadge(label = "Fixed") {
  return el("span", { class: "badge fixed" }, createLockSvg(11), label);
}

function projectList() {
  return Array.isArray(manifest?.projects) ? manifest.projects : [];
}

function projectById(slug) {
  return projectList().find((entry) => entry.id === slug || entry.slug === slug) || null;
}

function standaloneTemplates() {
  return (manifest?.pieces || []).filter((entry) => !entry.is_variant && !entry.project);
}

async function localApi(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  let data = null;
  try {
    data = await response.json();
  } catch {
    /* non-JSON response handled below */
  }
  if (!response.ok) {
    throw new Error(
      data?.error ||
        `${response.status}: start the catalog with scripts/serve_catalog.py to save changes`
    );
  }
  return data;
}

function buildModalShell(titleText) {
  const closeBtn = el(
    "button",
    { class: "btn", type: "button", "aria-label": "Close dialog" },
    "Close"
  );
  const status = el("p", { class: "params-status muted", role: "status" });
  const form = el("form", { class: "modal-form", novalidate: "" });
  const dialog = el("dialog", { class: "modal-dialog" }, form);
  form.append(el("div", { class: "modal-head" }, el("h3", {}, titleText), closeBtn));

  const close = () => {
    if (dialog.open) dialog.close();
    dialog.remove();
  };
  closeBtn.addEventListener("click", close);
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) close();
  });
  dialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    close();
  });
  document.body.append(dialog);
  return { dialog, form, status, close };
}

function openProjectDialog(existing = null, { onSaved } = {}) {
  const { dialog, form, status, close } = buildModalShell(
    existing ? "Edit project" : "New project"
  );
  const nameInput = el("input", {
    type: "text",
    required: "",
    maxlength: "120",
    placeholder: "e.g. Camera shelf",
    value: existing?.name || "",
  });
  const descInput = el("textarea", {
    rows: "3",
    maxlength: "500",
    placeholder: "Optional notes about this project group.",
  });
  descInput.value = existing?.description || "";
  const cancelBtn = el("button", { class: "btn", type: "button", onclick: close }, "Cancel");
  const submitBtn = el(
    "button",
    { class: "btn primary", type: "submit" },
    existing ? "Save project" : "Create project"
  );
  form.append(
    el("label", { class: "modal-field" }, el("span", {}, "Project name"), nameInput),
    el("label", { class: "modal-field" }, el("span", {}, "Description (optional)"), descInput),
    status,
    el("div", { class: "modal-actions" }, cancelBtn, submitBtn)
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const name = nameInput.value.trim();
    if (!name) {
      status.className = "params-status error";
      status.textContent = "Enter a project name.";
      nameInput.focus();
      return;
    }
    submitBtn.disabled = true;
    status.className = "params-status muted";
    status.textContent = "Saving…";
    try {
      const payload = existing
        ? { id: existing.id, name, description: descInput.value.trim() }
        : { name, description: descInput.value.trim() };
      const data = await localApi(
        existing ? "/api/projects/update" : "/api/projects",
        payload
      );
      await reloadManifest();
      close();
      if (onSaved) onSaved(data.project);
      else location.hash = `#/projects/${encodeURIComponent(data.project.id)}`;
    } catch (error) {
      status.className = "params-status error";
      status.textContent = error.message;
      submitBtn.disabled = false;
    }
  });
  dialog.showModal();
  nameInput.focus();
}

function openVariantCreateDialog({ project = "", template = "", parameters = null } = {}) {
  const projects = projectList();
  const templates = standaloneTemplates();
  const { dialog, form, status, close } = buildModalShell(
    template ? "Save to project" : "Add part from template"
  );
  if (!projects.length) {
    form.append(
      el("p", { class: "muted" }, "Create a project first before saving template variants."),
      el(
        "div",
        { class: "modal-actions" },
        el("button", { class: "btn", type: "button", onclick: close }, "Cancel"),
        el(
          "button",
          {
            class: "btn primary",
            type: "button",
            onclick: () => {
              close();
              openProjectDialog(null, {
                onSaved: (created) =>
                  openVariantCreateDialog({
                    project: created.id,
                    template,
                    parameters,
                  }),
              });
            },
          },
          "New project"
        )
      )
    );
    dialog.showModal();
    return;
  }

  const projectSelect = el(
    "select",
    {},
    projects.map((p) =>
      el("option", { value: p.id, ...(p.id === project ? { selected: "" } : {}) }, p.name)
    )
  );
  const templateSelect = el(
    "select",
    {},
    templates.map((t) =>
      el(
        "option",
        { value: t.id, ...(t.id === template ? { selected: "" } : {}) },
        `${t.title} (${t.id})`
      )
    )
  );
  const nameInput = el("input", {
    type: "text",
    required: "",
    maxlength: "120",
    placeholder: "e.g. Sony FE 50mm f/1.8",
  });
  const notesInput = el("textarea", {
    rows: "2",
    maxlength: "1000",
    placeholder: "Optional caliper measurements or lens notes.",
  });
  const lockInput = el("input", { type: "checkbox" });
  const paramCount = parameters ? Object.keys(parameters).length : 0;
  const cancelBtn = el("button", { class: "btn", type: "button", onclick: close }, "Cancel");
  const submitBtn = el("button", { class: "btn primary", type: "submit" }, "Create part");

  form.append(
    el("label", { class: "modal-field" }, el("span", {}, "Project"), projectSelect),
    el("label", { class: "modal-field" }, el("span", {}, "Template"), templateSelect),
    el("label", { class: "modal-field" }, el("span", {}, "Part name"), nameInput),
    el("label", { class: "modal-field" }, el("span", {}, "Notes (optional)"), notesInput),
    paramCount
      ? el(
          "p",
          { class: "muted small" },
          `Saves ${plural(paramCount, "edited parameter")} from the current preview.`
        )
      : null,
    el(
      "label",
      { class: "modal-check" },
      lockInput,
      el("span", {}, "Lock dimensions immediately (Fixed)")
    ),
    status,
    el("div", { class: "modal-actions" }, cancelBtn, submitBtn)
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const name = nameInput.value.trim();
    if (!name) {
      status.className = "params-status error";
      status.textContent = "Enter a part name.";
      nameInput.focus();
      return;
    }
    submitBtn.disabled = true;
    status.className = "params-status muted";
    status.textContent = "Creating variant and rendering geometry…";
    try {
      const payload = {
        project: projectSelect.value,
        template: templateSelect.value,
        name,
        notes: notesInput.value.trim(),
        locked: lockInput.checked,
      };
      if (parameters && Object.keys(parameters).length) payload.parameters = parameters;
      const data = await localApi("/api/variants/create", payload);
      await reloadManifest();
      close();
      location.hash = pieceHref(data.variant.id, "model");
    } catch (error) {
      status.className = "params-status error";
      status.textContent = error.message;
      submitBtn.disabled = false;
    }
  });
  dialog.showModal();
  nameInput.focus();
}

function openVariantEditDialog(piece) {
  const { dialog, form, status, close } = buildModalShell("Edit part");
  const nameInput = el("input", {
    type: "text",
    required: "",
    maxlength: "120",
    value: piece.title || "",
  });
  const notesInput = el("textarea", {
    rows: "3",
    maxlength: "1000",
    placeholder: "Optional notes or caliper checks.",
  });
  notesInput.value = piece.notes || "";
  const lockInput = el("input", {
    type: "checkbox",
    ...(piece.locked ? { checked: "" } : {}),
  });
  const cancelBtn = el("button", { class: "btn", type: "button", onclick: close }, "Cancel");
  const submitBtn = el("button", { class: "btn primary", type: "submit" }, "Save changes");

  form.append(
    el("label", { class: "modal-field" }, el("span", {}, "Part name"), nameInput),
    el("label", { class: "modal-field" }, el("span", {}, "Notes (optional)"), notesInput),
    el(
      "label",
      { class: "modal-check" },
      lockInput,
      el("span", {}, "Lock dimensions (Fixed)")
    ),
    status,
    el("div", { class: "modal-actions" }, cancelBtn, submitBtn)
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const name = nameInput.value.trim();
    if (!name) {
      status.className = "params-status error";
      status.textContent = "Enter a part name.";
      nameInput.focus();
      return;
    }
    submitBtn.disabled = true;
    status.className = "params-status muted";
    status.textContent = "Saving…";
    try {
      await localApi("/api/variants/update", {
        piece: piece.id,
        name,
        notes: notesInput.value.trim(),
        locked: lockInput.checked,
      });
      await reloadManifest();
      close();
      route();
    } catch (error) {
      status.className = "params-status error";
      status.textContent = error.message;
      submitBtn.disabled = false;
    }
  });
  dialog.showModal();
  nameInput.focus();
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

function createViewer(canvas, piece) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, stencil: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

  const scene = new THREE.Scene();
  const isDark = () => getTheme() === "dark";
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
    const color = new THREE.Color(entry.block.color || 0xc4cad2).lerp(new THREE.Color(0xf59e0b), 0.5);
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
      const box = new THREE.Box3().setFromObject(group);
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
          ends: shown ? dimension.points.map(viewerToCad) : null,
        },
      })
    );
  }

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

  function disposeRoot(root) {
    root.traverse((object) => object.geometry?.dispose());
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

  function loadBlocks(blocks, { compare = false } = {}) {
    const token = ++loadToken;
    canvas.dispatchEvent(new CustomEvent("blocks-loading"));
    const pending = blocks.map(async (block) => {
      const gltf = await loader.loadAsync(block.glb);
      const root = gltf.scene;
      root.scale.setScalar(1000);
      const loaded = { root, block, meshes: [], materials: [] };
      root.traverse((child) => {
        if (!child.isMesh) return;
        const material = applyBlockStyle(child.material || defaultMaterial(), block);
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
        modelSize = { x: size.x, y: size.z, z: size.y };
        setExplode(explodeFactor);
        if (firstLoad) frameFrom(INITIAL_VIEW);
        firstLoad = false;
        const previous = shownBlocks;
        shownBlocks = blocks;
        const urls = (list) => list.map((block) => block.glb).join();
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
      loadToken += 1;
      cancelAnimationFrame(frame);
      window.removeEventListener("theme-changed", onThemeChange);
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

/* ---------- pages ---------- */

function setActiveNav(name, exact = true) {
  document.querySelectorAll("#nav a").forEach((link) => {
    const active = link.dataset.nav === name;
    link.classList.toggle("active", active);
    if (active && exact) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
}

// Match README status emoji internally, render clean text + dot badges in UI.
const STAGES = [
  ["🔲", "Spec", ""],
  ["🚧", "Modeling", "warn"],
  ["🖨️", "Printed", "ok"],
  ["✅", "In use", "ok"],
];

function stageOf(piece) {
  const found = STAGES.find(([emoji]) => (piece.status || "").includes(emoji));
  return found ? found[0] : "";
}

function stageMeta(piece) {
  const emoji = stageOf(piece);
  if (!emoji) return { label: piece.status || "Unknown", cls: "" };
  const [, label, cls] = STAGES.find(([mark]) => mark === emoji);
  return { label, cls };
}

function printCount(piece) {
  return piece.prints ? piece.prints.rows.length : 0;
}

function fold(text) {
  return String(text ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

function isCalibration(piece) {
  return piece.id.startsWith("calibration-");
}

const catalogFilter = { query: "", scope: "", stage: "", printed: "", kind: "" };

function hasActiveCatalogFilter() {
  return Boolean(
    catalogFilter.query ||
      catalogFilter.scope ||
      catalogFilter.stage ||
      catalogFilter.printed ||
      catalogFilter.kind
  );
}

function activeDropdownCount() {
  return [catalogFilter.stage, catalogFilter.printed, catalogFilter.kind].filter(Boolean).length;
}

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

function makeBadge(label, cls = "", { dot = false, title = "" } = {}) {
  const attrs = { class: `badge${cls ? ` ${cls}` : ""}` };
  if (title) attrs.title = title;
  return el("span", attrs, dot ? el("span", { class: "badge-dot", "aria-hidden": "true" }) : null, label);
}

function pieceCard(piece) {
  const prints = printCount(piece);
  const stage = stageMeta(piece);
  const proj = piece.project ? projectById(piece.project) : null;
  return el(
    "a",
    { class: "card", href: pieceHref(piece.id) },
    el(
      "div",
      { class: "card-media" },
      piece.thumbnail
        ? el("img", { src: piece.thumbnail, alt: `Render of ${piece.title}`, loading: "lazy" })
        : el("span", { class: "card-media-empty" }, "No render")
    ),
    el(
      "div",
      { class: "card-body" },
      el(
        "div",
        { class: "card-head" },
        el("div", { class: "card-id" }, piece.id),
        piece.locked
          ? makeFixedBadge()
          : isCalibration(piece)
            ? makeBadge("Calibration", "calibration")
            : piece.is_variant
              ? makeBadge("Editable", "editable")
              : null
      ),
      el("div", { class: "card-title" }, piece.title),
      piece.notes
        ? el("div", { class: "card-desc" }, piece.notes)
        : piece.description
          ? el("div", { class: "card-desc" }, plainInline(piece.description))
          : null,
      el(
        "div",
        { class: "badges" },
        proj ? makeBadge(proj.name, "project-pill") : null,
        piece.status ? makeBadge(stage.label, stage.cls, { dot: true, title: piece.status }) : null,
        makeBadge(prints ? plural(prints, "print") : "Unprinted", prints ? "printed" : "unprinted"),
        piece.validation === "validated"
          ? makeBadge("Validated", "printed")
          : piece.validation === "changed-since-validated"
            ? makeBadge("Unvalidated edits", "warn")
            : null
      )
    )
  );
}

function buildCalibrationPlateCard() {
  const status = el("p", { class: "params-status muted", role: "status" });
  const result = el("div", { class: "slice-result" });
  const openBtn = el("button", { class: "btn primary", type: "button" }, "Open combined plate in Bambu Studio");
  const sliceBtn = el("button", { class: "btn", type: "button" }, "Slice combined plate");

  async function runPreset(action) {
    openBtn.disabled = true;
    sliceBtn.disabled = true;
    result.replaceChildren();
    status.className = "params-status muted";
    const timer = startElapsedTimer(
      status,
      action === "open"
        ? "Preparing combined plate"
        : "Slicing combined plate (may take about a minute)"
    );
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
        /* non-JSON response handled below */
      }
      if (httpStatus === 404 || httpStatus === 405) {
        throw new Error(
          "Restart scripts/serve_catalog.py to enable /api/plate-preset, or run: " +
            "scripts/plate.py calibration-holes calibration-clearance calibration-walls --name calibration --open"
        );
      }
      if (!response.ok) throw new Error(data?.error || `HTTP ${httpStatus}`);
      if (action === "open") {
        const count = (data.files || []).length;
        status.className = "params-status ok";
        status.textContent =
          `Opened in Bambu Studio (${plural(count, "plate")}). ` +
          "Select printer, filament, and a no-supports profile, then slice.";
      } else {
        let count = 0;
        for (const report of data.reports || []) {
          const applied = Object.entries(report.overrides || {}).map(
            ([k, v]) => `${k}=${Array.isArray(v) ? v.join(",") : v}`
          );
          for (const plate of report.plates || []) {
            count += 1;
            result.append(
              el("h4", {}, `${report.plate} · plate ${plate.index}`),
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
              `Bed type: ${report.bed_type}. Applied overrides: ${applied.length ? applied.join(", ") : "none (base profile)"}.`
            )
          );
        }
        status.className = "params-status ok";
        status.textContent = `Sliced ${plural(count, "plate")}.`;
      }
    } catch (error) {
      status.className = "params-status error";
      status.textContent =
        httpStatus === 404 || httpStatus === 405
          ? error.message
          : action === "slice"
            ? sliceFailure(httpStatus, error.message)
            : `Could not open combined plate: ${error.message}`;
    } finally {
      timer.stop();
      openBtn.disabled = false;
      sliceBtn.disabled = false;
    }
  }

  openBtn.addEventListener("click", () => runPreset("open"));
  sliceBtn.addEventListener("click", () => runPreset("slice"));

  return el(
    "section",
    { class: "calibration-plate-card", hidden: "" },
    el("h2", {}, "Combined calibration plate (Phase 2)"),
    el(
      "p",
      { class: "muted small" },
      "Prints calibration-holes, calibration-clearance, and calibration-walls together in one job without supports. Print calibration-fit separately."
    ),
    el("div", { class: "params-actions" }, openBtn, sliceBtn),
    status,
    result
  );
}

function pageCatalog() {
  setActiveNav("pieces", true);
  document.title = "Catalog — light-cad";
  const total = manifest.pieces.length;
  const grid = el("div", { class: "grid" });
  const summary = el("p", { class: "muted small", role: "status" });
  const clearInlineBtn = el(
    "button",
    {
      class: "btn-link",
      type: "button",
      hidden: "",
      onclick: () => clearFilters(),
    },
    "Clear filters"
  );
  const none = el(
    "div",
    { class: "empty", hidden: "" },
    "No parts match your search and filters. ",
    el("button", { class: "btn", type: "button", onclick: () => clearFilters() }, "Clear filters")
  );

  const search = el("input", {
    type: "search",
    id: "piece-search",
    placeholder: "Search parts, folders, blocks…",
    title: "Press / to focus search",
    value: catalogFilter.query,
    "aria-label": "Search parts",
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
          syncFilterToggle();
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
    select("stage", "Lifecycle stage", [
      ["", "All stages"],
      ...STAGES.map(([emoji, name]) => [
        emoji,
        `${name} (${stageCounts[emoji]})`,
        stageCounts[emoji] === 0 && catalogFilter.stage !== emoji,
      ]),
    ]),
    select("printed", "Print status", [
      ["", "Printed & unprinted"],
      ["yes", "With recorded prints"],
      ["no", "Unprinted only"],
    ]),
    select("kind", "Part type", [
      ["", "Any type"],
      ["assembly", "Assemblies (multi-block)"],
      ["single", "Single block"],
      ["params", "Editable parameters"],
    ]),
  ];

  const filtersExtra = el("div", { class: "filters-extra", id: "catalog-filters-extra" }, ...selects);
  const filtersToggle = el(
    "button",
    {
      class: "btn filters-toggle",
      type: "button",
      "aria-expanded": "false",
      "aria-controls": "catalog-filters-extra",
      onclick: () => {
        const open = filtersExtra.classList.toggle("open");
        filtersToggle.setAttribute("aria-expanded", String(open));
      },
    },
    "Filters"
  );

  function syncFilterToggle() {
    const count = activeDropdownCount();
    filtersToggle.textContent = count ? `Filters (${count})` : "Filters";
  }
  syncFilterToggle();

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
        { class: "subtabs scope-tabs", role: "group", "aria-label": "Category" },
        [
          ["", `All (${total})`],
          ["parts", `Parts (${partsCount})`],
          ["calibration", `Calibration (${calibrationCount})`],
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
    selects.forEach((control) => {
      control.value = "";
    });
    syncFilterToggle();
    syncScope();
    renderGrid();
  }

  function renderGrid() {
    const shown = manifest.pieces.filter((piece) => pieceMatches(piece, catalogFilter));
    grid.replaceChildren(...shown.map(pieceCard));
    none.hidden = shown.length > 0;
    clearInlineBtn.hidden = !hasActiveCatalogFilter();
    summary.textContent =
      shown.length === total
        ? plural(total, "part")
        : `${shown.length} of ${plural(total, "part")}`;
  }

  app.replaceChildren(
    el(
      "div",
      { class: "page-head" },
      el("h1", {}, "Parts"),
      el(
        "div",
        { class: "page-head-actions" },
        el(
          "button",
          { class: "btn", type: "button", onclick: () => openProjectDialog() },
          "New project"
        ),
        el("a", { class: "btn primary", href: "#/new" }, "New part")
      )
    ),
    el(
      "p",
      { class: "lead" },
      "Parametric parts from projects/ with live 3D inspection, critical dimensions, print logs, and CAD exports."
    ),
    total
      ? el(
          "div",
          {},
          el(
            "div",
            { class: "catalog-controls" },
            el("div", { class: "catalog-top-row" }, scopeTabs),
            el("div", { class: "filters" }, search, filtersToggle, filtersExtra)
          ),
          calibrationCard,
          el("div", { class: "catalog-summary-row" }, summary, clearInlineBtn),
          grid,
          none
        )
      : el(
          "div",
          { class: "empty" },
          "No parts yet. Start from the New part form or copy projects/_template/."
        )
  );
  if (total) renderGrid();
}

function pageProjects() {
  setActiveNav("projects", true);
  document.title = "Projects — light-cad";
  const projects = projectList();
  app.replaceChildren(
    el(
      "div",
      { class: "page-head" },
      el("h1", {}, "Projects"),
      el(
        "div",
        { class: "page-head-actions" },
        el(
          "button",
          { class: "btn primary", type: "button", onclick: () => openProjectDialog() },
          "New project"
        )
      )
    ),
    el(
      "p",
      { class: "lead" },
      "Group fixed and editable template variants or custom parts under projects/<project>/project.json."
    ),
    projects.length
      ? el(
          "div",
          { class: "grid" },
          projects.map((proj) => {
            const count = proj.part_count ?? (proj.part_ids || []).length;
            const fixed = proj.fixed_count ?? 0;
            return el(
              "a",
              { class: "card project-card", href: `#/projects/${encodeURIComponent(proj.id)}` },
              el(
                "div",
                { class: "card-body" },
                el(
                  "div",
                  { class: "card-head" },
                  el("div", { class: "card-id" }, proj.id),
                  fixed > 0 ? makeFixedBadge(`${fixed} fixed`) : null
                ),
                el("div", { class: "card-title" }, proj.name),
                proj.description ? el("div", { class: "card-desc" }, proj.description) : null,
                el(
                  "div",
                  { class: "project-card-foot" },
                  el("span", { class: "project-card-cta" }, "Open project →"),
                  el("span", { class: "project-card-count" }, plural(count, "part"))
                )
              )
            );
          })
        )
      : el(
          "div",
          { class: "empty" },
          "No projects yet. Create a project to store fixed lens stands or grouped parts. ",
          el(
            "button",
            { class: "btn primary", type: "button", onclick: () => openProjectDialog() },
            "New project"
          )
        )
  );
}

function pageProjectDetail(slug) {
  setActiveNav("projects", false);
  const project = projectById(slug);
  if (!project) return pageMissing(`Project "${slug}" does not exist.`);

  document.title = `${project.name} — light-cad`;
  const parts = manifest.pieces.filter((piece) => piece.project === project.id);
  const fixedCount = parts.filter((piece) => piece.locked).length;
  const status = el("p", { class: "params-status muted", role: "status" });

  const deleteBtn = el(
    "button",
    {
      class: "btn danger",
      type: "button",
      onclick: async () => {
        const confirmed = await confirmDialog({
          title: `Delete "${project.name}"?`,
          message:
            "Deletes this empty project folder from projects/. Projects containing parts must be emptied first.",
          confirmLabel: "Delete project",
          danger: true,
        });
        if (!confirmed) return;
        deleteBtn.disabled = true;
        try {
          await localApi("/api/projects/delete", { id: project.id });
          await reloadManifest();
          location.hash = "#/projects";
        } catch (error) {
          status.className = "params-status error";
          status.textContent = error.message;
          deleteBtn.disabled = false;
        }
      },
    },
    "Delete project"
  );

  app.replaceChildren(
    el(
      "nav",
      { class: "breadcrumb", "aria-label": "Breadcrumb" },
      el("a", { href: "#/" }, "Parts"),
      el("span", { "aria-hidden": "true" }, "/"),
      el("a", { href: "#/projects" }, "Projects"),
      el("span", { "aria-hidden": "true" }, "/"),
      el("span", {}, project.name)
    ),
    el(
      "div",
      { class: "page-head project-header" },
      el(
        "div",
        { class: "page-title-group" },
        el(
          "div",
          { class: "page-title-row" },
          el("h1", {}, project.name),
          makeBadge(`${plural(parts.length, "part")} · ${fixedCount} fixed`)
        ),
        project.description ? el("p", { class: "lead" }, project.description) : null
      ),
      el(
        "div",
        { class: "project-actions" },
        el(
          "button",
          {
            class: "btn primary",
            type: "button",
            onclick: () => openVariantCreateDialog({ project: project.id }),
          },
          "Add from template"
        ),
        el(
          "button",
          {
            class: "btn",
            type: "button",
            onclick: () => openProjectDialog(project, { onSaved: () => route() }),
          },
          "Edit project"
        ),
        deleteBtn
      )
    ),
    status,
    parts.length
      ? el("div", { class: "grid" }, parts.map(pieceCard))
      : el(
          "div",
          { class: "empty" },
          "No parts in this project yet. Add a fixed or editable part from any standalone template."
        )
  );
}

const PIECE_TABS = [
  ["model", "3D Model"],
  ["print", "Print"],
  ["spec", "Spec"],
  ["renders", "Renders"],
  ["references", "References"],
  ["illustrations", "Illustrations"],
];

let piecePage = null;
let pieceQuery = "";

function pagePiece(id, tab = "model", sub = "", query = "") {
  setActiveNav("pieces", false);
  const piece = manifest.pieces.find((entry) => entry.id === id);
  if (!piece) return pageMissing(`Part "${id}" does not exist.`);

  document.title = `${piece.title} — light-cad`;
  const illustrations = manifest.illustrations.filter((illo) => illo.piece === piece.id);
  const references = piece.references || [];
  const printsTotal = printCount(piece);

  function tabVisible(key) {
    if (key === "illustrations") return illustrations.length > 0;
    if (key === "references") return references.length > 0;
    return true;
  }

  function tabCount(key) {
    if (key === "print" && printsTotal > 0) return printsTotal;
    if (key === "illustrations") return illustrations.length;
    if (key === "references") return references.length;
    return null;
  }

  const canvas = el("canvas", {
    id: "viewer-canvas",
    role: "img",
    "aria-label": `Interactive 3D model viewport for ${piece.title}`,
  });
  const loading = el("div", { class: "viewer-loading", role: "status" }, "Loading 3D model…");
  const status = el(
    "p",
    { class: "viewer-status", role: "status", "aria-live": "polite" },
    "Loading model…"
  );
  const blockControls = el("div", {});
  const stage = el("div", { class: "viewer-stage" }, canvas, loading);
  const viewerPanel = el("div", { class: "viewer-panel" }, stage, blockControls, status);
  const readmeBase = piece.readme ? piece.readme.split("/").slice(0, -1).join("/") : "";
  const dimensions = buildDimensions(piece);
  const params = buildParams(piece);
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
        buildValidationPanel(piece, params).node,
        buildFeatherPanel(piece, params).node,
        versions.node
      ),
      el(
        "div",
        { class: "side-panel" },
        buildMetaTable(piece),
        el("h2", {}, "Critical dimensions"),
        dimensions.node,
        el("h2", {}, "Downloads"),
        downloads.node
      )
    )
  );

  const stageEmoji = stageOf(piece);
  const printMismatch =
    printsTotal > 0 && (stageEmoji === "🔲" || stageEmoji === "🚧")
      ? el(
          "p",
          { class: "banner warn" },
          `Status mismatch: the print log lists ${plural(printsTotal, "print")}, while the README status still reads "${stageMeta(piece).label}".`
        )
      : null;

  const printPane = el(
    "div",
    {},
    printMismatch,
    buildPrintPanel(piece, params),
    el("h2", {}, "Print log"),
    buildPrints(piece, readmeBase)
  );

  const readme = el("div", { class: "md" }, el("p", { class: "muted" }, "Loading README…"));
  const illoPane = buildIllustrations(piece, illustrations);
  const panes = {
    model: modelPane,
    print: printPane,
    spec: readme,
    renders: buildRenders(piece),
    references: buildReferences(piece),
    illustrations: illoPane,
  };

  const tabs = el(
    "nav",
    { class: "tabs", "aria-label": "Part sections" },
    PIECE_TABS.filter(([key]) => tabVisible(key)).map(([key, label]) => {
      const count = tabCount(key);
      return el(
        "a",
        { href: pieceHref(piece.id, key), "data-tab": key },
        label,
        count === null ? null : el("span", { class: "count" }, String(count))
      );
    })
  );

  let activeTab = "model";

  function show(wanted, wantedSub) {
    const key = panes[wanted] && tabVisible(wanted) ? wanted : "model";
    activeTab = key;
    tabs.querySelectorAll("a").forEach((link) => {
      const isCurrent = link.dataset.tab === key;
      link.classList.toggle("active", isCurrent);
      if (isCurrent) {
        link.setAttribute("aria-current", "page");
        tabs.scrollLeft = link.offsetLeft - tabs.offsetLeft - (tabs.clientWidth - link.offsetWidth) / 2;
      } else {
        link.removeAttribute("aria-current");
      }
    });
    for (const [name, pane] of Object.entries(panes)) pane.hidden = name !== key;
    if (key === "illustrations") illoPane.select(wantedSub);
  }

  let viewer = null;
  piecePage = {
    id: piece.id,
    show,
    fill: (value) => params.fill(value),
    getTab: () => activeTab,
    setView: (name) => viewer?.setView(name),
    fitView: () => viewer?.fitView(),
    clearDimension: () => dimensions.clear(),
  };

  const lead = piece.description ? el("p", { class: "lead" }) : null;
  if (lead) renderInline(piece.description, lead, `projects/${piece.template || piece.id}`);
  const proj = piece.project ? projectById(piece.project) : null;
  const actionStatus = el("p", { class: "params-status muted", role: "status" });

  const headerActions = [];
  if (piece.is_variant) {
    headerActions.push(
      el(
        "button",
        { class: "btn", type: "button", onclick: () => openVariantEditDialog(piece) },
        "Edit"
      ),
      el(
        "button",
        {
          class: "btn",
          type: "button",
          onclick: async () => {
            actionStatus.className = "params-status muted";
            actionStatus.textContent = "Duplicating as editable…";
            try {
              const data = await localApi("/api/variants/duplicate", { piece: piece.id });
              await reloadManifest();
              location.hash = pieceHref(data.variant.id, "model");
            } catch (error) {
              actionStatus.className = "params-status error";
              actionStatus.textContent = error.message;
            }
          },
        },
        "Duplicate"
      ),
      el(
        "button",
        {
          class: "btn danger",
          type: "button",
          onclick: async () => {
            const confirmed = await confirmDialog({
              title: `Delete variant "${piece.title}"?`,
              message: `Removes projects/${piece.id}/ (variant.json only; the template script is untouched).`,
              confirmLabel: "Delete variant",
              danger: true,
            });
            if (!confirmed) return;
            try {
              await localApi("/api/variants/delete", { piece: piece.id });
              await reloadManifest();
              location.hash = proj ? `#/projects/${encodeURIComponent(proj.id)}` : "#/projects";
            } catch (error) {
              actionStatus.className = "params-status error";
              actionStatus.textContent = error.message;
            }
          },
        },
        "Delete variant"
      )
    );
  } else {
    headerActions.push(
      el(
        "button",
        {
          class: "btn",
          type: "button",
          onclick: () =>
            openVariantCreateDialog({
              template: piece.id,
              parameters: params.values() || {},
            }),
        },
        "Save to project…"
      ),
      buildTrashButton(piece)
    );
  }

  const crumb = proj
    ? el(
        "nav",
        { class: "breadcrumb", "aria-label": "Breadcrumb" },
        el("a", { href: "#/" }, "Parts"),
        el("span", { "aria-hidden": "true" }, "/"),
        el("a", { href: `#/projects/${encodeURIComponent(proj.id)}` }, proj.name),
        el("span", { "aria-hidden": "true" }, "/"),
        el("span", {}, piece.title)
      )
    : el("a", { class: "back", href: "#/" }, "← All parts");

  app.replaceChildren(
    ...[
      crumb,
      el(
        "div",
        { class: "page-head" },
        el(
          "div",
          { class: "page-title-group" },
          el(
            "div",
            { class: "page-title-row" },
            el("h1", {}, piece.title),
            piece.locked
              ? makeFixedBadge()
              : piece.is_variant
                ? makeBadge("Editable", "editable")
                : null,
            proj
              ? el(
                  "a",
                  {
                    class: "badge project-pill",
                    href: `#/projects/${encodeURIComponent(proj.id)}`,
                  },
                  proj.name
                )
              : null
          ),
          piece.notes ? el("p", { class: "part-notes" }, piece.notes) : null
        ),
        el("div", { class: "page-head-actions" }, ...headerActions)
      ),
      actionStatus,
      lead,
      tabs,
      ...Object.values(panes),
    ].filter(Boolean)
  );
  show(tab, sub);
  dimensions.update(piece.dimensions);

  try {
    viewer = createViewer(canvas, piece);
  } catch (error) {
    status.textContent = `Could not initialize WebGL: ${error.message}`;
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
        "aria-label": "Explode distance",
        oninput: (event) => viewer.setExplode(event.target.value / 100),
        onchange: () => viewer.fitView(),
      });
      blockControls.append(el("label", {}, "Explode", slider));
    }
    blockControls.before(buildViewControls(viewer, canvas));
    canvas.addEventListener("blocks-loading", () => {
      loading.hidden = false;
    });
    canvas.addEventListener("blocks-ready", () => {
      loading.hidden = true;
      const size = viewer.getSize();
      const mm = [size.x, size.y, size.z].map((value) => fmtNumber(value.toFixed(1))).join(" × ");
      status.textContent = `${plural(piece.blocks.length, "block")} · ${mm} mm (X × Y × Z) · Drag to orbit, keys 1–4 views, R reset`;
    });
    canvas.addEventListener("blocks-error", (event) => {
      loading.hidden = true;
      status.textContent = `Could not load GLB: ${event.detail}. Run scripts/build_catalog.py.`;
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
      .catch(() => readme.replaceChildren(el("p", { class: "muted" }, "Could not load README.")));
  } else {
    readme.replaceChildren(el("p", { class: "muted" }, "This part has no specification README."));
  }
}

function buildViewControls(viewer, canvas) {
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

function buildMetaTable(piece) {
  const proj = piece.project ? projectById(piece.project) : null;
  const rows = [["Folder", el("code", {}, `projects/${piece.id}`)]];
  if (proj) {
    rows.push([
      "Project",
      el("a", { href: `#/projects/${encodeURIComponent(proj.id)}` }, proj.name),
    ]);
  }
  if (piece.template) {
    rows.push(["Template", el("a", { href: pieceHref(piece.template) }, piece.template)]);
  }
  if (piece.is_variant || piece.locked) {
    rows.push(["State", piece.locked ? makeFixedBadge() : makeBadge("Editable", "editable")]);
  }
  rows.push(
    ["Script", piece.script ? el("code", {}, piece.script) : "—"],
    ["Blocks", piece.blocks.map((block) => block.name).join(", ")],
    ["Status", piece.status || "—"]
  );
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
    : el("p", { class: "muted" }, "No STL/STEP exports yet. Run the part script to generate them.");
  node.append(custom, fixed);
  return {
    node,
    setCustom(path) {
      custom.replaceChildren();
      custom.hidden = !path;
      if (!path) return;
      custom.append(
        el(
          "a",
          { href: path, download: `${piece.id}-custom.stl` },
          el("span", {}, "STL with edited parameters"),
          el("span", { class: "size" }, ".stl")
        )
      );
    },
  };
}

function buildStudio(piece, params) {
  const status = el("p", { class: "params-status muted", role: "status" });
  const button = el("button", { class: "btn primary", type: "button" }, "Open in Bambu Studio");
  const hint = el("p", { class: "muted small print-action-notes" });

  function syncHint(count) {
    hint.textContent = count
      ? `Sends ${plural(count, "edited parameter")} to Bambu Studio.`
      : "Uses current script defaults in Bambu Studio.";
  }
  syncHint(params.changedCount ? params.changedCount() : 0);
  if (params.onChange) params.onChange(syncHint);

  button.addEventListener("click", async () => {
    const changed = params.values();
    if (changed === null) return;
    button.disabled = true;
    status.className = "params-status muted";
    const timer = startElapsedTimer(status, "Preparing A1 build plate");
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
        /* non-JSON response handled below */
      }
      if (!response.ok) {
        throw new Error(
          data?.error ||
            `${response.status}: this server cannot launch Bambu Studio; start the catalog with scripts/serve_catalog.py`
        );
      }
      const count = data.files.length;
      const custom = Object.keys(changed).length ? " with edited parameters" : "";
      status.className = "params-status ok";
      status.textContent =
        `Opened in Bambu Studio${custom}: ${plural(count, "plate")}. ` +
        "Select printer, filament, and process settings, then slice.";
    } catch (error) {
      status.className = "params-status error";
      status.textContent = `Could not open Bambu Studio: ${error.message}`;
    } finally {
      timer.stop();
      button.disabled = false;
    }
  });
  return { button, hint, status };
}

function cell(tag, text, cls) {
  return el(tag, cls ? { class: cls } : {}, text === null || text === undefined ? "—" : String(text));
}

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

function buildPrintFacts(facts) {
  const node = el("div", {});
  if (!facts || facts.error) {
    node.append(
      el(
        "p",
        { class: "muted small" },
        `Could not compute print geometry${facts?.error ? `: ${facts.error}` : "."}`
      )
    );
    return node;
  }
  const blocks = facts.blocks.map((b) => {
    const rows = [
      ["Size (mm)", b.size_mm.map(fmtNumber).join(" × ")],
      ["Bed contact", `${Math.round(b.first_layer_ratio * 100)}%`],
      [
        "Overhangs >45° / >60° / >80° (mm²)",
        ["over_45", "over_60", "over_80"].map((key) => Math.round(b.overhang_mm2[key])).join(" / "),
      ],
      ["Smallest hole (mm)", b.smallest_hole_mm === null ? "—" : fmtNumber(b.smallest_hole_mm)],
      ["Min sampled wall (mm)", b.min_wall_sampled_mm === null ? "—" : fmtNumber(b.min_wall_sampled_mm)],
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
    node.append(el("ul", { class: "print-warnings small" }, warnings.map((w) => el("li", {}, w))));
  } else {
    node.append(el("p", { class: "muted small" }, "No geometry warnings."));
  }
  return node;
}

function buildPrintSettings(settings) {
  if (!settings) {
    return el(
      "p",
      { class: "muted small" },
      "No custom overrides: slicing uses the base profile. Add overrides with the print-setup skill."
    );
  }
  if (settings.error) {
    return el("p", { class: "params-status error" }, `Invalid print.json: ${settings.error}`);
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
    compactTable(["Setting", "Value", "Note"], rows),
    who ? el("p", { class: "muted small" }, `Proposed: ${who}`) : null
  );
}

function buildPrintIssues(issues) {
  if (!issues || !issues.rows.length) {
    return el(
      "p",
      { class: "muted small" },
      "No issues recorded. Log failed prints with the print-issue skill."
    );
  }
  return compactTable(
    issues.columns,
    issues.rows.map((row) => issues.columns.map((_, i) => PLAIN(row[i])))
  );
}

function plateSummary(plate) {
  const time =
    plate.seconds === null || plate.seconds === undefined
      ? "?"
      : `${Math.floor(plate.seconds / 3600)} h ${String(Math.floor(plate.seconds / 60) % 60).padStart(2, "0")} min`;
  return [
    ["Time", time],
    ["Filament", plate.grams === null || plate.grams === undefined ? "?" : `${fmtNumber(plate.grams)} g`],
    ["Length", plate.metres === null || plate.metres === undefined ? "?" : `${fmtNumber(plate.metres)} m`],
    ["Supports", plate.supports ? "yes" : "no"],
    ["Outside bed", plate.outside ? "YES: check placement" : "no"],
  ];
}

function sliceFailure(status, detail) {
  if (status === 0) {
    return "Could not reach the local server. Confirm scripts/serve_catalog.py is running and try again.";
  }
  if (status === 404 || status === 405 || status === 501) {
    return "This server does not support slicing. Launch the catalog with scripts/serve_catalog.py.";
  }
  if (status === 429) return "Another operation is running. Wait for it to finish, then click Slice again.";
  if (status === 504) {
    return "Slicing timed out. Retry, or open in Bambu Studio to slice directly.";
  }
  if (/defaults only|solo se lamina/i.test(detail)) {
    return "Slice runs on script defaults only. Click Reset defaults in Design parameters first.";
  }
  if (status >= 400 && status < 500 && status !== 422) {
    return "The server rejected the request. Reload the page and try again.";
  }
  return "Bambu Studio could not slice this part. Retry, or use Open in Bambu Studio instead.";
}

function buildSlice(piece, params) {
  const status = el("p", { class: "params-status muted", role: "status" });
  const detail = el("div", {});
  const result = el("div", { class: "slice-result" });
  const button = el("button", { class: "btn", type: "button" }, "Slice");
  const hint = el("p", { class: "muted small print-action-notes" });
  let running = false;

  function syncEdited(count) {
    const edited = count > 0;
    button.disabled = running || edited;
    hint.textContent = edited
      ? "Slice uses script defaults only. Reset parameters on the 3D Model tab to estimate."
      : "Runs Bambu Studio headless for time, filament, and warnings.";
  }
  syncEdited(params?.changedCount ? params.changedCount() : 0);
  if (params?.onChange) params.onChange(syncEdited);

  button.addEventListener("click", async () => {
    running = true;
    button.disabled = true;
    result.replaceChildren();
    detail.replaceChildren();
    status.className = "params-status muted";
    const timer = startElapsedTimer(status, "Slicing (may take about a minute)");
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
        /* non-JSON response handled below */
      }
      if (!response.ok) throw new Error(data?.error || `HTTP ${response.status}`);
      let count = 0;
      for (const report of data.reports) {
        const applied = Object.entries(report.overrides || {}).map(
          ([k, v]) => `${k}=${Array.isArray(v) ? v.join(",") : v}`
        );
        for (const plate of report.plates) {
          count += 1;
          result.append(
            el("h4", {}, `${report.plate} · plate ${plate.index}`),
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
            `Bed type: ${report.bed_type}. Applied overrides: ${applied.length ? applied.join(", ") : "none (base profile)"}.`
          )
        );
      }
      status.className = "params-status ok";
      status.textContent = `Sliced ${plural(count, "plate")}.`;
    } catch (error) {
      status.className = "params-status error";
      status.textContent = sliceFailure(httpStatus, error.message);
      detail.append(
        el(
          "details",
          { class: "error-detail" },
          el("summary", {}, "Technical detail"),
          el("pre", {}, httpStatus ? `HTTP ${httpStatus}: ${error.message}` : error.message)
        )
      );
    } finally {
      timer.stop();
      running = false;
      syncEdited(params?.changedCount ? params.changedCount() : 0);
    }
  });
  return { button, hint, status, detail, result };
}

/**
 * Optional Strength panel embedding external FEAther lazily on first open.
 * Never loaded automatically; excluded from validation checklists.
 */
function buildFeatherPanel(piece, params) {
  const FEATHER_URL = "https://sphamba.github.io/feather/";
  const summary = el("p", { class: "muted small" });
  const status = el("p", { class: "params-status muted", role: "status" });
  const frameBox = el("div", { class: "feather-frame-box" });
  const downloadBtn = el(
    "button",
    { class: "btn primary", type: "button" },
    "Download STL for FEAther"
  );
  let frameLoaded = false;

  function refreshSummary() {
    const values = params.values();
    const edited = values ? Object.entries(values) : [];
    summary.textContent =
      `Part: ${piece.id}` +
      (edited.length
        ? ` · edited parameters: ${edited.map(([k, v]) => `${k}=${v}`).join(", ")}`
        : " · script defaults") +
      ". The STL filename includes a fingerprint for this exact build.";
  }

  downloadBtn.addEventListener("click", async () => {
    const values = params.values();
    if (values === null) {
      status.textContent = "Invalid parameters.";
      status.className = "params-status error";
      return;
    }
    downloadBtn.disabled = true;
    status.className = "params-status muted";
    status.textContent = "Generating STL…";
    try {
      const response = await fetch("/api/feather/stl", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ piece: piece.id, params: values }),
      });
      if (!response.ok) {
        let message = `${response.status}: requires launching the catalog with scripts/serve_catalog.py`;
        try {
          message = (await response.json()).error || message;
        } catch {
          /* non-JSON response */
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
        `STL downloaded: ${filename}` +
        (fingerprint ? ` (fingerprint ${fingerprint.slice(0, 12)}…)` : "") +
        ". Drag it into FEAther.";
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
    el("summary", {}, "Strength (FEAther, optional)"),
    el(
      "p",
      { class: "muted small" },
      "Client-side strength estimate via external FEAther. " +
        "Loads only when expanded and is not required to validate or print."
    ),
    summary,
    el(
      "ol",
      { class: "feather-steps muted small" },
      el("li", {}, "Download the STL for this build and drop it into FEAther."),
      el("li", {}, "Choose material, print orientation, walls, and infill."),
      el("li", {}, "Set supports and loads, run the study, and inspect the safety factor.")
    ),
    el("div", { class: "versions-save" }, downloadBtn),
    status,
    frameBox,
    el(
      "p",
      { class: "muted small" },
      "If the embed fails to load (offline or blocked), ",
      el(
        "a",
        { href: FEATHER_URL, target: "_blank", rel: "noopener noreferrer" },
        "open FEAther in a new tab"
      ),
      ". Results are indicative only, not certified: FDM parts are anisotropic (weaker between layers). ",
      el(
        "a",
        {
          href: "https://sphamba.github.io/feather/validation_report",
          target: "_blank",
          rel: "noopener noreferrer",
        },
        "FEAther validation report"
      ),
      "."
    )
  );

  node.addEventListener("toggle", () => {
    if (!node.open) return;
    refreshSummary();
    if (!frameLoaded) {
      frameLoaded = true;
      frameBox.append(
        el("iframe", {
          class: "feather-frame",
          src: FEATHER_URL,
          title: "FEAther browser finite-element analysis",
          loading: "lazy",
          referrerpolicy: "no-referrer",
        })
      );
    }
  });
  return { node };
}

function buildValidationPanel(piece, params) {
  const STATE_LABELS = {
    validated: ["Validated", "printed"],
    "changed-since-validated": ["Unvalidated edits", "warn"],
    "never-validated": ["Unvalidated", "unprinted"],
  };
  const CHECK_LABELS = { pass: "Pass", warn: "Warn", fail: "Fail", unavailable: "N/A" };
  const badge = el("span", { class: "badge unprinted" }, "…");
  const body = el("div", {}, el("p", { class: "muted small" }, "Checking validation status…"));
  const noteInput = el("input", {
    type: "text",
    maxlength: "240",
    placeholder: "Validation note (e.g. fit verified with calipers)",
    "aria-label": "Validation note",
  });
  const validateBtn = el("button", { class: "btn primary", type: "button" }, "Validate version");
  const refreshBtn = el("button", { class: "btn", type: "button" }, "Check changes");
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
      /* non-JSON response */
    }
    if (!response.ok) {
      const error = new Error(
        data?.error ||
          `${response.status}: requires launching the catalog with scripts/serve_catalog.py`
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
          `Last validated: ${when}` +
            (report.validated.note ? ` · ${report.validated.note}` : "") +
            (report.validated.override ? " (accepted with override)" : "")
        )
      );
    }
    const diff = report.diff;
    if (diff) {
      const chips = [];
      for (const chg of diff.params || []) {
        chips.push(
          el(
            "span",
            { class: "version-chip" },
            el("code", {}, chg.name),
            `: ${chg.before ?? "—"} → ${chg.after ?? "—"}`
          )
        );
      }
      for (const chg of diff.measures || []) {
        chips.push(
          el(
            "span",
            { class: "version-chip" },
            `${chg.label}: ${chg.before ?? "—"} → ${chg.after ?? "—"} mm`
          )
        );
      }
      if (diff.code?.files?.length) {
        chips.push(el("span", { class: "version-chip" }, `code: ${diff.code.files.join(", ")}`));
      }
      if (diff.inspect?.volume_delta_mm3) {
        chips.push(
          el(
            "span",
            { class: "version-chip" },
            `volume ${diff.inspect.volume_delta_mm3 > 0 ? "+" : ""}${diff.inspect.volume_delta_mm3} mm³`
          )
        );
      }
      parts.push(
        chips.length
          ? el("div", { class: "version-chips" }, chips)
          : el("p", { class: "muted small" }, "No changes since last validated version.")
      );
      if (diff.code?.diff) {
        parts.push(
          el("details", {}, el("summary", {}, "Code diff"), el("pre", {}, el("code", {}, diff.code.diff)))
        );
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
            `[${CHECK_LABELS[item.status] || "?"}] ${item.label}` +
              (item.blocking ? "" : " (advisory)") +
              (item.detail ? ` · ${item.detail}` : "")
          )
        )
      )
    );
    body.replaceChildren(...parts);
    validateBtn.disabled = report.state === "validated";
    validateBtn.textContent = report.state === "validated" ? "Validated" : "Validate version";
  }

  async function refresh() {
    const values = params.values();
    if (values === null) return setStatus("Invalid parameters.", "error");
    refreshBtn.disabled = true;
    setStatus("Building and inspecting part…");
    try {
      render(await api("/api/validation", { piece: piece.id, params: values }));
      setStatus("");
    } catch (error) {
      body.replaceChildren(
        el(
          "p",
          { class: "muted small" },
          "Validation checks are available when served with scripts/serve_catalog.py."
        )
      );
      setStatus(error.message, "error");
    } finally {
      refreshBtn.disabled = false;
    }
  }

  refreshBtn.addEventListener("click", refresh);
  validateBtn.addEventListener("click", async () => {
    const values = params.values();
    if (values === null) return setStatus("Invalid parameters.", "error");
    let override = false;
    if (lastReport?.requires_override) {
      override = await confirmDialog({
        title: "Override blocking checks?",
        message:
          "One or more blocking checks failed. Validate this version anyway?\n\nThe override will be recorded in the validation log.",
        confirmLabel: "Validate with override",
        danger: true,
      });
      if (!override) return;
    }
    validateBtn.disabled = true;
    setStatus("Validating…");
    try {
      const report = await api("/api/validation/validate", {
        piece: piece.id,
        params: values,
        note: noteInput.value.trim(),
        override,
      });
      noteInput.value = "";
      render(report);
      setStatus("Version validated and pinned.", "ok");
    } catch (error) {
      if (error.report) render(error.report);
      setStatus(error.message, "error");
      validateBtn.disabled = false;
    }
  });

  const node = el(
    "details",
    { class: "params-card versions-card" },
    el("summary", {}, "Review ", badge),
    el(
      "p",
      { class: "muted small" },
      "Compares this build against the last validated version (parameters, code, critical dimensions, and mesh inspection)."
    ),
    body,
    el("div", { class: "versions-save" }, noteInput, validateBtn, refreshBtn),
    status
  );
  let loaded = false;
  node.addEventListener("toggle", () => {
    if (node.open && !loaded) {
      loaded = true;
      refresh();
    }
  });
  return { node };
}

function buildVersionsPanel(piece) {
  const SOURCE_LABELS = {
    manual: "manual",
    export: "export",
    slice: "slice",
    catalog: "catalog",
    "pre-restore": "backup",
    validated: "validated",
  };

  let viewerHooks = null;
  let activeCompareLabel = "";
  const previewCache = new Map();

  const countBadge = el("span", { class: "count" }, String(piece.versions_count || 0));
  const noteInput = el("input", {
    type: "text",
    maxlength: "240",
    placeholder: "Version note (e.g. v2 printed, tight fit)",
    "aria-label": "Version note",
  });
  const pinInput = el("input", { type: "checkbox" });
  const saveButton = el("button", { class: "btn primary", type: "submit" }, "Save version");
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
    "Clear overlay"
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
    el("p", { class: "muted small" }, "Loading versions…")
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
      /* non-JSON response */
    }
    if (!response.ok) {
      throw new Error(
        data?.error ||
          `${response.status}: requires launching the catalog with scripts/serve_catalog.py`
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
          "No snapshots saved yet. Snapshots are created automatically when exporting, slicing, or rebuilding the catalog."
        )
      );
      return;
    }

    const items = versions.map((ver) => {
      const label = `v${ver.rev}`;
      const badges = [
        el("strong", {}, label),
        el("span", { class: "muted small" }, formatVersionDate(ver.created_at)),
        makeBadge(SOURCE_LABELS[ver.source] || ver.source),
      ];
      if (ver.is_current) badges.push(makeBadge("Current", "printed"));
      if (ver.pinned) badges.push(makeBadge("Pinned", "calibration"));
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
            setStatus(`Building ${label} for 3D overlay…`);
            try {
              const data = await loadPreview(ver.id);
              activeCompareLabel = label;
              await viewerHooks.loadGhost(data.blocks, label);
              compareLabel.textContent = `Overlaying ${label} in translucent amber`;
              compareBanner.hidden = false;
              viewerHooks.scrollViewer();
              setStatus(`Showing ${label} over the current model.`, "ok");
            } catch (error) {
              setStatus(error.message, "error");
            } finally {
              compareBtn.disabled = false;
            }
          },
        },
        "Compare 3D"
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
            setStatus(`Preparing STL and STEP for ${label}…`);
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
              setStatus(`Downloads ready for ${label}.`, "ok");
            } catch (error) {
              setStatus(error.message, "error");
            } finally {
              downloadBtn.disabled = false;
            }
          },
        },
        "Download"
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
            setStatus(`Computing diff for ${label} against current build…`);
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
                        `: ${before} → ${after}${unit} (current)`
                      );
                    })
                  )
                );
              }
              const fileEntries = Object.entries(diff.files || {});
              if (fileEntries.length) {
                for (const [fname, patch] of fileEntries) {
                  parts.push(el("p", { class: "small muted" }, fname), el("pre", {}, el("code", {}, patch)));
                }
              } else {
                parts.push(el("p", { class: "small muted" }, "No code differences from current version."));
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
              setStatus(ver.pinned ? `Unpinned ${label}.` : `Pinned ${label}.`, "ok");
            } catch (error) {
              setStatus(error.message, "error");
              pinBtn.disabled = false;
            }
          },
        },
        ver.pinned ? "Unpin" : "Pin"
      );

      const actions = [compareBtn, downloadBtn, diffBtn, pinBtn];
      if (!ver.is_current) {
        const restoreBtn = el(
          "button",
          {
            class: "btn",
            type: "button",
            onclick: async () => {
              const confirmed = await confirmDialog({
                title: `Restore ${label}?`,
                message:
                  `Restores ${label} (${formatVersionDate(ver.created_at)}) into projects/${piece.id}/.\n\n` +
                  "An automatic backup of your current state is saved first.",
                confirmLabel: `Restore ${label}`,
              });
              if (!confirmed) return;
              restoreBtn.disabled = true;
              setStatus(`Restoring ${label} and rebuilding catalog…`);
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
          "Restore"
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
          "Interactive version history is available when served with scripts/serve_catalog.py."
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
        setStatus("Saving version…");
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
          if (ver.created) setStatus(`Saved version v${ver.rev}.`, "ok");
          else if (ver.updated) setStatus(`Updated note/pin on v${ver.rev}.`, "ok");
          else setStatus(`Model matches v${ver.rev}; no new changes.`);
        } catch (error) {
          setStatus(error.message, "error");
        } finally {
          saveButton.disabled = false;
        }
      },
    },
    noteInput,
    el("label", { class: "versions-pin" }, pinInput, "Pin"),
    saveButton
  );

  const node = el(
    "details",
    { class: "params-card versions-card" },
    el("summary", {}, "Versions ", countBadge),
    el(
      "p",
      { class: "muted small" },
      "Local snapshots for this part (last 10 unpinned plus all pinned)."
    ),
    saveForm,
    compareBanner,
    status,
    listNode
  );

  let loaded = false;
  node.addEventListener("toggle", () => {
    if (node.open && !loaded) {
      loaded = true;
      refresh();
    }
  });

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

function buildPrintPanel(piece, params) {
  const print = piece.print || {};
  const studio = buildStudio(piece, params);
  const slice = buildSlice(piece, params);
  return el(
    "section",
    { class: "print-panel" },
    el("h2", {}, "Print preparation"),
    el(
      "p",
      { class: "muted small" },
      "Open in Bambu Studio places each block in its print orientation on the A1 bed so you can choose filament and slice. Slice calculates headless time, filament, and warnings for script defaults."
    ),
    el(
      "div",
      { class: "print-actions-card" },
      el("div", { class: "print-action-buttons" }, studio.button, slice.button),
      studio.hint,
      slice.hint,
      studio.status,
      slice.status,
      slice.detail,
      slice.result
    ),
    el("h3", {}, "Print geometry"),
    buildPrintFacts(print.facts),
    el("h3", {}, "Slicer overrides"),
    buildPrintSettings(print.settings),
    el("h3", {}, "Known print issues"),
    buildPrintIssues(print.issues)
  );
}

const PLAIN = (text) => String(text ?? "").replace(/[*`]/g, "").trim();

const DIM_VERDICTS = {
  ok: ["✓", "within tolerance"],
  off: ["✗", "out of tolerance"],
  info: ["≈", "measured without a numeric tolerance"],
};

function buildDimensions(piece) {
  const node = el("div", { class: "dims" });
  const note = el("p", { class: "dim-note small", role: "status" });
  let viewer = null;
  let selected = null;
  let current = [];

  const locatable = (row) => row.modelled !== null && Array.isArray(row.ends);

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
        el("div", { class: "empty" }, "This part's README has no critical dimensions table.")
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
        el("tr", {}, ["Measure", "Spec", "Model", "Δ"].map((name) => el("th", {}, name)))
      ),
      el(
        "tbody",
        {},
        rows.map((row) => {
          const verdict = DIM_VERDICTS[row.status];
          const modelled = el("td", {
            class: `num nowrap ${row.status || "none"}`,
            "data-label": "Model",
          });
          if (row.modelled === null) {
            modelled.append("—");
            modelled.title = "Specified only (not measured on solid)";
          } else {
            modelled.append(fmtNumber(row.modelled));
            if (verdict) {
              modelled.append(
                ` ${verdict[0]}`,
                el("span", { class: "sr-only" }, ` ${verdict[1]}`)
              );
              modelled.title = verdict[1];
            }
          }
          const name = locatable(row)
            ? el(
                "td",
                { title: PLAIN(row.note), "data-label": "Measure" },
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
                  "data-label": "Measure",
                  title: [
                    PLAIN(row.note),
                    row.modelled === null
                      ? "Not measured on the solid"
                      : "Derived from multiple features rather than one pair of points",
                  ]
                    .filter(Boolean)
                    .join(" · "),
                },
                PLAIN(row.label)
              );
          return el(
            "tr",
            { class: row.status === "off" ? "off" : "" },
            name,
            el(
              "td",
              { class: "num", "data-label": "Spec" },
              PLAIN(row.value) || "—",
              PLAIN(row.tolerance) ? el("span", { class: "tol" }, PLAIN(row.tolerance)) : null
            ),
            modelled,
            el(
              "td",
              { class: "num nowrap", "data-label": "Δ" },
              row.delta === null ? "—" : `${row.delta > 0 ? "+" : ""}${fmtNumber(row.delta)}`
            )
          );
        })
      )
    );
    node.replaceChildren(
      ...[
        custom
          ? el("p", { class: "banner" }, "Measured against your edited parameters; spec values stay fixed.")
          : null,
        located
          ? el(
              "p",
              { class: "muted small" },
              el("span", { class: "dim-glyph", "aria-hidden": "true" }, "⟷"),
              ` Click a measure to highlight it on the 3D model (${located} of ${rows.length}). Press Esc to clear.`
            )
          : null,
        note,
        el("div", { class: "table-wrap" }, table),
        el(
          "p",
          { class: "muted small" },
          `${measured} of ${rows.length} measures verified on the solid (light_cad/measure.py); verify printed parts with calipers.`
        ),
        dimensions.error
          ? el("p", { class: "banner warn" }, `Measurement error: ${dimensions.error}`)
          : null,
      ].filter(Boolean)
    );
    const lost = selected && !locatable(rows.find((row) => row.label === selected) || {});
    const lostLabel = selected;
    select(lost ? null : selected);
    if (lost) {
      note.textContent = `Dimension "${lostLabel}" can no longer be highlighted with these parameters.`;
      note.className = "dim-note small warn";
    }
  }

  return {
    node,
    update,
    clear() {
      if (selected !== null) select(null);
    },
    bind(value, canvas) {
      viewer = value;
      canvas.addEventListener("dimension-changed", (event) => {
        const { label, text, shown, exploded } = event.detail;
        note.className = "dim-note small";
        if (exploded) {
          note.textContent = `Dimension "${label}" is hidden while blocks are exploded. Reset Explode to view it.`;
          note.classList.add("warn");
        } else if (shown) {
          note.textContent = `Highlighted: ${label} = ${text}.`;
        } else {
          note.textContent = "";
        }
      });
      select(selected);
    },
  };
}

function paramNumber(input, text) {
  const source = String(text).trim();
  if (!source) return null;
  const value = Number(source);
  if (!Number.isFinite(value)) return null;
  if (value < Number(input.min) || value > Number(input.max)) return null;
  return value;
}

function buildParams(piece) {
  const list = piece.params || [];
  const listeners = [];
  if (!list.length) {
    return {
      node: el("div", { hidden: "" }),
      bind() {},
      fill() {},
      values: () => ({}),
      changedCount: () => 0,
      onChange() {},
    };
  }

  const saved = piece.saved_params || {};
  const baselineOf = (param) =>
    Object.prototype.hasOwnProperty.call(saved, param.name) ? saved[param.name] : param.default;

  if (piece.locked) {
    const lockStatus = el("p", { class: "params-status muted", role: "status" });
    const table = el(
      "table",
      { class: "locked-params-table" },
      el(
        "thead",
        {},
        el("tr", {}, el("th", {}, "Parameter"), el("th", { class: "num" }, "Value"), el("th", { class: "num" }, "Def."))
      ),
      el(
        "tbody",
        {},
        list.map((param) => {
          const current = baselineOf(param);
          const modified = current !== param.default;
          const unit = param.unit ? ` ${param.unit}` : "";
          return el(
            "tr",
            { class: modified ? "is-modified" : "" },
            el(
              "td",
              {},
              el("span", { class: "locked-param-name" }, param.description || param.name),
              el("span", { class: "locked-param-key" }, param.name)
            ),
            el("td", { class: "num" }, `${fmtNumber(current)}${unit}`),
            el("td", { class: "num" }, `${fmtNumber(param.default)}${unit}`)
          );
        })
      )
    );
    const dupBtn = el(
      "button",
      {
        class: "btn primary",
        type: "button",
        onclick: async () => {
          dupBtn.disabled = true;
          lockStatus.className = "params-status muted";
          lockStatus.textContent = "Creating editable copy…";
          try {
            const data = await localApi("/api/variants/duplicate", { piece: piece.id });
            await reloadManifest();
            location.hash = pieceHref(data.variant.id, "model");
          } catch (error) {
            lockStatus.className = "params-status error";
            lockStatus.textContent = error.message;
            dupBtn.disabled = false;
          }
        },
      },
      "Duplicate as editable"
    );
    const unlockBtn = el(
      "button",
      {
        class: "btn",
        type: "button",
        onclick: async () => {
          const confirmed = await confirmDialog({
            title: `Unlock "${piece.title}"?`,
            message:
              "Unlocking re-enables parameter edits on this part. Duplicate it first if you want to keep these fixed dimensions.",
            confirmLabel: "Unlock dimensions",
          });
          if (!confirmed) return;
          unlockBtn.disabled = true;
          lockStatus.className = "params-status muted";
          lockStatus.textContent = "Unlocking…";
          try {
            await localApi("/api/variants/update", { piece: piece.id, locked: false });
            await reloadManifest();
            route();
          } catch (error) {
            lockStatus.className = "params-status error";
            lockStatus.textContent = error.message;
            unlockBtn.disabled = false;
          }
        },
      },
      "Unlock dimensions"
    );
    const node = el(
      "details",
      { class: "params-card", open: "" },
      el("summary", {}, `Fixed dimensions (${list.length})`, makeFixedBadge()),
      el(
        "div",
        { class: "locked-banner" },
        createLockSvg(15),
        el("span", {}, "Dimensions are locked (Fixed) and protected from regeneration edits.")
      ),
      el("div", { class: "table-wrap" }, table),
      el("div", { class: "params-actions" }, dupBtn, unlockBtn),
      lockStatus
    );
    return {
      node,
      bind() {},
      fill() {},
      values: () => ({}),
      changedCount: () => 0,
      onChange() {},
    };
  }

  let hooks = null;
  let filling = false;
  const status = el("p", { class: "params-status muted", role: "status" });
  const submit = el("button", { class: "btn primary", type: "submit" }, "Regenerate");
  const editedBadge = el("span", { class: "badge warn", hidden: "" });
  const inputs = new Map();

  function countChanged() {
    let n = 0;
    for (const param of list) {
      const input = inputs.get(param.name);
      if (input.value !== "" && Number(input.value) !== baselineOf(param)) n += 1;
    }
    return n;
  }

  function notifyChanged() {
    const n = countChanged();
    editedBadge.hidden = n === 0;
    editedBadge.textContent = `${n} edited`;
    for (const fn of listeners) fn(n);
  }

  const rows = list.map((param) => {
    const baseVal = baselineOf(param);
    const input = el("input", {
      type: "number",
      step: param.integer ? "1" : "any",
      min: String(param.min),
      max: String(param.max),
      value: String(baseVal),
      id: `param-${param.name}`,
      "aria-describedby": `hint-${param.name}`,
    });
    inputs.set(param.name, input);
    const labelText = param.description ? param.description : param.name;
    const hintText =
      baseVal !== param.default
        ? `saved ${fmtNumber(baseVal)} · default ${fmtNumber(param.default)} · range ${fmtNumber(param.min)} to ${fmtNumber(param.max)}`
        : `default ${fmtNumber(param.default)} · range ${fmtNumber(param.min)} to ${fmtNumber(param.max)}`;
    const row = el(
      "div",
      { class: "param" },
      el(
        "label",
        { for: `param-${param.name}` },
        el("span", {}, labelText),
        el(
          "span",
          { class: "param-meta" },
          el("code", {}, param.name),
          param.unit ? el("span", { class: "unit" }, param.unit) : null
        )
      ),
      input,
      el("span", { class: "hint", id: `hint-${param.name}` }, hintText)
    );
    input.addEventListener("input", () => {
      row.classList.toggle("changed", Number(input.value) !== baseVal);
      row.classList.toggle("invalid", !input.checkValidity());
      notifyChanged();
      if (!filling) setHashQuery(valuesQuery());
    });
    return row;
  });
  const rowByName = new Map(list.map((param, index) => [param.name, rows[index]]));

  function valuesQuery() {
    const parts = [];
    for (const param of list) {
      const input = inputs.get(param.name);
      const value = paramNumber(input, input.value);
      if (value !== null && value !== baselineOf(param)) parts.push(`${param.name}=${value}`);
    }
    return parts.join("&");
  }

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

  function collectAll() {
    const values = {};
    for (const param of list) {
      const input = inputs.get(param.name);
      if (!input.checkValidity() || input.value === "") {
        input.reportValidity();
        return null;
      }
      values[param.name] = Number(input.value);
    }
    return values;
  }

  function collect() {
    const changed = {};
    for (const param of list) {
      const input = inputs.get(param.name);
      if (!input.checkValidity() || input.value === "") {
        input.reportValidity();
        return null;
      }
      if (Number(input.value) !== baselineOf(param)) changed[param.name] = Number(input.value);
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
    setStatus("Showing script defaults.");
  }

  async function regenerate(event) {
    event.preventDefault();
    if (!hooks) return;
    const changed = collect();
    if (changed === null) return;
    if (!Object.keys(changed).length) return restoreDefaults();
    submit.disabled = true;
    setStatus("Regenerating…", "muted");
    const timer = startElapsedTimer(status, "Regenerating 3D model");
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
        /* non-JSON response handled below */
      }
      if (!response.ok) {
        throw new Error(
          data?.error ||
            `${response.status}: this server cannot regenerate parts; launch the catalog with scripts/serve_catalog.py`
        );
      }
      await hooks.loadBlocks(data.blocks, { compare: true });
      hooks.setDimensions(data.dimensions, true);
      hooks.setDownload(data.stl);
      const count = Object.keys(changed).length;
      setStatus(
        `Regenerated with ${plural(count, "edited parameter")}. Previous geometry appears in translucent amber. The part script was not modified.`,
        "ok"
      );
    } catch (error) {
      setStatus(`Could not regenerate: ${error.message}`, "error");
    } finally {
      timer.stop();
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
          input.value = String(baselineOf(param));
          input.dispatchEvent(new Event("input"));
        }
        if (hooks) restoreDefaults();
      },
    },
    piece.is_variant ? "Reset saved" : "Reset defaults"
  );

  const extraActions = [];
  if (piece.is_variant) {
    const saveBtn = el(
      "button",
      {
        class: "btn",
        type: "button",
        onclick: async () => {
          const allValues = collectAll();
          if (allValues === null) return;
          saveBtn.disabled = true;
          const timer = startElapsedTimer(status, "Saving parameters & rebuilding");
          try {
            await localApi("/api/variants/update", { piece: piece.id, parameters: allValues });
            await reloadManifest();
            route();
          } catch (error) {
            setStatus(`Could not save parameters: ${error.message}`, "error");
            saveBtn.disabled = false;
          } finally {
            timer.stop();
          }
        },
      },
      "Save parameters"
    );
    const lockBtn = el(
      "button",
      {
        class: "btn",
        type: "button",
        onclick: async () => {
          lockBtn.disabled = true;
          try {
            await localApi("/api/variants/update", { piece: piece.id, locked: true });
            await reloadManifest();
            route();
          } catch (error) {
            setStatus(`Could not lock part: ${error.message}`, "error");
            lockBtn.disabled = false;
          }
        },
      },
      "Lock dimensions"
    );
    extraActions.push(saveBtn, lockBtn);
  } else {
    extraActions.push(
      el(
        "button",
        {
          class: "btn",
          type: "button",
          onclick: () => {
            const changed = collect();
            if (changed === null) return;
            openVariantCreateDialog({ template: piece.id, parameters: changed });
          },
        },
        "Save to project…"
      )
    );
  }

  const groups = groupParams();
  const fields = groups
    ? groups.map(([title, params]) =>
        el(
          "div",
          { class: "param-group" },
          el("p", { class: "param-group-title" }, title),
          el("div", { class: "params-list" }, params.map((param) => rowByName.get(param.name)))
        )
      )
    : rows;

  const node = el(
    "details",
    { class: "params-card", ...(list.length <= 6 ? { open: "" } : {}) },
    el("summary", {}, `Design parameters (${list.length})`, editedBadge),
    el(
      "p",
      { class: "muted small" },
      piece.is_variant
        ? "Preview changes live, save them into variant.json, or lock dimensions once finalized."
        : "Read from the part script. Regenerating updates this preview without changing the source script."
    ),
    el(
      "form",
      { class: "params-form", onsubmit: regenerate },
      groups
        ? el("div", { class: "params-groups" }, fields)
        : el("div", { class: "params-list" }, fields),
      el("div", { class: "params-actions" }, submit, ...extraActions, reset),
      status
    )
  );
  return {
    node,
    values: collect,
    changedCount: countChanged,
    onChange(fn) {
      listeners.push(fn);
    },
    bind(value) {
      hooks = value;
    },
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

function buildPrints(piece, base) {
  const log = piece.prints;
  if (!log) {
    return el(
      "div",
      { class: "empty" },
      "This part's README has no print log table. Add the Prints section from projects/_template/."
    );
  }
  if (!log.rows.length) {
    return el(
      "div",
      { class: "empty prints-empty" },
      el("strong", {}, "Not printed yet."),
      el(
        "p",
        {},
        `After printing and measuring with calipers, record a row in the README print log (${log.columns.join(" · ")}).`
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
    "Open original ↗"
  );
  const closeBtn = el(
    "button",
    {
      type: "button",
      class: "btn",
      "aria-label": "Close gallery",
      onclick: () => dialog.close(),
    },
    "✕"
  );
  const prevBtn = el(
    "button",
    {
      type: "button",
      class: "btn gallery-nav",
      "aria-label": "Previous view",
      onclick: () => step(-1),
    },
    "‹"
  );
  const nextBtn = el(
    "button",
    {
      type: "button",
      class: "btn gallery-nav",
      "aria-label": "Next view",
      onclick: () => step(1),
    },
    "›"
  );
  const img = el("img", { class: "gallery-img", alt: "" });
  const stageEl = el("div", { class: "gallery-stage" }, prevBtn, img, nextBtn);
  const thumbs = el("div", { class: "gallery-thumbs" });

  const dialog = el(
    "dialog",
    { class: "gallery-dialog", "aria-label": "Render gallery" },
    el(
      "div",
      { class: "gallery-shell" },
      el(
        "div",
        { class: "gallery-head" },
        el("div", { class: "gallery-meta" }, titleNode, subtitleNode),
        el("div", { class: "gallery-actions" }, countNode, rawLink, closeBtn)
      ),
      stageEl,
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
    img.classList.toggle("is-photo", Boolean(slide.isPhoto));
    img.alt = [slide.title, slide.subtitle, slide.label].filter(Boolean).join(" · ");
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
      btn.setAttribute("aria-pressed", String(active));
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

  function open(nextSlides, startIndex = 0, { paperBg = false } = {}) {
    if (!nextSlides.length) return;
    slides = nextSlides;
    stageEl.classList.toggle("paper-bg", paperBg);
    thumbs.classList.toggle("paper-bg", paperBg);
    thumbButtons = slides.map((slide, idx) =>
      el(
        "button",
        {
          type: "button",
          class: "gallery-thumb",
          "aria-pressed": "false",
          title: [slide.subtitle, slide.label].filter(Boolean).join(" · "),
          onclick: () => go(idx),
        },
        el("img", {
          src: slide.src,
          class: slide.isPhoto ? "is-photo" : "",
          alt: slide.thumbLabel || slide.label,
          loading: "lazy",
        }),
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

function openGallery(slides, startIndex = 0, options = {}) {
  getGallery().open(slides, startIndex, options);
}

function renderFigureGrid(slides, onOpen, { paperBg = false } = {}) {
  return el(
    "div",
    { class: `renders renders-sheet renders-grid${paperBg ? " paper-bg" : ""}` },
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
          el(
            "div",
            { class: `render-frame${slide.isPhoto ? " is-photo-frame" : ""}` },
            el("img", {
              src: slide.src,
              class: slide.isPhoto ? "is-photo" : "",
              alt: `${slide.title}: ${slide.label}`,
              loading: "lazy",
            })
          )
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
      isPhoto: false,
    };
  });
}

function buildRenders(piece) {
  const clean = piece.renders || [];
  const dimensioned = piece.renders_dimensioned || [];
  const blocks = piece.block_renders || [];
  if (!clean.length && !dimensioned.length) {
    return el("div", { class: "empty" }, "No renders available.");
  }

  let mode = dimensioned.length ? "dimensioned" : "clean";
  let scope = "assembly";
  let paperBg = false;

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
          ["dimensioned", "Dimensioned"],
          ["clean", "Clean"],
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
          ["assembly", "Assembly"],
          ["blocks", `By block (${blocks.length})`],
        ],
        () => scope,
        (value) => {
          scope = value;
        }
      )
    );
  }

  const paperBtn = el(
    "button",
    {
      class: "btn",
      type: "button",
      "aria-pressed": "false",
      onclick: () => {
        paperBg = !paperBg;
        paperBtn.setAttribute("aria-pressed", String(paperBg));
        paperBtn.textContent = paperBg ? "Blueprint mat" : "Paper background";
        renderContent();
      },
    },
    "Paper background"
  );
  toolbar.append(paperBtn);

  function renderContent() {
    if (scope === "blocks" && blocks.length > 1) {
      const intro = el(
        "p",
        { class: "muted small" },
        `${plural(blocks.length, "block")} printed separately. Click any view to open the gallery (arrow keys to navigate).`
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
        const heading = dims ? `${block.name} · ${dims}` : block.name;
        const offset = allSlides.length;
        const slides = makeRenderSlides(paths, piece.title, heading, block.name);
        allSlides.push(...slides);
        return el(
          "section",
          { class: "render-block" },
          el("h3", {}, heading),
          renderFigureGrid(slides, (idx) => openGallery(allSlides, offset + idx, { paperBg }), {
            paperBg,
          })
        );
      });
      content.replaceChildren(intro, ...sections);
      return;
    }
    const paths = mode === "dimensioned" && dimensioned.length ? dimensioned : clean;
    const modeLabel = mode === "dimensioned" && dimensioned.length ? "Dimensioned" : "Clean";
    const slides = makeRenderSlides(paths, piece.title, modeLabel);
    const hint = el(
      "p",
      { class: "muted small" },
      "Click any view to open the gallery (use ← → arrow keys to step through)."
    );
    content.replaceChildren(
      hint,
      renderFigureGrid(slides, (idx) => openGallery(slides, idx, { paperBg }), { paperBg })
    );
  }

  renderContent();
  return el("div", {}, toolbar, content);
}

function buildReferences(piece) {
  const list = piece.references || [];
  if (!list.length) return el("div", { class: "empty" }, "No reference images.");
  const slides = list.map((ref) => ({
    src: ref.path,
    title: piece.title,
    subtitle: "Reference",
    label: ref.name,
    isPhoto: true,
  }));
  return renderFigureGrid(slides, (idx) => openGallery(slides, idx, { paperBg: false }), {
    paperBg: false,
  });
}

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
    "Open in new tab ↗"
  );
  const frame = el("iframe", { class: "illo-frame", sandbox: "allow-scripts" });
  list.forEach((illo) => {
    switcher.append(
      el(
        "a",
        { href: pieceHref(piece.id, "illustrations", illo.name), "data-illo": illo.name },
        illo.name
      )
    );
  });
  pane.append(
    el(
      "p",
      { class: "muted small" },
      "Assembly diagrams generated from README dimensions. Geometry truth lives in the 3D viewer."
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
    frame.title = `Illustration ${illo.name}`;
    open.href = illo.html;
  };
  return pane;
}

function pageIllustrations() {
  setActiveNav("illustrations", true);
  document.title = "Illustrations — light-cad";
  const list = manifest.illustrations;
  app.replaceChildren(
    el("h1", {}, "Illustrations"),
    el(
      "p",
      { class: "lead" },
      "Isometric assembly diagrams generated from README specifications. Open any drawing inside its part tab."
    ),
    list.length
      ? el(
          "div",
          { class: "list" },
          list.map((illo) =>
            el(
              "a",
              { class: "list-item", href: pieceHref(illo.piece, "illustrations", illo.name) },
              el(
                "span",
                {},
                el("strong", {}, illo.name),
                " · ",
                manifest.pieces.find((piece) => piece.id === illo.piece)?.title || illo.piece
              ),
              el("span", { class: "hint" }, fmtBytes(illo.bytes))
            )
          )
        )
      : el(
          "div",
          { class: "empty" },
          "No illustrations generated yet. Run the part's build.mjs and rebuild with scripts/build_catalog.py."
        )
  );
}

function pageIllustration(htmlPath) {
  const illo = manifest.illustrations.find((entry) => entry.html === htmlPath);
  if (!illo) return pageMissing("That illustration does not exist.");
  location.replace(pieceHref(illo.piece, "illustrations", illo.name));
}

function isTemplateDoc(doc) {
  return /\/_template\.md$/i.test(doc.path || "") || /^<title>$/i.test(String(doc.title || "").trim());
}

function pageDocs() {
  setActiveNav("docs", true);
  document.title = "Docs — light-cad";
  const visibleDocs = manifest.docs.filter((doc) => !isTemplateDoc(doc));
  const groups = [
    ["Documentation", visibleDocs.filter((doc) => doc.group === "docs")],
    ["Probes & measurements", visibleDocs.filter((doc) => doc.group === "probes")],
  ];
  app.replaceChildren(
    el("h1", {}, "Docs"),
    el("p", { class: "lead" }, "Status, roadmap, architectural decisions, and calibration probes from docs/."),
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
                el("span", {}, plainInline(doc.title)),
                el("span", { class: "hint" }, doc.path)
              )
            )
          )
        )
      )
  );
}

async function pageDoc(id) {
  setActiveNav("docs", false);
  const doc = docById(id);
  if (!doc) return pageMissing(`Document "${id}" does not exist.`);
  const title = plainInline(doc.title);
  document.title = `${title} — light-cad`;
  const container = el("div", { class: "md" }, el("p", { class: "muted" }, "Loading…"));
  app.replaceChildren(
    el("a", { class: "back", href: "#/docs" }, "← Docs"),
    el("h1", {}, title),
    container
  );
  try {
    const md = await fetchText(doc.path);
    renderMarkdown(md, container, doc.path.split("/").slice(0, -1).join("/"), { stripTitle: true });
    const anchor = location.hash.split("#")[2];
    if (anchor) document.getElementById(anchor)?.scrollIntoView();
  } catch {
    container.replaceChildren(el("p", { class: "muted" }, "Could not load document."));
  }
}

/* ---------- trash ---------- */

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
    /* non-JSON response */
  }
  if (!response.ok) {
    throw new Error(
      data?.error || `${response.status}: requires launching the catalog with scripts/serve_catalog.py`
    );
  }
  return data;
}

async function reloadManifest() {
  manifest = await (await fetch("manifest.json", { cache: "no-store" })).json();
  piecePage = null;
}

function buildTrashButton(piece) {
  const status = el("span", { class: "params-status", role: "status" });
  const button = el(
    "button",
    {
      class: "btn danger",
      type: "button",
      onclick: async () => {
        const confirmed = await confirmDialog({
          title: `Move "${piece.title}" to Trash?`,
          message:
            `Moves projects/${piece.id}/ into artifacts/trash/. Nothing is permanently deleted until you empty Trash.`,
          confirmLabel: "Move to Trash",
          danger: true,
        });
        if (!confirmed) return;
        button.disabled = true;
        status.className = "params-status muted";
        status.textContent = "Moving to Trash…";
        try {
          const result = await trashApi("/api/trash", { piece: piece.id });
          await reloadManifest();
          const trashId = result?.trashed?.id || result?.id || null;
          location.hash = "#/";
          showUndoToast({
            message: `Moved "${piece.title}" to Trash.`,
            undoLabel: "Undo",
            linkHref: "#/trash",
            linkLabel: "Open Trash",
            onUndo: trashId
              ? async () => {
                  await trashApi("/api/trash/restore", { id: trashId });
                  await reloadManifest();
                  clearToast();
                  route();
                }
              : null,
          });
        } catch (error) {
          status.className = "params-status error";
          status.textContent = error.message;
          button.disabled = false;
        }
      },
    },
    "Delete"
  );
  return el("div", { class: "trash-action" }, button, status);
}

async function pageTrash() {
  setActiveNav("trash", true);
  document.title = "Trash — light-cad";
  const status = el("p", { class: "params-status", role: "status" });
  const list = el("div", { class: "list" });
  const emptyButton = el("button", { class: "btn danger", type: "button" }, "Empty Trash");
  const none = el(
    "div",
    { class: "empty" },
    "Trash is empty. Parts deleted from their detail page appear here."
  );
  app.replaceChildren(
    el("div", { class: "page-head" }, el("h1", {}, "Trash"), emptyButton),
    el(
      "p",
      { class: "lead" },
      "Removed parts remain in artifacts/trash/ (gitignored) until emptied. Restoring never overwrites an existing folder."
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
              say(`Restoring ${item.piece}…`);
              try {
                const data = await trashApi("/api/trash/restore", { id: item.id });
                await reloadManifest();
                render(data.trash);
                if (data.catalog_rebuilt === false) {
                  say(
                    `Restored "${item.piece}" to projects/, but rebuilding failed. Run scripts/build_catalog.py.`,
                    "error"
                  );
                } else {
                  status.className = "params-status ok";
                  status.replaceChildren(
                    `Restored "${item.piece}" to projects/${item.piece}/. `,
                    el("a", { href: pieceHref(item.piece) }, "Open part →")
                  );
                }
              } catch (error) {
                say(error.message, "error");
                restore.disabled = false;
              }
            },
          },
          "Restore"
        );
        const when = item.trashed_at ? new Date(item.trashed_at).toLocaleString("en-GB") : "unknown date";
        return el(
          "div",
          { class: "list-item trash-item" },
          el("span", {}, el("strong", {}, item.piece), ` · removed ${when}`),
          el("span", { class: "hint" }, `${plural(item.files, "file")}, ${fmtBytes(item.bytes)} · ${item.id}`),
          restore
        );
      })
    );
  }

  emptyButton.addEventListener("click", async () => {
    const confirmed = await confirmDialog({
      title: "Empty Trash permanently?",
      message:
        "All parts inside Trash will be deleted permanently. This action cannot be undone.",
      confirmLabel: "Empty Trash",
      danger: true,
    });
    if (!confirmed) return;
    emptyButton.disabled = true;
    try {
      const data = await trashApi("/api/trash/empty", { confirm: "empty" });
      render(data.trash);
      say(`Trash emptied (${plural(data.removed, "part")} removed).`, "ok");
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
  setActiveNav("", false);
  document.title = "Not found — light-cad";
  app.replaceChildren(
    el("a", { class: "back", href: "#/" }, "← Parts"),
    el("h1", {}, "Not found"),
    el("p", { class: "lead" }, message)
  );
}

/* ---------- new part form ---------- */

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
const NEW_MAX_BODY_BYTES =
  40 * 1024 * 1024 + Math.ceil((NEW_MAX_MODELS * NEW_MAX_MODEL_BYTES * 4) / 3) + 1024 * 1024;
const NEW_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];
const NEW_MATERIALS = [
  ["PLA", "PLA"],
  ["PETG", "PETG"],
  ["other", "Other"],
  ["unknown", "Not sure"],
];
const NEW_DRAFT_KEY = "light-cad-new-draft";

function slugify(text) {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, NEW_SLUG_MAX)
    .replace(/-+$/g, "");
}

function slugProblem(slug) {
  if (!slug) return "Enter a folder slug.";
  if (slug.length > NEW_SLUG_MAX) return `Maximum ${NEW_SLUG_MAX} characters.`;
  if (!NEW_SLUG.test(slug)) return "Use lowercase letters, numbers, and single hyphens only.";
  if (NEW_RESERVED.has(slug)) return "That name is reserved on Windows (con, nul, com1…). Pick another.";
  if (manifest.pieces.some((piece) => piece.id.toLowerCase() === slug)) {
    return "A part with that slug already exists.";
  }
  return "";
}

function parseMeasure(text) {
  const clean = text.trim().replace(",", ".");
  if (!clean) return null;
  return /^\d+(\.\d+)?$|^\.\d+$/.test(clean) ? Number(clean) : NaN;
}

function readBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
    reader.onerror = () => reject(new Error(`Could not read ${file.name}`));
    reader.readAsDataURL(file);
  });
}

function isModelName(name) {
  const lower = (name || "").toLowerCase();
  return NEW_MODEL_EXTENSIONS.some((extension) => lower.endsWith(extension));
}

function isImageFile(file) {
  return NEW_IMAGE_TYPES.includes(file.type);
}

function newPieceFailure(status) {
  if (status === 0) {
    return location.protocol === "file:"
      ? "You opened the catalog directly as a file. Launch it with scripts/serve_catalog.py to create parts."
      : "Could not reach the local server. Confirm scripts/serve_catalog.py is running and retry; your text is preserved.";
  }
  if (status === 404 || status === 405 || status === 501) {
    return "This server cannot create parts. Launch the catalog with scripts/serve_catalog.py.";
  }
  if (status === 409) return "A folder with that slug already exists in projects/. Choose a different slug.";
  if (status === 413) return "Images or models exceed the total size limit. Remove a file or upload smaller copies.";
  if (status === 415) return "One file is not a JPEG, PNG, or WebP image or an STL/STEP model.";
  if (status === 429) return "Another operation is running. Wait for it to finish and submit again.";
  if (status === 422) return "The server rejected part of the form or an attachment. Check Technical detail below.";
  if (status >= 400 && status < 500) return "The server rejected the request. Reload the page and retry.";
  return "Could not save draft. Nothing was written; please try again.";
}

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

function pageNewPiece() {
  setActiveNav("pieces", false);
  document.title = "New part — light-cad";
  const images = [];
  const models = [];
  let imageSeq = 0;
  let modelSeq = 0;
  let measureSeq = 0;
  let slugTouched = false;
  let savedDone = false;

  const field = (id, label, control, hint) =>
    el(
      "div",
      { class: "nm-field" },
      el("label", { for: id }, label),
      control,
      hint ? el("p", { class: "muted small", id: `${id}-hint` }, hint) : null
    );

  const name = el("input", {
    id: "nm-name",
    type: "text",
    maxlength: "80",
    autocomplete: "off",
    required: "",
    "aria-describedby": "nm-name-hint",
  });
  const slug = el("input", {
    id: "nm-slug",
    type: "text",
    maxlength: String(NEW_SLUG_MAX),
    autocomplete: "off",
    spellcheck: "false",
    "aria-describedby": "nm-slug-hint nm-slug-error",
  });
  const slugError = el("p", { class: "nm-error small", id: "nm-slug-error" });
  const slugPath = el("code", {}, "projects/…/");

  function showSlug() {
    slugPath.textContent = `projects/${slug.value || "…"}/`;
  }

  const purpose = el("textarea", {
    id: "nm-purpose",
    rows: "4",
    maxlength: "4000",
    "aria-describedby": "nm-purpose-hint",
  });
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
          el("input", {
            type: "radio",
            name: "nm-material",
            value,
            ...(value === "unknown" ? { checked: "" } : {}),
            onchange: persistDraft,
          }),
          text
        )
      )
    )
  );

  const measureList = el("div", { class: "nm-measures" });

  function readMeasuresDraft() {
    return [...measureList.children].map((row) => ({
      what: row.querySelector('[data-key="what"]').value,
      value: row.querySelector('[data-key="value"]').value,
      tolerance: row.querySelector('[data-key="tolerance"]').value,
      why: row.querySelector('[data-key="why"]').value,
    }));
  }

  function hasUnsavedWork() {
    if (savedDone) return false;
    if (name.value.trim() || purpose.value.trim() || images.length || models.length) return true;
    return readMeasuresDraft().some((m) => m.what || m.value || m.tolerance || m.why);
  }

  function persistDraft() {
    if (savedDone) return;
    try {
      const checked = form.querySelector('input[name="nm-material"]:checked');
      sessionStorage.setItem(
        NEW_DRAFT_KEY,
        JSON.stringify({
          name: name.value,
          slug: slug.value,
          slugTouched,
          purpose: purpose.value,
          material: checked ? checked.value : "unknown",
          measures: readMeasuresDraft(),
        })
      );
    } catch {
      /* ignore storage errors */
    }
  }

  function clearSavedDraft() {
    try {
      sessionStorage.removeItem(NEW_DRAFT_KEY);
    } catch {
      /* ignore storage errors */
    }
  }

  name.addEventListener("input", () => {
    if (!slugTouched) slug.value = slugify(name.value);
    showSlug();
    slugError.textContent = "";
    persistDraft();
  });
  slug.addEventListener("input", () => {
    slugTouched = slug.value !== "" && slug.value !== slugify(name.value);
    showSlug();
    slugError.textContent = "";
    persistDraft();
  });
  purpose.addEventListener("input", persistDraft);

  function renumberMeasures() {
    [...measureList.children].forEach((row, index) => {
      row.setAttribute("aria-label", `Measure ${index + 1}`);
      row.querySelector("button").setAttribute("aria-label", `Remove measure ${index + 1}`);
    });
  }

  function addMeasure(focus = false, initial = null) {
    const id = `nm-m${++measureSeq}`;
    const input = (suffix, label, extra = {}) =>
      el(
        "div",
        { class: "nm-field" },
        el("label", { for: `${id}-${suffix}` }, label),
        el("input", {
          id: `${id}-${suffix}`,
          type: "text",
          autocomplete: "off",
          "data-key": suffix,
          value: initial?.[suffix] || "",
          oninput: persistDraft,
          ...extra,
        })
      );
    const row = el(
      "div",
      { class: "nm-measure", role: "group" },
      input("what", "Feature", { maxlength: "120", placeholder: "e.g. inner bore" }),
      input("value", "Value (mm)", { inputmode: "decimal", placeholder: "20.4" }),
      input("tolerance", "Tol. ± (mm)", { inputmode: "decimal", placeholder: "0.2" }),
      input("why", "Why it matters", { maxlength: "300", placeholder: "e.g. press-fit tube" }),
      el(
        "button",
        {
          class: "btn",
          type: "button",
          onclick: () => {
            row.remove();
            renumberMeasures();
            persistDraft();
          },
        },
        "Remove"
      )
    );
    measureList.append(row);
    renumberMeasures();
    if (focus) row.querySelector("input").focus();
  }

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
    el("label", { class: "btn", for: "nm-files" }, "Choose images…"),
    fileInput,
    el(
      "p",
      { class: "muted small", id: "nm-files-hint" },
      `Drag & drop images here or paste with Ctrl+V. JPEG, PNG, or WebP; up to ${NEW_MAX_IMAGES}, max ${NEW_MAX_IMAGE_BYTES / 1024 / 1024} MB each. First image becomes the main sketch. Metadata (including GPS) is stripped and images are scaled to 2400 px.`
    )
  );

  function renderImages() {
    imageList.replaceChildren(
      ...images.map((image, index) => {
        const label = index === 0 ? "Main sketch" : `Reference ${index + 1}`;
        const captionId = `nm-cap-${image.id}`;
        return el(
          "li",
          { class: "nm-image" },
          el("img", { src: image.url, alt: `Preview: ${image.file.name || label}`, width: "96", height: "96" }),
          el(
            "div",
            { class: "nm-image-body" },
            el("p", { class: "nm-image-title" }, el("strong", {}, label), ` · ${fmtBytes(image.file.size)}`),
            el("label", { for: captionId, class: "small" }, `Caption for image ${index + 1} (optional)`),
            el("input", {
              id: captionId,
              type: "text",
              maxlength: "200",
              value: image.caption,
              oninput: (event) => {
                image.caption = event.target.value;
              },
            }),
            el(
              "div",
              { class: "nm-image-actions" },
              index > 0
                ? el("button", { class: "btn", type: "button", onclick: () => makeMain(image) }, "Make main")
                : null,
              el(
                "button",
                {
                  class: "btn",
                  type: "button",
                  "aria-label": `Remove image ${index + 1}`,
                  onclick: () => removeImage(image),
                },
                "Remove"
              )
            )
          )
        );
      })
    );
  }

  function makeMain(image) {
    images.splice(images.indexOf(image), 1);
    images.unshift(image);
    imageStatus.textContent = "Main sketch updated.";
    renderImages();
  }

  function removeImage(image) {
    images.splice(images.indexOf(image), 1);
    URL.revokeObjectURL(image.url);
    imageStatus.textContent = `Image removed. ${plural(images.length, "image")}.`;
    renderImages();
  }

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
        problems.push(`${file.name || "Image"}: JPEG, PNG, or WebP only.`);
      } else if (file.size > NEW_MAX_IMAGE_BYTES) {
        problems.push(`${file.name || "Image"}: ${fmtBytes(file.size)} exceeds the 10 MB limit.`);
      } else if (images.length >= NEW_MAX_IMAGES) {
        problems.push(`Maximum ${NEW_MAX_IMAGES} images reached.`);
        break;
      } else {
        images.push({ id: ++imageSeq, file, url: URL.createObjectURL(file), caption: "" });
        added += 1;
      }
    }
    imageStatus.classList.toggle("nm-error", problems.length > 0);
    imageStatus.textContent = [added ? `Added ${plural(added, "image")}.` : "", ...problems]
      .filter(Boolean)
      .join(" ");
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

  function onPaste(event) {
    const files = [...(event.clipboardData?.files || [])];
    if (!files.length) return;
    event.preventDefault();
    addFiles(files);
  }
  function onBeforeUnload(event) {
    if (hasUnsavedWork()) {
      event.preventDefault();
      event.returnValue = "";
    }
  }
  document.addEventListener("paste", onPaste);
  window.addEventListener("beforeunload", onBeforeUnload);
  registerCleanup(() => {
    document.removeEventListener("paste", onPaste);
    window.removeEventListener("beforeunload", onBeforeUnload);
    images.forEach((image) => URL.revokeObjectURL(image.url));
  });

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
    el("label", { class: "btn", for: "nm-models" }, "Choose models…"),
    modelInput,
    el(
      "p",
      { class: "muted small", id: "nm-models-hint" },
      `Drag & drop STL or STEP files here. Up to ${NEW_MAX_MODELS}, max ${NEW_MAX_MODEL_BYTES / 1024 / 1024} MB each. STL files assume millimetres. Stored locally under projects/<id>/modelos/ (gitignored).`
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
          el("p", { class: "nm-image-title" }, model.file.name || `Model ${position}`, ` · ${fmtBytes(model.file.size)}`),
          el("label", { for: roleId, class: "small" }, "Role"),
          el(
            "select",
            {
              id: roleId,
              onchange: (event) => {
                model.role = event.target.value;
              },
            },
            option("fit", "Mating object (what this part holds or fits)"),
            option("reference", "Reference design (inspiration only)")
          ),
          el("label", { for: captionId, class: "small" }, `Note for model ${position} (optional)`),
          el("input", {
            id: captionId,
            type: "text",
            maxlength: "200",
            value: model.caption,
            oninput: (event) => {
              model.caption = event.target.value;
            },
          }),
          el(
            "div",
            { class: "nm-image-actions" },
            el(
              "button",
              {
                class: "btn",
                type: "button",
                "aria-label": `Remove model ${position}`,
                onclick: () => removeModel(model),
              },
              "Remove"
            )
          )
        );
      })
    );
  }

  function removeModel(model) {
    models.splice(models.indexOf(model), 1);
    modelStatus.classList.remove("nm-error");
    modelStatus.textContent = `Model removed. ${plural(models.length, "model")}.`;
    renderModels();
  }

  function addModels(files) {
    const imageFiles = files.filter((file) => isImageFile(file));
    if (imageFiles.length) addImages(imageFiles);
    const problems = [];
    let added = 0;
    for (const file of files.filter((file) => !isImageFile(file))) {
      if (!isModelName(file.name)) {
        problems.push(`${file.name || "Model"}: STL or STEP only.`);
      } else if (file.size > NEW_MAX_MODEL_BYTES) {
        problems.push(`${file.name || "Model"}: ${fmtBytes(file.size)} exceeds the 25 MB limit.`);
      } else if (models.length >= NEW_MAX_MODELS) {
        problems.push(`Maximum ${NEW_MAX_MODELS} models reached.`);
        break;
      } else {
        models.push({ id: ++modelSeq, file, role: "fit", caption: "" });
        added += 1;
      }
    }
    modelStatus.classList.toggle("nm-error", problems.length > 0);
    modelStatus.textContent = [added ? `Added ${plural(added, "model")}.` : "", ...problems]
      .filter(Boolean)
      .join(" ");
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

  const status = el("p", { class: "params-status muted", role: "status" });
  const detail = el("div", {});
  const submit = el("button", { class: "btn primary", type: "submit" }, "Create draft");

  function collect() {
    if (!name.value.trim()) {
      name.focus();
      return { error: "Enter a part name." };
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
        return { error: `Measure ${index + 1}: value and tolerance must be numeric (mm).` };
      }
      const what = get("what").value.trim();
      const why = get("why").value.trim();
      if (!what && !why && value === null && tolerance === null) continue;
      measures.push({ what, value, tolerance, why });
    }
    const weight = [...images, ...models].reduce((sum, item) => sum + (item.file.size * 4) / 3, 0);
    if (weight > NEW_MAX_BODY_BYTES - 1024 * 1024) {
      return { error: "Attachments exceed the total size limit. Remove a file or use smaller versions." };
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
    field("nm-name", "Part name", name, 'Plain description, e.g. "Handlebar tube clamp".'),
    el(
      "div",
      { class: "nm-field" },
      el("label", { for: "nm-slug" }, "Slug (folder name)"),
      slug,
      el("p", { class: "muted small", id: "nm-slug-hint" }, "Derived from name; editable. Saved under ", slugPath, "."),
      slugError
    ),
    field(
      "nm-purpose",
      "Purpose",
      purpose,
      "What it must hold or do, mating objects, and operating environment."
    ),
    material,
    el(
      "fieldset",
      { class: "nm-fieldset" },
      el("legend", {}, "Critical dimensions (optional)"),
      el(
        "p",
        { class: "muted small" },
        "Leave unknown values blank: your AI agent will ask rather than guess."
      ),
      measureList,
      el("button", { class: "btn", type: "button", onclick: () => addMeasure(true) }, "Add dimension")
    ),
    el(
      "fieldset",
      { class: "nm-fieldset" },
      el("legend", {}, "Images (optional)"),
      drop,
      imageStatus,
      imageList
    ),
    el(
      "fieldset",
      { class: "nm-fieldset" },
      el("legend", {}, "Reference 3D models (optional)"),
      modelDrop,
      modelStatus,
      modelList
    ),
    el("div", { class: "params-actions" }, submit, el("a", { class: "btn", href: "#/" }, "Cancel")),
    status,
    detail
  );

  // Restore any text draft preserved in sessionStorage.
  let restored = null;
  try {
    restored = JSON.parse(sessionStorage.getItem(NEW_DRAFT_KEY) || "null");
  } catch {
    restored = null;
  }
  if (restored && typeof restored === "object") {
    name.value = restored.name || "";
    slug.value = restored.slug || "";
    slugTouched = Boolean(restored.slugTouched);
    purpose.value = restored.purpose || "";
    if (restored.material) {
      const radio = form.querySelector(`input[name="nm-material"][value="${CSS.escape(restored.material)}"]`);
      if (radio) radio.checked = true;
    }
    const ms = Array.isArray(restored.measures) && restored.measures.length ? restored.measures : [null];
    ms.forEach((entry) => addMeasure(false, entry));
  } else {
    addMeasure();
  }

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
    status.textContent = "Saving draft…";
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
        /* non-JSON response handled below */
      }
      if (!response.ok) throw new Error(data?.error || `HTTP ${response.status}`);
      savedDone = true;
      clearSavedDraft();
      runRouteCleanups();
      showSaved(data);
    } catch (failure) {
      status.className = "params-status error";
      status.textContent = newPieceFailure(httpStatus);
      if (httpStatus === 409) {
        slugError.textContent = "A folder with that slug already exists.";
        slug.focus();
      }
      detail.append(
        el(
          "details",
          { class: "error-detail" },
          el("summary", {}, "Technical detail"),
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
    const copyAgent = el("button", { class: "btn primary", type: "button" }, "Copy prompt");
    copyAgent.addEventListener("click", async () => {
      const done = await copyText(agentPrompt);
      copyStatus.className = `params-status ${done ? "ok" : "error"}`;
      copyStatus.textContent = done ? "Copied. Paste it into your AI agent." : "Could not copy: select the text manually.";
    });
    const copyClaude = el("button", { class: "btn", type: "button" }, "Copy command");
    copyClaude.addEventListener("click", async () => {
      const done = await copyText(data.prompt);
      copyStatus.className = `params-status ${done ? "ok" : "error"}`;
      copyStatus.textContent = done ? "Copied. Paste it into Claude Code." : "Could not copy: select the text manually.";
    });
    const written = data.files.filter((fname) => fname !== "README.md");
    const writtenImages = written.filter((fname) => !fname.startsWith("modelos/")).length;
    const writtenModels = written.filter((fname) => fname.startsWith("modelos/")).length;
    const parts = ["README.md"];
    if (writtenImages) parts.push(plural(writtenImages, "image"));
    if (writtenModels) parts.push(plural(writtenModels, "3D model"));
    const summary = parts.length === 1 ? parts[0] : `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
    app.replaceChildren(
      el("a", { class: "back", href: "#/" }, "← Parts"),
      el("h1", {}, "Draft saved"),
      el(
        "div",
        { class: "nm-saved" },
        el(
          "p",
          { role: "status" },
          "Saved in ",
          el("code", {}, `${data.folder}/`),
          `: ${summary}. No build script has been written yet.`
        ),
        el(
          "p",
          {},
          "Next step: paste the prompt into your AI agent in this repository. It will read the draft, ask about missing critical values, and wait for approval before modeling."
        ),
        el("p", { class: "muted small" }, "Any AI agent (Antigravity, Codex, etc.):"),
        el("div", { class: "nm-prompt" }, el("code", { class: "nm-prompt-text" }, agentPrompt), copyAgent),
        el("p", { class: "muted small" }, "Claude Code:"),
        el("div", { class: "nm-prompt" }, el("code", { class: "nm-prompt-text" }, data.prompt), copyClaude),
        copyStatus,
        el(
          "div",
          { class: "params-actions" },
          el("button", { class: "btn", type: "button", onclick: () => pageNewPiece() }, "Create another part"),
          el("a", { class: "btn", href: "#/" }, "Back to Parts")
        )
      )
    );
  }

  showSlug();
  app.replaceChildren(
    el("a", { class: "back", href: "#/" }, "← Parts"),
    el("h1", {}, "New part"),
    el(
      "p",
      { class: "lead" },
      "Describe what you need and attach sketches, photos, or mating 3D models. Your draft is saved under projects/ with no modeling script yet."
    ),
    form
  );
  name.focus();
}

/* ---------- keyboard shortcuts ---------- */

function initShortcuts() {
  document.addEventListener("keydown", (event) => {
    if (event.metaKey || event.ctrlKey || event.altKey) return;
    const tag = event.target?.tagName || "";
    const inField = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || event.target?.isContentEditable;
    if (event.key === "Escape" && piecePage && !document.querySelector("dialog[open]")) {
      piecePage.clearDimension();
      return;
    }
    if (inField) return;
    const hash = location.hash.replace(/^#/, "") || "/";
    if (event.key === "/" && hash === "/") {
      const search = document.getElementById("piece-search");
      if (search) {
        event.preventDefault();
        search.focus();
      }
      return;
    }
    if (piecePage && piecePage.getTab() === "model") {
      if (event.key === "1") piecePage.setView("iso");
      else if (event.key === "2") piecePage.setView("front");
      else if (event.key === "3") piecePage.setView("top");
      else if (event.key === "4") piecePage.setView("side");
      else if (event.key === "r" || event.key === "R" || event.key === "0") piecePage.fitView();
    }
  });
}

/* ---------- router ---------- */

function splitQuery(hash) {
  const [beforeAnchor] = hash.split("#");
  const cut = beforeAnchor.indexOf("?");
  return cut === -1
    ? [beforeAnchor, ""]
    : [beforeAnchor.slice(0, cut), beforeAnchor.slice(cut + 1)];
}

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

  if (head === "piece" && piecePage && piecePage.id === rest[0]) {
    if (query) piecePage.fill(query);
    else if (pieceQuery) history.replaceState(null, "", `#${path}?${pieceQuery}`);
    return piecePage.show(rest[1], rest.slice(2).join("/"));
  }
  runRouteCleanups();
  piecePage = null;
  pieceQuery = "";
  if (disposeViewer) {
    disposeViewer();
    disposeViewer = null;
  }
  document.title = "Catalog — light-cad";

  if (!segments.length) return pageCatalog();
  if (head === "projects") {
    return rest.length ? pageProjectDetail(rest[0]) : pageProjects();
  }
  if (head === "piece") return pagePiece(rest[0], rest[1], rest.slice(2).join("/"), query);
  if (head === "new") return pageNewPiece();
  if (head === "trash") return pageTrash();
  if (head === "illustrations") return pageIllustrations();
  if (head === "illustration") return pageIllustration(rest.join("/"));
  if (head === "docs") return pageDocs();
  if (head === "doc") return pageDoc(rest.join("/"));
  return pageMissing("That page does not exist.");
}

/* ---------- boot ---------- */

async function boot() {
  initThemeToggle();
  initShortcuts();
  try {
    manifest = await (await fetch("manifest.json")).json();
  } catch {
    app.replaceChildren(
      el("h1", {}, "Catalog not built"),
      el(
        "p",
        { class: "lead" },
        "manifest.json is missing. Run ",
        el("code", {}, "python scripts/build_catalog.py"),
        " and reload."
      )
    );
    return;
  }
  document.getElementById("generated").textContent = `Generated ${manifest.generated}`;
  window.addEventListener("hashchange", route);
  route();
}

boot();
