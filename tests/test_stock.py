"""Tests for light_cad.stock, scripts/stock.py, catalog HTTP routes, and backup integration."""

from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
import threading
from http.client import HTTPConnection
from pathlib import Path

import pytest

from light_cad import library_backup as lb
from light_cad import stock

ROOT = Path(__file__).resolve().parents[1]


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(f"lc_{name}", ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_stock_module_is_stdlib_only():
    code = (
        "import sys, light_cad.stock;"
        "print([m for m in ('build123d', 'numpy', 'PIL') if m in sys.modules])"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, check=True
    )
    assert done.stdout.strip() == "[]"


def test_crud_filters_sorting_and_summary(tmp_path):
    store = tmp_path / "stock.json"
    hw1 = stock.save_item(
        {
            "kind": "hardware",
            "name": "M10 nut",
            "category": "fastener",
            "spec": "DIN 934",
            "quantity": "~10",
            "measures": [{"what": "Width across flats", "value_mm": 16.9, "measured": True}],
        },
        stock_file=store,
    )
    hw2 = stock.save_item(
        {
            "kind": "hardware",
            "name": "M2 screw",
            "category": "fastener",
            "status": "low",
            "notes": "Café box",
        },
        stock_file=store,
    )
    hw_out = stock.save_item(
        {"kind": "hardware", "name": "6x2 magnet", "category": "magnet", "status": "out"},
        stock_file=store,
    )
    fil = stock.save_item(
        {
            "kind": "filament",
            "name": "Bambu PLA Matte Charcoal",
            "material": "PLA Matte",
            "brand": "Bambu Lab",
            "color_name": "Charcoal",
            "color_hex": "#2B2D30",
            "quantity": "2 spools",
        },
        stock_file=store,
    )
    assert fil["color_hex"] == "#2b2d30"

    hw_ret = stock.save_item(
        {"kind": "hardware", "name": "Old bolt", "category": "fastener", "retired": True},
        stock_file=store,
    )

    active = stock.list_stock(stock_file=store)
    assert [i["id"] for i in active["items"]] == [hw1["id"], fil["id"], hw2["id"]]
    assert active["counts"] == {
        "hardware": 2,
        "filament": 1,
        "categories": ["fastener"],
        "materials": ["PLA Matte"],
    }

    assert [i["name"] for i in stock.list_stock(stock_file=store, query="cafe")["items"]] == [
        "M2 screw"
    ]
    flats = stock.list_stock(stock_file=store, query="across flats")["items"]
    assert [i["name"] for i in flats] == ["M10 nut"]
    assert [i["id"] for i in stock.list_stock(stock_file=store, material="pla")["items"]] == [
        fil["id"]
    ]
    assert hw_out["id"] in {
        i["id"] for i in stock.list_stock(stock_file=store, include_out=True)["items"]
    }
    assert hw_ret["id"] in {
        i["id"] for i in stock.list_stock(stock_file=store, include_retired=True)["items"]
    }

    # Natural sort within same status & category.
    stock.save_item(
        {"kind": "hardware", "name": "M2 nut", "category": "fastener"},
        stock_file=store,
    )
    same = stock.list_stock(stock_file=store, kind="hardware", category="fastener")["items"]
    assert [i["name"] for i in same[:2]] == ["M2 nut", "M10 nut"]

    # Partial update preserves other fields.
    updated = stock.save_item({"id": hw1["id"], "status": "low"}, stock_file=store)
    assert updated["name"] == "M10 nut" and updated["status"] == "low"
    assert updated["measures"] == hw1["measures"]

    # Markdown output marks measured vs nominal.
    md = stock.format_markdown(active["items"], active["counts"])
    assert "M10 nut" in md and "(measured)" in md and "Bambu PLA Matte Charcoal" in md

    stock.delete_item(hw_out["id"], stock_file=store)
    with pytest.raises(stock.StockError) as err:
        stock.get_item(hw_out["id"], stock_file=store)
    assert err.value.status == 404


def test_batch_is_atomic_and_validation_rejects_bad_inputs(tmp_path):
    store = tmp_path / "stock.json"
    with pytest.raises(stock.StockError):
        stock.save_items(
            [
                {"kind": "hardware", "name": "Good", "category": "fastener"},
                {"kind": "hardware", "name": "Bad", "material": "PLA"},
            ],
            stock_file=store,
        )
    assert not store.exists()

    created = stock.save_item(
        {"kind": "hardware", "name": "Insert", "category": "insert"},
        stock_file=store,
    )
    bad_cases = [
        {"kind": "other", "name": "x"},
        {"kind": "hardware", "name": ""},
        {"kind": "hardware", "name": "x", "category": "unknown"},
        {"kind": "hardware", "name": "x", "status": "maybe"},
        {"kind": "hardware", "name": "x", "url": "http://example.com"},
        {"kind": "hardware", "name": "x", "url": "javascript:alert(1)"},
        {"kind": "hardware", "name": "x", "brand": "Bambu"},
        {"kind": "hardware", "name": "x", "measures": [{"what": "a", "value_mm": True}]},
        {"kind": "hardware", "name": "x", "measures": [{"what": "a", "value_mm": -1}]},
        {
            "kind": "hardware",
            "name": "x",
            "measures": [
                {"what": "OD", "value_mm": 4.2},
                {"what": "od", "value_mm": 4.3},
            ],
        },
        {"kind": "filament", "name": "x"},
        {"kind": "filament", "name": "x", "material": "PLA", "category": "fastener"},
        {"kind": "filament", "name": "x", "material": "PLA", "color_hex": "red"},
        {"id": created["id"], "kind": "filament"},
        {"kind": "hardware", "name": "x", "extra_field": 1},
    ]
    for case in bad_cases:
        with pytest.raises(stock.StockError):
            stock.save_item(case, stock_file=store)
    all_rows = stock.list_stock(stock_file=store, include_out=True, include_retired=True)["items"]
    assert len(all_rows) == 1


def test_symlink_refused(tmp_path, monkeypatch):
    store = tmp_path / "stock.json"
    monkeypatch.setattr(Path, "is_symlink", lambda p: p == store)
    with pytest.raises(stock.StockError):
        stock.list_stock(stock_file=store)
    with pytest.raises(stock.StockError):
        stock.save_item({"kind": "hardware", "name": "x"}, stock_file=store)


def test_cli_end_to_end(tmp_path, capsys):
    cli = _load_script("stock")
    store = tmp_path / "stock.json"
    assert (
        cli.main(
            [
                "--file",
                str(store),
                "add",
                "--kind",
                "hardware",
                "--name",
                "M3x8 SHCS",
                "--category",
                "fastener",
                "--measure",
                "head dia=5.5:measured",
                "--measure",
                "length=8:nominal",
            ]
        )
        == 0
    )
    created = json.loads(capsys.readouterr().out)
    assert created["measures"][0]["measured"] is True
    assert created["measures"][1]["measured"] is False

    assert cli.main(["--file", str(store), "list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["items"]) == 1

    assert cli.main(["--file", str(store), "summary"]) == 0
    assert "1 hardware (fastener)" in capsys.readouterr().out

    assert cli.main(["--file", str(store), "update", created["id"], "--status", "low"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "low"

    assert cli.main(["--file", str(store), "delete", created["id"]]) == 0
    assert json.loads(capsys.readouterr().out)["deleted"] == created["id"]
    assert cli.main(["--file", str(store), "summary", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["hardware"] == 0


def test_serve_catalog_stock_routes_and_defenses(tmp_path):
    serve = _load_script("serve_catalog")
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("ok", encoding="utf-8")
    store = tmp_path / "stock.json"

    server = serve.make_server(
        "127.0.0.1",
        0,
        site,
        list_stock_fn=lambda query=None: serve.run_list_stock(query, stock_file=store),
        save_stock_fn=lambda req: serve.run_save_stock(req, stock_file=store),
        delete_stock_fn=lambda req: serve.run_delete_stock(req, stock_file=store),
    )
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    own = f"http://127.0.0.1:{port}"
    try:
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        # Foreign origin refused
        conn.request(
            "POST",
            "/api/stock/save",
            body=json.dumps({"kind": "hardware", "name": "Nope"}),
            headers={"Origin": "https://evil.example", "Content-Type": "application/json"},
        )
        assert conn.getresponse().status == 403
        conn.close()

        # Cross-site Sec-Fetch-Site refused
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/api/stock", headers={"Sec-Fetch-Site": "cross-site"})
        assert conn.getresponse().status == 403
        conn.close()

        # Valid save
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request(
            "POST",
            "/api/stock/save",
            body=json.dumps({"kind": "filament", "name": "PETG Black", "material": "PETG"}),
            headers={
                "Origin": own,
                "Sec-Fetch-Site": "same-origin",
                "Content-Type": "application/json",
            },
        )
        res = conn.getresponse()
        data = json.loads(res.read())
        assert res.status == 200 and len(data["saved"]) == 1
        item_id = data["saved"][0]["id"]
        conn.close()

        # Valid GET
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/api/stock?kind=filament", headers={"Sec-Fetch-Site": "same-origin"})
        res = conn.getresponse()
        listed = json.loads(res.read())
        assert res.status == 200 and [i["id"] for i in listed["items"]] == [item_id]
        conn.close()

        # Valid delete
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request(
            "POST",
            "/api/stock/delete",
            body=json.dumps({"id": item_id}),
            headers={
                "Origin": own,
                "Sec-Fetch-Site": "same-origin",
                "Content-Type": "application/json",
            },
        )
        res = conn.getresponse()
        assert res.status == 200 and json.loads(res.read())["items"] == []
        conn.close()
    finally:
        server.shutdown()
        server.server_close()


def test_library_backup_round_trip_with_stock(tmp_path):
    src = tmp_path / "src"
    (src / "projects" / "box").mkdir(parents=True)
    (src / "projects" / "box" / "part.py").write_text("def build():\n    return None\n")
    src_stock = src / "stock.json"
    stock.save_item(
        {"kind": "hardware", "name": "M3 insert", "category": "insert"},
        stock_file=src_stock,
    )

    buf = io.BytesIO()
    lb.export_library(
        buf,
        projects_dir=src / "projects",
        versions_dir=src / "versions",
        tests_dir=src / "tests",
    )
    zipped = buf.getvalue()

    dst = tmp_path / "dst"
    (dst / "projects").mkdir(parents=True)
    dst_stock = dst / "stock.json"
    # Existing item must be kept when restoring (append-only).
    stock.save_item(
        {"kind": "filament", "name": "Existing PLA", "material": "PLA"},
        stock_file=dst_stock,
    )
    preview = lb.inspect_backup(
        io.BytesIO(zipped),
        projects_dir=dst / "projects",
        versions_dir=dst / "versions",
        tests_dir=dst / "tests",
    )
    assert preview["stock"] == {"action": "appended", "count": 1, "skipped": 0}
    assert len(stock.list_stock(stock_file=dst_stock)["items"]) == 1

    plan = lb.restore_library(
        io.BytesIO(zipped),
        projects_dir=dst / "projects",
        versions_dir=dst / "versions",
        tests_dir=dst / "tests",
    )
    assert plan["stock"]["count"] == 1
    names = {i["name"] for i in stock.list_stock(stock_file=dst_stock)["items"]}
    assert names == {"Existing PLA", "M3 insert"}
