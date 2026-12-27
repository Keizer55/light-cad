/* Local catalog Stock view: hardware and filament inventory (`stock.json`). */

import { el } from "./viewer.js";

const HARDWARE_CATEGORIES = [
  "fastener",
  "insert",
  "magnet",
  "connector",
  "bearing",
  "electronics",
  "other",
];
const CATEGORY_LABELS = {
  fastener: "Fastener",
  insert: "Insert",
  magnet: "Magnet",
  connector: "Connector",
  bearing: "Bearing",
  electronics: "Electronics",
  other: "Other",
};
const STATUSES = ["in_stock", "low", "out"];
const STATUS_LABELS = {
  in_stock: "In stock",
  low: "Low",
  out: "Out",
};
const MAX_MEASURES = 12;

function fold(text) {
  return String(text || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

function safeHttpsUrl(raw) {
  if (typeof raw !== "string" || !/^https:\/\//i.test(raw.trim())) return null;
  try {
    const parsed = new URL(raw.trim());
    return parsed.hostname ? parsed.href : null;
  } catch {
    return null;
  }
}

function validHex(raw) {
  return typeof raw === "string" && /^#[0-9a-fA-F]{6}$/.test(raw.trim())
    ? raw.trim().toLowerCase()
    : "";
}

function formatMeasure(m) {
  const num = Number(m.value_mm);
  const formatted = Number.isInteger(num) ? String(num) : num.toFixed(2).replace(/0+$/, "").replace(/\.$/, "");
  return `${m.what}: ${formatted} mm`;
}

function filterItems(items, state) {
  const tokens = fold(state.query).split(/\s+/).filter(Boolean);
  return items.filter((item) => {
    if (state.status === "available") {
      if (item.retired || item.status === "out") return false;
    } else if (state.status === "out") {
      if (item.retired || item.status !== "out") return false;
    } else if (state.status === "retired") {
      if (!item.retired) return false;
    }
    if (state.kind !== "all" && item.kind !== state.kind) return false;
    if (state.category && (item.kind !== "hardware" || item.category !== state.category)) {
      return false;
    }
    if (tokens.length) {
      const hay = fold(
        [
          item.name,
          item.spec,
          item.category,
          item.material,
          item.brand,
          item.color_name,
          item.notes,
          item.quantity,
          ...(item.measures || []).map((m) => m.what),
        ]
          .filter(Boolean)
          .join(" ")
      );
      if (!tokens.every((token) => hay.includes(token))) return false;
    }
    return true;
  });
}

async function fetchStock() {
  const response = await fetch("/api/stock");
  let data = null;
  try {
    data = await response.json();
  } catch {
    /* handled below */
  }
  if (!response.ok) {
    throw new Error(
      data?.error ||
        `${response.status}: start the catalog with scripts/serve_catalog.py to manage stock`
    );
  }
  return data;
}

export function renderStockPage(appEl, { localApi, buildModalShell, confirmDialog, setActiveNav }) {
  setActiveNav("stock", true);
  document.title = "Stock — light-cad";

  let items = [];
  const state = { kind: "all", category: "", status: "available", query: "" };

  const statusLine = el("p", { class: "params-status muted", role: "status" }, "Loading stock…");
  const listWrap = el("div", { class: "stock-list" });
  const countAll = el("span", { class: "count" }, "0");
  const countHw = el("span", { class: "count" }, "0");
  const countFil = el("span", { class: "count" }, "0");
  const categorySelect = el(
    "select",
    { "aria-label": "Filter by category" },
    el("option", { value: "" }, "All categories"),
    ...HARDWARE_CATEGORIES.map((cat) => el("option", { value: cat }, CATEGORY_LABELS[cat]))
  );
  const statusSelect = el(
    "select",
    { "aria-label": "Filter by status" },
    el("option", { value: "available" }, "Available"),
    el("option", { value: "all" }, "All statuses"),
    el("option", { value: "out" }, "Out of stock"),
    el("option", { value: "retired" }, "Retired")
  );
  const searchInput = el("input", {
    type: "search",
    placeholder: "Search hardware, specs, or filament…",
    "aria-label": "Search stock",
  });

  const kindButtons = new Map();
  const kindGroup = el("div", { class: "seg", role: "group", "aria-label": "Filter by type" });
  for (const [key, label, countNode] of [
    ["all", "All ", countAll],
    ["hardware", "Hardware ", countHw],
    ["filament", "Filaments ", countFil],
  ]) {
    const btn = el(
      "button",
      {
        class: "btn",
        type: "button",
        "aria-pressed": String(state.kind === key),
        onclick: () => {
          state.kind = key;
          if (key === "filament") {
            state.category = "";
            categorySelect.value = "";
          }
          syncTabs();
          draw();
        },
      },
      label,
      countNode
    );
    kindButtons.set(key, btn);
    kindGroup.append(btn);
  }

  function syncTabs() {
    for (const [key, btn] of kindButtons) {
      btn.setAttribute("aria-pressed", String(state.kind === key));
    }
    categorySelect.hidden = state.kind === "filament";
  }

  function updateCounts() {
    const active = items.filter((item) => !item.retired && item.status !== "out");
    const hw = active.filter((item) => item.kind === "hardware").length;
    const fil = active.filter((item) => item.kind === "filament").length;
    countAll.textContent = String(hw + fil);
    countHw.textContent = String(hw);
    countFil.textContent = String(fil);
  }

  async function savePayload(payload) {
    const data = await localApi("/api/stock/save", payload);
    items = data.items || [];
    updateCounts();
    draw();
  }

  async function deleteStock(item) {
    const ok = await confirmDialog({
      title: `Delete “${item.name}”?`,
      message: "This permanently removes the item from stock.json. You can retire it instead to keep history.",
      confirmLabel: "Delete",
      danger: true,
    });
    if (!ok) return;
    try {
      const data = await localApi("/api/stock/delete", { id: item.id });
      items = data.items || [];
      updateCounts();
      draw();
      statusLine.className = "params-status muted";
      statusLine.textContent = `Deleted ${item.name}.`;
    } catch (error) {
      statusLine.className = "params-status error";
      statusLine.textContent = error.message;
    }
  }

  function openItemDialog(existing = null) {
    const editing = existing !== null;
    const { dialog, form, status, close } = buildModalShell(
      editing ? "Edit stock item" : "Add stock item"
    );
    const kindSelect = el(
      "select",
      {},
      el("option", { value: "hardware" }, "Hardware"),
      el("option", { value: "filament" }, "Filament")
    );
    kindSelect.disabled = editing;
    kindSelect.value = existing?.kind || (state.kind === "filament" ? "filament" : "hardware");

    const nameInput = el("input", {
      type: "text",
      required: "",
      maxlength: "120",
      placeholder: "e.g. M3×8 SHCS stainless or Bambu PLA Matte Charcoal",
      value: existing?.name || "",
    });
    const statusInput = el(
      "select",
      {},
      ...STATUSES.map((value) => el("option", { value }, STATUS_LABELS[value]))
    );
    statusInput.value = existing?.status || "in_stock";
    const qtyInput = el("input", {
      type: "text",
      maxlength: "40",
      placeholder: "Optional, e.g. ~50 or 2 spools",
      value: existing?.quantity || "",
    });
    const specInput = el("input", {
      type: "text",
      maxlength: "120",
      placeholder: "Optional, e.g. DIN 912 · A2 or 1.75 mm",
      value: existing?.spec || "",
    });
    const urlInput = el("input", {
      type: "url",
      maxlength: "500",
      placeholder: "https://…",
      value: existing?.url || "",
    });
    const notesInput = el("textarea", {
      rows: "3",
      maxlength: "1000",
      placeholder: "Fit notes, recommended hole diameter, drying notes…",
    });
    notesInput.value = existing?.notes || "";

    // Hardware fields
    const catInput = el(
      "select",
      {},
      ...HARDWARE_CATEGORIES.map((cat) => el("option", { value: cat }, CATEGORY_LABELS[cat]))
    );
    catInput.value = existing?.category || "fastener";
    const measuresRows = el("div", { class: "stock-measure-rows" });

    function addMeasureRow(initial = null) {
      if (measuresRows.children.length >= MAX_MEASURES) return;
      const whatIn = el("input", {
        type: "text",
        maxlength: "80",
        placeholder: "e.g. Actual thickness",
        value: initial?.what || "",
      });
      const valIn = el("input", {
        type: "number",
        step: "any",
        min: "0.001",
        max: "100000",
        placeholder: "mm",
        value: initial?.value_mm != null ? String(initial.value_mm) : "",
      });
      const measIn = el("input", { type: "checkbox" });
      measIn.checked = Boolean(initial?.measured);
      const removeBtn = el("button", { class: "btn", type: "button", "aria-label": "Remove measure" }, "Remove");
      const row = el(
        "div",
        { class: "stock-measure-row" },
        whatIn,
        valIn,
        el("label", { class: "stock-check" }, measIn, el("span", {}, "Calipers")),
        removeBtn
      );
      removeBtn.addEventListener("click", () => row.remove());
      measuresRows.append(row);
    }

    for (const m of existing?.measures || []) addMeasureRow(m);
    const addMeasureBtn = el(
      "button",
      { class: "btn", type: "button", onclick: () => addMeasureRow() },
      "+ Add measure"
    );
    const hwSection = el(
      "div",
      { class: "stock-section" },
      el("label", { class: "modal-field" }, el("span", {}, "Category"), catInput),
      el(
        "div",
        { class: "modal-field" },
        el("span", {}, "Key dimensions (optional — check Calipers if measured)"),
        measuresRows,
        addMeasureBtn
      )
    );

    // Filament fields
    const matInput = el("input", {
      type: "text",
      maxlength: "40",
      placeholder: "e.g. PLA, PLA Matte, PETG, TPU 95A",
      value: existing?.material || "",
    });
    const brandInput = el("input", {
      type: "text",
      maxlength: "60",
      placeholder: "Optional, e.g. Bambu Lab",
      value: existing?.brand || "",
    });
    const colorNameInput = el("input", {
      type: "text",
      maxlength: "40",
      placeholder: "Optional, e.g. Charcoal",
      value: existing?.color_name || "",
    });
    const colorHexInput = el("input", {
      type: "text",
      maxlength: "7",
      placeholder: "#rrggbb",
      value: existing?.color_hex || "",
    });
    const colorPicker = el("input", {
      type: "color",
      "aria-label": "Pick colour",
      value: validHex(existing?.color_hex) || "#9aa7b8",
    });
    colorPicker.addEventListener("input", () => {
      colorHexInput.value = colorPicker.value.toLowerCase();
    });
    colorHexInput.addEventListener("input", () => {
      const hex = validHex(colorHexInput.value);
      if (hex) colorPicker.value = hex;
    });
    const filSection = el(
      "div",
      { class: "stock-section" },
      el("label", { class: "modal-field" }, el("span", {}, "Material"), matInput),
      el("label", { class: "modal-field" }, el("span", {}, "Brand (optional)"), brandInput),
      el(
        "div",
        { class: "stock-color-fields" },
        el("label", { class: "modal-field" }, el("span", {}, "Colour name"), colorNameInput),
        el(
          "label",
          { class: "modal-field" },
          el("span", {}, "Colour hex"),
          el("div", { class: "stock-hex-wrap" }, colorPicker, colorHexInput)
        )
      )
    );

    const retireInput = el("input", { type: "checkbox" });
    retireInput.checked = Boolean(existing?.retired);

    function syncKind() {
      const isHw = kindSelect.value === "hardware";
      hwSection.hidden = !isHw;
      filSection.hidden = isHw;
    }
    kindSelect.addEventListener("change", syncKind);
    syncKind();

    const submitBtn = el(
      "button",
      { class: "btn primary", type: "submit" },
      editing ? "Save changes" : "Add item"
    );
    const cancelBtn = el("button", { class: "btn", type: "button", onclick: close }, "Cancel");

    form.append(
      el("label", { class: "modal-field" }, el("span", {}, "Type"), kindSelect),
      el("label", { class: "modal-field" }, el("span", {}, "Name"), nameInput),
      el(
        "div",
        { class: "stock-grid-2" },
        el("label", { class: "modal-field" }, el("span", {}, "Status"), statusInput),
        el("label", { class: "modal-field" }, el("span", {}, "Quantity (approx.)"), qtyInput)
      ),
      el("label", { class: "modal-field" }, el("span", {}, "Spec / standard"), specInput),
      hwSection,
      filSection,
      el("label", { class: "modal-field" }, el("span", {}, "Notes"), notesInput),
      el("label", { class: "modal-field" }, el("span", {}, "Link (https://, optional)"), urlInput),
      ...(editing
        ? [el("label", { class: "modal-check" }, retireInput, el("span", {}, "Retired (hide from active stock)"))]
        : []),
      status,
      el("div", { class: "modal-actions" }, cancelBtn, submitBtn)
    );

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const kind = kindSelect.value;
      const name = nameInput.value.trim();
      if (!name) {
        status.className = "params-status error";
        status.textContent = "Name is required.";
        nameInput.focus();
        return;
      }
      const payload = {
        name,
        status: statusInput.value,
        quantity: qtyInput.value.trim(),
        spec: specInput.value.trim(),
        notes: notesInput.value.trim(),
        url: urlInput.value.trim(),
      };
      if (editing) {
        payload.id = existing.id;
        payload.retired = retireInput.checked;
      } else {
        payload.kind = kind;
      }
      if (kind === "hardware") {
        payload.category = catInput.value;
        const measures = [];
        for (const row of measuresRows.querySelectorAll(".stock-measure-row")) {
          const [whatEl, valEl, checkEl] = row.querySelectorAll("input");
          const what = whatEl.value.trim();
          const rawVal = valEl.value.trim();
          if (!what && !rawVal) continue;
          const value = Number(rawVal);
          if (!what || !Number.isFinite(value) || value <= 0) {
            status.className = "params-status error";
            status.textContent = "Each measure needs a label and a positive number in mm.";
            return;
          }
          measures.push({ what, value_mm: value, measured: checkEl.checked });
        }
        payload.measures = measures;
      } else {
        const material = matInput.value.trim();
        if (!material) {
          status.className = "params-status error";
          status.textContent = "Material is required for filament items.";
          matInput.focus();
          return;
        }
        payload.material = material;
        payload.brand = brandInput.value.trim();
        payload.color_name = colorNameInput.value.trim();
        payload.color_hex = colorHexInput.value.trim();
      }
      submitBtn.disabled = true;
      status.className = "params-status muted";
      status.textContent = "Saving…";
      try {
        await savePayload(payload);
        close();
        statusLine.className = "params-status muted";
        statusLine.textContent = `Saved ${name}.`;
      } catch (error) {
        status.className = "params-status error";
        status.textContent = error.message;
        submitBtn.disabled = false;
      }
    });
    dialog.showModal();
    nameInput.focus();
  }

  function renderCard(item) {
    const badges = el("div", { class: "stock-badges" });
    if (item.kind === "hardware") {
      badges.append(
        el("span", { class: "badge stock-cat" }, CATEGORY_LABELS[item.category] || item.category)
      );
    } else {
      const mat = el("span", { class: "badge stock-mat" }, item.material);
      badges.append(mat);
      if (item.color_name || validHex(item.color_hex)) {
        const chip = el("span", { class: "badge stock-color-chip" });
        const hex = validHex(item.color_hex);
        if (hex) {
          chip.append(el("span", { class: "stock-swatch", style: `background:${hex}`, "aria-hidden": "true" }));
        }
        chip.append(item.color_name || hex);
        badges.append(chip);
      }
      if (item.brand) badges.append(el("span", { class: "badge" }, item.brand));
    }
    if (item.quantity) badges.append(el("span", { class: "badge stock-mono" }, item.quantity));
    if (item.retired) badges.append(el("span", { class: "badge stock-retired" }, "Retired"));

    const quick = el("div", { class: "stock-status-toggle", role: "group", "aria-label": `Status for ${item.name}` });
    for (const s of STATUSES) {
      const btn = el(
        "button",
        {
          class: `stock-status-btn is-${s}`,
          type: "button",
          "aria-pressed": String(item.status === s),
          onclick: async () => {
            if (item.status === s) return;
            try {
              await savePayload({ id: item.id, status: s });
              statusLine.className = "params-status muted";
              statusLine.textContent = `${item.name}: ${STATUS_LABELS[s]}.`;
            } catch (error) {
              statusLine.className = "params-status error";
              statusLine.textContent = error.message;
            }
          },
        },
        STATUS_LABELS[s]
      );
      quick.append(btn);
    }

    const body = el("div", { class: "stock-card-body" });
    if (item.spec) body.append(el("p", { class: "stock-spec stock-mono" }, item.spec));
    if (item.measures?.length) {
      const ul = el("ul", { class: "stock-measures" });
      for (const m of item.measures) {
        ul.append(
          el(
            "li",
            {},
            el("span", { class: "stock-mono" }, formatMeasure(m)),
            el(
              "span",
              { class: `badge stock-tag ${m.measured ? "is-measured" : "is-nominal"}` },
              m.measured ? "Measured" : "Nominal"
            )
          )
        );
      }
      body.append(ul);
    }
    if (item.notes) body.append(el("p", { class: "stock-notes" }, item.notes));

    const safeUrl = safeHttpsUrl(item.url);
    const actions = el(
      "div",
      { class: "stock-actions" },
      safeUrl
        ? el(
            "a",
            { class: "btn", href: safeUrl, target: "_blank", rel: "noopener noreferrer" },
            "Link ↗"
          )
        : null,
      el("button", { class: "btn", type: "button", onclick: () => openItemDialog(item) }, "Edit"),
      el(
        "button",
        {
          class: "btn",
          type: "button",
          onclick: async () => {
            try {
              await savePayload({ id: item.id, retired: !item.retired });
            } catch (error) {
              statusLine.className = "params-status error";
              statusLine.textContent = error.message;
            }
          },
        },
        item.retired ? "Bring back" : "Retire"
      ),
      el("button", { class: "btn danger", type: "button", onclick: () => deleteStock(item) }, "Delete")
    );

    return el(
      "article",
      { class: `stock-card ${item.retired ? "is-retired" : ""} is-${item.status}` },
      el(
        "div",
        { class: "stock-card-head" },
        el("div", {}, el("h2", { class: "stock-name" }, item.name), badges),
        quick
      ),
      body,
      actions
    );
  }

  function draw() {
    const shown = filterItems(items, state);
    if (!shown.length) {
      listWrap.replaceChildren(
        el(
          "p",
          { class: "muted stock-empty" },
          items.length
            ? "No stock items match your filters."
            : "No stock items yet. Add fasteners, inserts, magnets, connectors, or filaments so agents can prioritize what you already have."
        )
      );
      return;
    }
    listWrap.replaceChildren(...shown.map(renderCard));
  }

  searchInput.addEventListener("input", () => {
    state.query = searchInput.value;
    draw();
  });
  categorySelect.addEventListener("change", () => {
    state.category = categorySelect.value;
    draw();
  });
  statusSelect.addEventListener("change", () => {
    state.status = statusSelect.value;
    draw();
  });

  const addBtn = el("button", { class: "btn primary", type: "button", onclick: () => openItemDialog() }, "Add item");
  const header = el(
    "div",
    { class: "stock-header" },
    el(
      "div",
      {},
      el("h1", {}, "Stock"),
      el("p", { class: "lead" }, "Hardware and filaments you already have on hand, stored in local stock.json.")
    ),
    addBtn
  );
  const toolbar = el(
    "div",
    { class: "stock-toolbar" },
    searchInput,
    kindGroup,
    categorySelect,
    statusSelect
  );
  syncTabs();
  appEl.replaceChildren(header, toolbar, statusLine, listWrap);

  void (async () => {
    try {
      const data = await fetchStock();
      items = data.items || [];
      updateCounts();
      statusLine.textContent = "";
      draw();
    } catch (error) {
      statusLine.className = "params-status error";
      statusLine.textContent = error.message;
      listWrap.replaceChildren();
    }
  })();
}
