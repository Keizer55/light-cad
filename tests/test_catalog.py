"""scripts/build_catalog.py y scripts/serve_catalog.py sin tocar estado real.

Todo lo generado va a tmp_path; los STL/STEP, los docs y artifacts/ solo se leen.
"""

import importlib.util
import json
import struct
import threading
from http.client import HTTPConnection
from pathlib import Path

import pytest

pytest.importorskip("build123d")

ROOT = Path(__file__).resolve().parents[1]

# La malla del GLB es a 0.01 mm y bounding_box() puede añadir la tolerancia de la
# forma: holgura para ruido de malla, no para un fallo de posicionamiento (que se
# mueve en decenas de mm).
GLB_POSITION_TOLERANCE = 0.5  # mm


def load(script: str):
    spec = importlib.util.spec_from_file_location(f"lc_{script}", ROOT / "scripts" / f"{script}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def site(tmp_path_factory) -> Path:
    """El catálogo entero, construido una vez en una carpeta temporal."""
    out = tmp_path_factory.mktemp("catalog")
    load("build_catalog").build_catalog(out)
    return out


@pytest.fixture(scope="session")
def manifest(site: Path) -> dict:
    return json.loads((site / "manifest.json").read_text(encoding="utf-8"))


def test_manifest_lists_real_pieces_and_skips_template(manifest):
    ids = [piece["id"] for piece in manifest["pieces"]]
    assert ids == ["example-box", "lamp-truncated-triangle"]
    assert not any(piece.startswith("_") for piece in ids)


def test_manifest_piece_entry(manifest):
    lamp = manifest["pieces"][1]
    assert lamp["title"] == "Lámpara de triángulo truncado"
    assert lamp["description"]
    assert lamp["readme"]
    names = [block["name"] for block in lamp["blocks"]]
    assert names == ["bottom", "middle", "top"]
    assert [block["color"] for block in lamp["blocks"]][1] == "#ffd166"
    assert [block["alpha"] for block in lamp["blocks"]][1] == pytest.approx(0.45)
    assert len(lamp["renders"]) == 4


def test_site_has_glb_renders_and_frontend(site, manifest):
    for piece in manifest["pieces"]:
        for block in piece["blocks"]:
            glb = site / block["glb"]
            assert glb.is_file() and glb.stat().st_size > 1000
            assert glb.read_bytes()[:4] == b"glTF"
        for render in piece["renders"]:
            assert (site / render).is_file()
    for name in ("index.html", "app.js", "styles.css", "manifest.json"):
        assert (site / name).is_file()


def _glb_world_box(path: Path) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """AABB en mundo (mm) de un GLB con un solo nodo, como lo verá three.js.

    Aplica la rotación del nodo a las esquinas del accessor POSITION (glTF en metros).
    """
    data = path.read_bytes()
    assert data[:4] == b"glTF"
    json_length = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20 : 20 + json_length])

    assert len(gltf["nodes"]) == 1, "el bake debe dejar un único nodo sin jerarquía"
    node = gltf["nodes"][0]
    assert "translation" not in node, (
        "el nodo lleva traslación: la localización no se horneó y el bloque "
        "saldría desplazado en el marco rotado (bug medido 2026-10-26)"
    )
    qx, qy, qz, qw = node.get("rotation", [0, 0, 0, 1])

    corners = []
    for primitive in gltf["meshes"][0]["primitives"]:
        accessor = gltf["accessors"][primitive["attributes"]["POSITION"]]
        lo, hi = accessor["min"], accessor["max"]
        for x in (lo[0], hi[0]):
            for y in (lo[1], hi[1]):
                for z in (lo[2], hi[2]):
                    # Rotación por cuaternión (x, y, z, w).
                    ix = qw * x + qy * z - qz * y
                    iy = qw * y + qz * x - qx * z
                    iz = qw * z + qx * y - qy * x
                    iw = -qx * x - qy * y - qz * z
                    corners.append(
                        (
                            ix * qw + iw * -qx + iy * -qz - iz * -qy,
                            iy * qw + iw * -qy + iz * -qx - ix * -qz,
                            iz * qw + iw * -qz + ix * -qy - iy * -qx,
                        )
                    )
    lo_mm = tuple(min(corner[i] for corner in corners) * 1000 for i in range(3))
    hi_mm = tuple(max(corner[i] for corner in corners) * 1000 for i in range(3))
    return lo_mm, hi_mm


