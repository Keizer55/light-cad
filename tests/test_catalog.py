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

from tests.pieces import is_private  # noqa: E402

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


@pytest.fixture
def static_site(tmp_path: Path) -> Path:
    """Sitio mínimo en tmp_path para probar serve_catalog sin compilar piezas CAD."""
    out = tmp_path / "site"
    (out / "assets" / "calibration-fit").mkdir(parents=True)
    (out / "index.html").write_text("<!doctype html><title>light-cad</title>", encoding="utf-8")
    (out / "app.js").write_text("// app\n", encoding="utf-8")
    (out / "manifest.json").write_text('{"pieces": [{"id": "calibration-fit"}]}', encoding="utf-8")
    (out / "assets" / "calibration-fit" / "part.glb").write_bytes(b"glTF")
    return out


@pytest.mark.slow
def test_manifest_lists_real_pieces_and_skips_template(manifest):
    ids = [piece["id"] for piece in manifest["pieces"]]
    # Las piezas privadas (en .gitignore) pueden seguir en disco: el catálogo local las muestra,
    # pero la lista que se comprueba es la del repo.
    public = [piece for piece in ids if not is_private(piece)]
    assert public == [
        "calibration-clearance",
        "calibration-fit",
        "calibration-holes",
        "calibration-walls",
        "lamp-truncated-triangle",
        "lens-stand",
    ]
    assert not any(piece.startswith("_") for piece in ids)


@pytest.mark.slow
def test_manifest_piece_entry(manifest):
    lamp = next(p for p in manifest["pieces"] if p["id"] == "lamp-truncated-triangle")
    assert lamp["title"] == "Truncated-triangle lamp"
    assert lamp["description"]
    assert lamp["readme"]
    names = [block["name"] for block in lamp["blocks"]]
    assert names == ["bottom", "plate", "middle", "top"]
    assert [block["color"] for block in lamp["blocks"]][2] == "#ffd166"
    assert [block["alpha"] for block in lamp["blocks"]][2] == pytest.approx(0.45)
    assert len(lamp["renders"]) == 4
    assert len(lamp["renders_dimensioned"]) == 4
    assert [block["name"] for block in lamp["block_renders"]] == [
        "bottom",
        "plate",
        "middle",
        "top",
    ]
    for block in lamp["block_renders"]:
        assert len(block["size_mm"]) == 3
        assert len(block["renders"]) == 4
        assert len(block["renders_dimensioned"]) == 4
    plate = next(p for p in manifest["pieces"] if p["id"] == "calibration-fit")
    assert plate["block_renders"] == []


@pytest.mark.slow
def test_site_has_glb_renders_and_frontend(site, manifest):
    for piece in manifest["pieces"]:
        for block in piece["blocks"]:
            glb = site / block["glb"]
            assert glb.is_file() and glb.stat().st_size > 1000
            assert glb.read_bytes()[:4] == b"glTF"
        for render in piece["renders"] + piece["renders_dimensioned"]:
            assert (site / render).is_file()
        for block in piece["block_renders"]:
            for render in block["renders"] + block["renders_dimensioned"]:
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


@pytest.mark.slow
def test_glb_blocks_land_where_cad_says(site, manifest, built):
    """El GLB visto por especificación (three.js) apila los bloques como el CAD.

    Regresión del bug de 2026-10-26: OCP escribe la traslación de la localización
    sin rotarla, y sin el bake la lámpara salía con middle en z +38 (horizontal)
    en vez de y +38 (vertical). El glTF es Y-up y el CAD Z-up, así que el eje y
    del GLB es el z del CAD y el z del GLB es el y del CAD con el signo cambiado.
    """
    from light_cad.parts import load_module

    for piece in manifest["pieces"]:
        module = load_module(piece["id"])
        blocks = (
            module.assembly() if hasattr(module, "assembly") else {"part": built(piece["id"])}
        )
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


@pytest.mark.slow
def test_site_copies_docs_and_piece_readme(site, manifest):
    doc_paths = [doc["path"] for doc in manifest["docs"]]
    assert "docs/status.md" in doc_paths
    assert "docs/probes/agent-render.md" in doc_paths
    assert all(not doc["path"].startswith("docs/docs/") for doc in manifest["docs"])
    cards = ("Ficha del probe", "Probe card")
    assert all(not doc["title"].startswith(cards) for doc in manifest["docs"])
    assert (site / "docs" / "status.md").is_file()

    lamp = next(p for p in manifest["pieces"] if p["id"] == "lamp-truncated-triangle")
    assert (site / lamp["readme"]).is_file()
    # Las imágenes que el README enlaza viajan al lado del README.
    assert (site / "parts" / "lamp-truncated-triangle" / "boceto.jpg").is_file()


