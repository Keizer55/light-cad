"""Optional FEAther «Resistencia» panel: opt-in only, never part of validation."""

import importlib.util
import io
import json
import shutil
import subprocess
import threading
from http.client import HTTPConnection
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_serve():
    path = ROOT / "scripts" / "serve_catalog.py"
    spec = importlib.util.spec_from_file_location("lc_serve_catalog_feather", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_catalog_feather_stl_api(tmp_path):
    serve = _load_serve()
    calls = []

    def fake_feather_stl(piece, params, block=None):
        if block == "nope":
            raise serve.RequestError("unknown block 'nope': use one of part", 422)
        calls.append((piece, params, block))
        return f"{piece}-abc123def456.stl", "abc123def456" + "0" * 52, b"solid fake\nendsolid\n"

    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("<html></html>", encoding="utf-8")
    server = serve.make_server("127.0.0.1", 0, site, feather_stl=fake_feather_stl)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:

        def post(path, body, origin=True):
            conn = HTTPConnection("127.0.0.1", port, timeout=5)
            headers = {"Content-Type": "application/json"}
            if origin:
                headers["Origin"] = f"http://127.0.0.1:{port}"
            conn.request("POST", path, body=json.dumps(body), headers=headers)
            response = conn.getresponse()
            data = response.read()
            result = response.status, dict(response.getheaders()), data
            conn.close()
            return result

        status, headers, data = post(
            "/api/feather/stl", {"piece": "calibration-holes", "params": {}}
        )
        assert status == 200
        assert data.startswith(b"solid fake")
        assert headers["Content-Type"] == "model/stl"
        assert 'filename="calibration-holes-abc123def456.stl"' in headers[
            "Content-Disposition"
        ]
        assert headers["X-Light-Cad-Fingerprint"].startswith("abc123def456")
        assert calls == [("calibration-holes", {}, None)]

        body = {"piece": "calibration-holes", "params": {}}
        assert post("/api/feather/stl", {**body, "block": "part"})[0] == 200
        assert calls[-1] == ("calibration-holes", {}, "part")
        status, _, data = post("/api/feather/stl", {**body, "block": "nope"})
        assert status == 422 and "unknown block" in json.loads(data)["error"]
        for bad in (1, None, ["part"], {"a": 1}):
            status, _, data = post("/api/feather/stl", {**body, "block": bad})
            assert status == 400 and json.loads(data)["error"] == "block must be a string"
        assert post("/api/feather/stl", {**body, "block": "part", "extra": 1})[0] == 400
        del calls[1:]

        # Strict body, unknown piece and foreign origin are refused before
        # the worker runs: nothing is exported unless explicitly asked.
        assert post("/api/feather/stl", {"piece": "calibration-holes"})[0] == 400
        assert (
            post(
                "/api/feather/stl",
                {"piece": "calibration-holes", "params": {}, "extra": 1},
            )[0]
            == 400
        )
        assert post("/api/feather/stl", {"piece": "nope", "params": {}})[0] == 404
        assert (
            post(
                "/api/feather/stl",
                {"piece": "calibration-holes", "params": {}},
                origin=False,
            )[0]
            == 403
        )
        assert calls == [("calibration-holes", {}, None)]
    finally:
        server.shutdown()
        server.server_close()


def test_feather_panel_is_opt_in_and_lazy():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "Strength (FEAther, optional)" in app
    assert "Download STL for FEAther" in app
    assert "Open FEAther in a new tab" in app
    # The panel is a collapsed <details> (no `open`) and the iframe is only
    # created by "Show it here": no network until the user opts in.
    panel = app.split("function buildFeatherPanel", 1)[1].split(
        "function buildValidationPanel", 1
    )[0]
    assert 'class: "params-card versions-card feather-card"' in panel
    assert 'open: ""' not in panel
    assert 'showBtn.addEventListener("click"' in panel
    assert 'rel: "noopener noreferrer"' in panel
    assert 'referrerpolicy: "no-referrer"' in panel
    # FEA is not part of validation: no checklist entry, no badge nagging.
    validation = (ROOT / "light_cad" / "validation.py").read_text(encoding="utf-8")
    assert "feather" not in validation.lower()
    assert "resistencia" not in validation.lower()


def _load_worker():
    pytest.importorskip("build123d")
    path = ROOT / "scripts" / "feather_export.py"
    spec = importlib.util.spec_from_file_location("lc_feather_export", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_feather_filename_keeps_only_safe_block_characters(monkeypatch, capsys):
    worker = _load_worker()
    blocks = []

    def fake_export_part(piece, fmt, params, *, block=None):
        blocks.append(block)
        return {"fingerprint": "abc123def456" + "0" * 52, "data": b"x"}

    monkeypatch.setattr(worker, "export_part", fake_export_part)

    def filename(block):
        return worker.build_payload("lamp", {}, block)["filename"]

    assert filename(None) == "lamp-abc123def456.stl"
    assert filename("base_2-top") == "lamp-base_2-top-abc123def456.stl"
    assert filename('../a b"\r\n;é.x') == "lamp-abx-abc123def456.stl"
    assert filename('"/.') == "lamp-abc123def456.stl"

    request = {"piece": "lamp", "params": {}, "block": "top"}
    monkeypatch.setattr(worker.sys, "stdin", io.StringIO(json.dumps(request)))
    assert worker.main() == 0
    assert json.loads(capsys.readouterr().out)["filename"] == "lamp-top-abc123def456.stl"
    assert blocks[-1] == "top"


# Runs the real buildFeatherPanel in node against a minimal DOM stand-in.
PANEL_HARNESS = r"""
const assert = require("assert");
const made = [];
const bodies = [];
function el(tag, attrs = {}, ...children) {
  const kids = children.flat().filter((c) => c != null);
  const node = { tag, attrs, children: kids, on: {}, value: "" };
  node.addEventListener = (name, fn) => (node.on[name] = fn);
  node.append = (...more) => node.children.push(...more);
  made.push(node);
  return node;
}
const fetch = async (url, options) => {
  bodies.push(JSON.parse(options.body));
  return { ok: false, status: 422, json: async () => ({ error: "stop here" }) };
};
PANEL
const params = { values: () => ({}) };
const tags = (tag) => made.filter((node) => node.tag === tag);
const button = (label) => tags("button").find((node) => node.children[0] === label);

(async () => {
  const listeners = {};
  let isolated = null;
  const canvas = { addEventListener: (name, fn) => (listeners[name] = fn) };
  const viewer = { getIsolated: () => isolated };
  const isolate = (name) => { isolated = name; listeners["isolation-changed"](); };

  const panel = buildFeatherPanel({ id: "lamp", blocks: [{ name: "a" }, { name: "b" }] }, params);
  panel.bind(viewer, canvas);
  panel.node.open = true;
  panel.node.on.toggle();
  assert.strictEqual(tags("iframe").length, 0);

  const select = tags("select")[0];
  assert.deepStrictEqual(tags("option").map((o) => o.attrs.value), ["", "a", "b"]);
  const download = button("Download STL for FEAther");
  await download.on.click();
  assert.strictEqual(bodies.length, 0);
  isolate("b");
  assert.strictEqual(select.value, "b");
  isolate(null);
  assert.strictEqual(select.value, "");
  select.value = "a";
  select.on.change();
  isolate("b");
  assert.strictEqual(select.value, "a");
  await download.on.click();
  assert.deepStrictEqual(bodies[0], { piece: "lamp", params: {}, block: "a" });

  const show = button("Show it here");
  show.on.click();
  show.on.click();
  assert.strictEqual(tags("iframe").length, 1);

  made.length = 0;
  buildFeatherPanel({ id: "one", blocks: [{ name: "part" }] }, params);
  assert.strictEqual(tags("select").length, 0);
  await button("Download STL for FEAther").on.click();
  assert.deepStrictEqual(bodies[1], { piece: "one", params: {} });
})().catch((error) => { console.error(error); process.exit(1); });
"""


def test_feather_panel_behaviour(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    body = app.split("function buildFeatherPanel", 1)[1]
    body = body.split("function buildValidationPanel", 1)[0]
    body = body.split("\n/**", 1)[0]
    script = tmp_path / "panel.js"
    script.write_text(
        PANEL_HARNESS.replace("PANEL", "function buildFeatherPanel" + body), encoding="utf-8"
    )
    done = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