def test_glb_blocks_land_where_cad_says(site, manifest):
    """El GLB visto por especificación (three.js) apila los bloques como el CAD.

    Regresión del bug de 2026-10-26: OCP escribe la traslación de la localización
    sin rotarla, y sin el bake la lámpara salía con middle en z +38 (horizontal)
    en vez de y +38 (vertical). El glTF es Y-up y el CAD Z-up, así que el eje y
    del GLB es el z del CAD y el z del GLB es el y del CAD con el signo cambiado.
    """
    from common.parts import load_module

    for piece in manifest["pieces"]:
        module = load_module(piece["id"])
        blocks = module.assembly() if hasattr(module, "assembly") else {"part": module.build()}
        entries = {block["name"]: block for block in piece["blocks"]}
        assert len(entries) == len(blocks)
        for name, shape in blocks.items():
            bbox = shape.bounding_box()
            lo_mm, hi_mm = _glb_world_box(site / entries[name]["glb"])
            # (lo del GLB, hi del GLB) contra los ejes del CAD reordenados.
            expected = (
                bbox.min.X,  # x
                bbox.min.Z,  # y del GLB = z del CAD
                -bbox.max.Y,  # z del GLB = -y del CAD
                bbox.max.X,
                bbox.max.Z,
                -bbox.min.Y,
            )
            for got, want, axis in zip((*lo_mm, *hi_mm), expected, "xyzxyz", strict=True):
                assert got == pytest.approx(want, abs=GLB_POSITION_TOLERANCE), (
                    f"{piece['id']}/{name}: eje {axis} del GLB en {got:.1f} mm, "
                    f"el CAD dice {want:.1f} mm"
                )


def test_site_copies_docs_and_piece_readme(site, manifest):
    doc_paths = [doc["path"] for doc in manifest["docs"]]
    assert "docs/status.md" in doc_paths
    assert "docs/probes/agent-render.md" in doc_paths
    assert all(not doc["path"].startswith("docs/docs/") for doc in manifest["docs"])
    assert all(not doc["title"].startswith("Ficha del probe") for doc in manifest["docs"])
    assert (site / "docs" / "status.md").is_file()

    lamp = manifest["pieces"][1]
    assert (site / lamp["readme"]).is_file()
    # Las imágenes que el README enlaza viajan al lado del README.
    assert (site / "parts" / "lamp-truncated-triangle" / "boceto.jpg").is_file()


def test_readme_assets_do_not_escape_site(site, manifest):
    readme = site / manifest["pieces"][1]["readme"]
    referenced = {img.name for img in readme.parent.iterdir() if img.is_file()}
    assert "README.md" in referenced
    assert len(referenced) > 2


def _get(port: int, path: str) -> tuple[int, bytes]:
    connection = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def test_server_serves_site_and_refuses_traversal(site, tmp_path):
    serve = load("serve_catalog")
    # Sirve el catálogo de tmp, nunca artifacts/web del repo.
    server = serve.make_server("127.0.0.1", 0, site)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body = _get(port, "/")
        assert status == 200 and b"light-cad" in body

        status, body = _get(port, "/manifest.json")
        assert status == 200 and json.loads(body)["pieces"]

        status, _ = _get(port, "/assets/example-box/part.glb")
        assert status == 200

        # El handler estático no escapa de la carpeta servida.
        for path in ("/../CLAUDE.md", "/%2e%2e/CLAUDE.md", "/..%2f..%2fCLAUDE.md"):
            status, body = _get(port, path)
            assert status == 404, f"{path} devolvió {status}"
            assert b"def load_module" not in body
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)


def test_server_only_listens_on_loopback(site, tmp_path):
    serve = load("serve_catalog")
    server = serve.make_server("127.0.0.1", 0, site)
    try:
        assert server.server_address[0] == "127.0.0.1"
    finally:
        server.server_close()


def test_main_refuses_non_loopback(monkeypatch, capsys):
    serve = load("serve_catalog")
    monkeypatch.setattr("sys.argv", ["serve_catalog.py", "--host", "0.0.0.0"])
    with pytest.raises(SystemExit) as exit_info:
        serve.main()
    assert "localhost" in str(exit_info.value)


def test_ensure_site_builds_when_missing(monkeypatch, tmp_path):
    serve = load("serve_catalog")
    calls = []
    fake_out = tmp_path / "web"
    monkeypatch.setattr(serve, "SITE", fake_out)
    monkeypatch.setattr(
        serve,
        "_build_catalog",
        lambda out: calls.append(out) or out.mkdir(parents=True, exist_ok=True),
    )

    assert serve.ensure_site() == fake_out
    assert calls == [fake_out]

    # Con manifest ya construido no vuelve a construir.
    (fake_out / "manifest.json").write_text("{}", encoding="utf-8")
    serve.ensure_site()
    assert calls == [fake_out]

    # --rebuild fuerza la reconstrucción.
    serve.ensure_site(rebuild=True)
    assert calls == [fake_out, fake_out]