@pytest.mark.slow
def test_readme_assets_do_not_escape_site(site, manifest):
    lamp = next(p for p in manifest["pieces"] if p["id"] == "lamp-truncated-triangle")
    readme = site / lamp["readme"]
    referenced = {img.name for img in readme.parent.iterdir() if img.is_file()}
    assert "README.md" in referenced
    assert len(referenced) > 2


@pytest.mark.slow
def test_every_piece_has_stl_and_step_to_download(site, manifest):
    """El catálogo exporta las descargas él mismo: no depende de projects/*/exports/."""
    for piece in manifest["pieces"]:
        names = sorted(file["name"] for file in piece["downloads"])
        assert names == [f"{piece['id']}.step", f"{piece['id']}.stl"], piece["id"]
        for file in piece["downloads"]:
            assert (site / file["path"]).stat().st_size == file["bytes"] > 0


@pytest.mark.slow
def test_manifest_lists_reference_images(site, manifest):
    """Las imágenes que el README enlaza salen en `references` y están en el sitio."""
    lamp = next(p for p in manifest["pieces"] if p["id"] == "lamp-truncated-triangle")
    references = lamp["references"]
    assert len(references) == 5
    names = [ref["name"] for ref in references]
    assert "boceto.jpg" in names
    assert len(names) == len(set(names)), "sin duplicados"
    for ref in references:
        assert ref["path"] == f"parts/lamp-truncated-triangle/{ref['name']}"
        assert (site / ref["path"]).is_file()

    plate = next(p for p in manifest["pieces"] if p["id"] == "calibration-fit")
    assert plate["references"] == []


def test_copy_readme_keeps_subfolders_on_name_clash(tmp_path):
    """Dos homónimos en carpetas distintas no se pisan: cada uno en la suya."""
    build = load("build_catalog")

    piece = tmp_path / "pieza"
    (piece / "fotos").mkdir(parents=True)
    (piece / "bocetos").mkdir()
    (piece / "fotos" / "foto.jpg").write_bytes(b"foto")
    (piece / "bocetos" / "foto.jpg").write_bytes(b"boceto")
    (piece / "README.md").write_text(
        "# X\n![foto](fotos/foto.jpg)\n![boceto](bocetos/foto.jpg)\n",
        encoding="utf-8",
    )

    dest = tmp_path / "out" / "parts" / "pieza" / "README.md"
    build._copy_readme(piece / "README.md", dest)

    assert (dest.parent / "fotos" / "foto.jpg").read_bytes() == b"foto"
    assert (dest.parent / "bocetos" / "foto.jpg").read_bytes() == b"boceto"


def test_copy_readme_skips_links_outside_piece(tmp_path):
    """Un enlace a fuera de la carpeta no se copia (y no rompe la ruta del site)."""
    build = load("build_catalog")

    outside = tmp_path / "otro.jpg"
    outside.write_bytes(b"fuera")
    piece = tmp_path / "pieza"
    piece.mkdir()
    (piece / "README.md").write_text("# X\n![a](../otro.jpg)\n", encoding="utf-8")

    dest = tmp_path / "out" / "parts" / "pieza" / "README.md"
    build._copy_readme(piece / "README.md", dest)

    assert dest.is_file()
    assert not (dest.parent / "otro.jpg").exists()
    assert list(dest.parent.iterdir()) == [dest]


def _get(port: int, path: str) -> tuple[int, bytes]:
    connection = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def test_server_serves_site_and_refuses_traversal(static_site):
    serve = load("serve_catalog")
    # Sirve el catálogo de tmp, nunca artifacts/web del repo.
    server = serve.make_server("127.0.0.1", 0, static_site)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body = _get(port, "/")
        assert status == 200 and b"light-cad" in body

        status, body = _get(port, "/manifest.json")
        assert status == 200 and json.loads(body)["pieces"]

        status, _ = _get(port, "/assets/calibration-fit/part.glb")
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


def test_server_tells_the_browser_to_revalidate(static_site):
    """El sitio se regenera en el mismo directorio: app.js y el manifiesto no pueden
    quedarse en la caché del navegador, o una reconstrucción no se ve hasta un Ctrl+F5."""
    serve = load("serve_catalog")
    server = serve.make_server("127.0.0.1", 0, static_site)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        connection = HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            connection.request("GET", "/app.js")
            response = connection.getresponse()
            response.read()
            assert response.status == 200
            assert response.getheader("Cache-Control") == "no-cache"
        finally:
            connection.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)


def test_server_only_listens_on_loopback(static_site):
    serve = load("serve_catalog")
    server = serve.make_server("127.0.0.1", 0, static_site)
    try:
        assert server.server_address[0] == "127.0.0.1"
    finally:
        server.server_close()


def test_server_refuses_foreign_host(static_site):
    """Un Host ajeno (web externa con su DNS en 127.0.0.1) recibe 403, no el sitio."""
    serve = load("serve_catalog")
    server = serve.make_server("127.0.0.1", 0, static_site)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for host in ("evil.example", "evil.example:3940", f"127.0.0.1:{port}.evil.example"):
            connection = HTTPConnection("127.0.0.1", port, timeout=10)
            try:
                connection.request("GET", "/", headers={"Host": host})
                response = connection.getresponse()
                assert response.status == 403, f"Host {host} devolvió {response.status}"
                response.read()
            finally:
                connection.close()

        # La cabecera propia sigue funcionando (HTTPConnection la manda solo).
        status, _ = _get(port, "/")
        assert status == 200
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)


def test_server_reports_port_in_use(static_site):
    serve = load("serve_catalog")
    # Simula otra app escuchando en el puerto (Windows necesita EXCLUSIVEADDRUSE
    # para que el bind del servidor falle de verdad).
    import socket

    blocker = socket.socket()
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows only; POSIX bind already fails
        blocker.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    blocker.bind(("127.0.0.1", 0))
    blocker.listen(1)
    port = blocker.getsockname()[1]
    try:
        with pytest.raises(SystemExit) as exit_info:
            serve.make_server("127.0.0.1", port, static_site)
        assert str(port) in str(exit_info.value)
        assert "uso" in str(exit_info.value)
    finally:
        blocker.close()


def test_stale_sources_flags_newer_pieces(tmp_path):
    import os
    import time

    serve = load("serve_catalog")
    site = tmp_path / "out"
    site.mkdir()
    root = tmp_path / "repo"
    (root / "web").mkdir(parents=True)
    (root / "projects" / "pieza").mkdir(parents=True)
    (root / "docs").mkdir()

    now = time.time()
    fresh = root / "web" / "app.js"
    fresh.write_text("// nuevo", encoding="utf-8")
    old = root / "docs" / "status.md"
    old.write_text("viejo", encoding="utf-8")
    # Los binarios de Python no cuentan como fuente.
    (root / "projects" / "pieza" / "__pycache__").mkdir()
    cache = root / "projects" / "pieza" / "__pycache__" / "part.cpython-314.pyc"
    cache.write_bytes(b"\x00")

    manifest = site / "manifest.json"
    manifest.write_text("{}", encoding="utf-8")
    os.utime(manifest, (now, now))
    os.utime(fresh, (now + 10, now + 10))  # posterior al build
    os.utime(old, (now - 10, now - 10))  # anterior al build
    os.utime(cache, (now + 100, now + 100))  # nuevo, pero fuera de SOURCE_DIRS

    assert serve.stale_sources(site, root=root) == [fresh]

    # Sin manifest no hay sitio que comparar.
    assert serve.stale_sources(tmp_path / "no-existe", root=root) == []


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


@pytest.mark.slow
def test_manifest_carries_parameters_dimensions_and_print_log(manifest):
    pieces = {piece["id"]: piece for piece in manifest["pieces"]}
    plate = pieces["calibration-fit"]
    names = {param["name"]: param for param in plate["params"]}
    assert names["PITCH"]["default"] == pytest.approx(5.0)
    assert names["PITCH"]["unit"] == "mm"
    assert names["PITCH"]["min"] < 5.0 < names["PITCH"]["max"]
    assert plate["script"] == "fit.py"  # not the spec_measures.py next to it
    assert plate["status"].startswith("🚧")  # the English "Status" row is read too

    rows = {row["label"]: row for row in plate["dimensions"]["rows"]}
    assert plate["dimensions"]["error"] == ""
    assert rows["Thickness"]["modelled"] == pytest.approx(4.0)
    assert rows["Thickness"]["status"] == "ok"
    assert rows["Hole diameters (modelled)"]["modelled"] is None  # several values, no single one

    assert pieces["calibration-walls"]["prints"]["rows"] == []  # nothing printed: empty state
    assert pieces["calibration-fit"]["prints"]["rows"]  # one logged print
    assert all(piece["dimensions"]["error"] == "" for piece in pieces.values())

