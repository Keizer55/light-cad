"""Parameter discovery, overrides and the catalog's POST /api/regenerate.

Everything generated goes to tmp_path; the part scripts and projects/*/exports/ are only read.
"""

import hashlib
import importlib.util
import json
import threading
from http.client import HTTPConnection

import pytest

pytest.importorskip("build123d")

from light_cad import spec  # noqa: E402
from light_cad.parts import (  # noqa: E402
    ROOT,
    RequestError,
    _params_from_source,
    discover_params,
    load_module,
    validate_request,
)
from tests.pieces import public_piece_ids  # noqa: E402

PIECE = "calibration-fit"


def load_script(name: str):
    path = ROOT / "scripts" / f"{name}.py"
    module_spec = importlib.util.spec_from_file_location(f"lc_{name}", path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return module


# ---------- discovery ----------


def test_discovers_only_numeric_uppercase_literals():
    source = (
        "import math\n"
        "WIDTH = 15.5  # mm, total width\n"
        "COUNT = 5  # slots per face\n"
        "NEGATIVE = -2.0  # mm, offset\n"
        "NAME = 'box'  # base name\n"
        "FLAG = True  # not a number\n"
        "DERIVED = WIDTH * 2  # mm, computed\n"
        "lower = 3.0  # mm, not uppercase\n"
        "_PRIVATE = 1.0  # mm, private\n"
        "BARE = 2.5\n"
    )
    found = {param.name: param for param in _params_from_source(source)}
    assert list(found) == ["WIDTH", "COUNT", "NEGATIVE", "BARE"]
    assert (found["WIDTH"].unit, found["WIDTH"].description) == ("mm", "total width")
    assert found["WIDTH"].integer is False
    assert found["COUNT"].integer is True
    assert (found["COUNT"].unit, found["COUNT"].description) == ("", "slots per face")
    assert found["NEGATIVE"].default == -2.0
    assert found["BARE"].description == ""


def test_bounds_are_a_tenth_to_ten_times_the_default():
    found = {p.name: p for p in discover_params(PIECE)}
    width = found["WIDTH"]
    assert (width.minimum, width.maximum) == (0.8, 80.0)
    count = {p.name: p for p in discover_params("lamp-truncated-triangle")}["SLOTS_PER_FACE"]
    assert (count.minimum, count.maximum) == (1.0, 50.0)


def test_parameters_are_discovered_from_the_piece_script():
    found = {param.name: param for param in discover_params(PIECE)}
    assert found["PITCH"].default == pytest.approx(5.0)
    assert found["PITCH"].unit == "mm"
    assert "NAME" not in found  # a string
    assert "LENGTH" not in found  # derived from other constants


def test_every_piece_with_a_script_has_parameters():
    for piece in public_piece_ids():
        assert discover_params(piece), piece


# ---------- overrides ----------


def test_overrides_recompute_derived_constants_and_do_not_touch_the_script():
    script = ROOT / "projects" / PIECE / "fit.py"
    before = hashlib.sha256(script.read_bytes()).hexdigest()
    default = load_module(PIECE)
    custom = load_module(PIECE, overrides={"PITCH": 6.0})
    assert default.LENGTH == pytest.approx(58.0)
    assert custom.LENGTH == pytest.approx(68.0)  # derived constant follows
    assert custom.build().is_valid
    assert hashlib.sha256(script.read_bytes()).hexdigest() == before
    # The default load did not leak the override.
    assert load_module(PIECE).LENGTH == pytest.approx(58.0)


def test_override_of_a_name_that_is_not_a_parameter_is_an_error():
    with pytest.raises(ValueError):
        load_module(PIECE, overrides={"LENGTH": 2.0})  # derived, not a parameter
    with pytest.raises(ValueError):
        load_module(PIECE, overrides={"__name__": 1.0})


# ---------- validation ----------


@pytest.mark.parametrize(
    ("piece", "params", "status"),
    [
        ("nope", {}, 404),
        ("../calibration-fit", {}, 404),
        ("calibration-fit/", {}, 404),
        ("_template", {}, 404),
        (None, {}, 400),
        (PIECE, [], 400),
        (PIECE, {"EVIL": 1}, 400),
        (PIECE, {"LENGTH": 1.0}, 400),  # derived constant
        (PIECE, {"__import__": 1}, 400),
        (PIECE, {"PITCH": "0.4"}, 400),
        (PIECE, {"PITCH": "__import__('os')"}, 400),
        (PIECE, {"PITCH": None}, 400),
        (PIECE, {"PITCH": True}, 400),
        (PIECE, {"PITCH": [0.4]}, 400),
        (PIECE, {"PITCH": float("nan")}, 400),
        (PIECE, {"PITCH": float("inf")}, 400),
        (PIECE, {"PITCH": 10**400}, 400),  # too large for a float
        (PIECE, {"PITCH": 51}, 422),
        (PIECE, {"WIDTH": 0}, 422),
        (PIECE, {"WIDTH": -3}, 422),
        (PIECE, {"WIDTH": 1e9}, 422),
        (PIECE, {"END_MARGIN": -0.1}, 422),
        ("lamp-truncated-triangle", {"SLOTS_PER_FACE": 2.5}, 400),
        ("lamp-truncated-triangle", {"SLOTS_PER_FACE": 51}, 422),
    ],
)
def test_validate_request_rejects(piece, params, status):
    with pytest.raises(RequestError) as error:
        validate_request(piece, params)
    assert error.value.status == status


def test_validate_request_normalises():
    piece, params = validate_request(PIECE, {"PITCH": 6.0, "WIDTH": 8.0, "THICKNESS": 5})
    assert piece == PIECE
    assert params == {"PITCH": 6.0, "THICKNESS": 5.0}  # WIDTH equals its default
    assert isinstance(params["THICKNESS"], float)
    _, whole = validate_request("lamp-truncated-triangle", {"SLOTS_PER_FACE": 4.0})
    assert whole == {"SLOTS_PER_FACE": 4} and isinstance(whole["SLOTS_PER_FACE"], int)


# ---------- the HTTP endpoint ----------


@pytest.fixture
def api(tmp_path):
    """A server over an empty tmp site whose regenerate hook only records its calls."""
    serve = load_script("serve_catalog")
    calls = []

    def fake(piece, params, regen_dir):
        calls.append((piece, params, regen_dir))
        return {"piece": piece, "params": params, "blocks": [], "stl": "x", "dimensions": {}}

    site = tmp_path / "site"
    site.mkdir()
    server = serve.make_server("127.0.0.1", 0, site, regenerate=fake)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def post(body=None, headers=None, raw=None, path="/api/regenerate", method="POST"):
        payload = raw if raw is not None else json.dumps(body).encode()
        sent = {
            "Origin": f"http://127.0.0.1:{port}",
            "Content-Type": "application/json",
            "Content-Length": str(len(payload)),
        }
        sent.update(headers or {})
        sent = {key: value for key, value in sent.items() if value is not None}
        connection = HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            connection.request(method, path, body=payload, headers=sent)
            response = connection.getresponse()
            return response.status, response.read(), dict(response.getheaders())
        finally:
            connection.close()

    yield post, calls, port, site
    server.shutdown()
    server.server_close()
    thread.join(timeout=10)


GOOD = {"piece": PIECE, "params": {"PITCH": 6.0}}


def test_endpoint_accepts_a_valid_request_from_its_own_origin(api):
    post, calls, port, site = api
    status, body, headers = post(GOOD)
    assert status == 200
    assert json.loads(body)["params"] == {"PITCH": 6.0}
    assert calls == [(PIECE, {"PITCH": 6.0}, site / "regen")]
    assert not any(key.lower().startswith("access-control") for key in headers)
    # localhost is the same site as 127.0.0.1 for this server.
    status, _, _ = post(
        GOOD, headers={"Origin": f"http://localhost:{port}", "Host": f"localhost:{port}"}
    )
    assert status == 200


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Origin": "http://127.0.0.1:1"},  # another local port is another site
        {"Origin": "http://127.0.0.1"},
        {"Origin": "null"},
        {"Origin": ""},
        {"Origin": None},  # header absent
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
        {"Host": "evil.example"},
        {"Host": "evil.example:3940"},
    ],
)
def test_endpoint_refuses_foreign_origin_or_host(api, headers):
    post, calls, *_ = api
    status, _, _ = post(GOOD, headers=headers)
    assert status == 403
    assert calls == []


def test_endpoint_refuses_a_foreign_host_even_with_our_origin(api):
    post, calls, port, _ = api
    status, _, _ = post(GOOD, headers={"Host": f"127.0.0.1:{port}.evil.example"})
    assert status == 403 and calls == []


@pytest.mark.parametrize(
    ("kwargs", "status"),
    [
        ({"headers": {"Content-Type": "text/plain"}}, 415),  # what a no-preflight form sends
        ({"headers": {"Content-Type": "application/x-www-form-urlencoded"}}, 415),
        ({"headers": {"Content-Type": None}}, 415),
        ({"raw": b"not json"}, 400),
        ({"raw": b"\xff\xfe"}, 400),
        ({"raw": b'{"piece": "x", "params": {"A": NaN}}'}, 404),
        ({"raw": b'{"piece": "' + PIECE.encode() + b'", "params": {"WIDTH": NaN}}'}, 400),
        ({"raw": b"[]"}, 400),
        ({"raw": b""}, 413),
        ({"raw": b"{" + b" " * 5000 + b"}"}, 413),
        ({"body": {"piece": PIECE}}, 400),
        ({"body": {"piece": PIECE, "params": {}, "extra": 1}}, 400),
        ({"body": {"piece": "nope", "params": {}}}, 404),
        ({"body": {"piece": "../../etc", "params": {}}}, 404),
        ({"body": {"piece": PIECE, "params": {"EVIL": 1}}}, 400),
        ({"body": {"piece": PIECE, "params": {"PITCH": "0.4"}}}, 400),
        ({"body": {"piece": PIECE, "params": {"PITCH": True}}}, 400),
        ({"body": {"piece": PIECE, "params": {"PITCH": 99}}}, 422),
    ],
)
def test_endpoint_rejects_bad_requests(api, kwargs, status):
    post, calls, *_ = api
    got, _, _ = post(**kwargs)
    assert got == status
    assert calls == []


def test_endpoint_needs_content_length_and_the_right_path_and_method(api):
    post, calls, *_ = api
    assert post(GOOD, headers={"Content-Length": "abc"})[0] == 411
    assert post(GOOD, path="/api/other")[0] == 404
    assert post(GOOD, path="/api/regenerate?x=1")[0] == 404
    assert post(GOOD, method="PUT")[0] == 501
    assert post(GOOD, method="OPTIONS")[0] == 501  # no CORS preflight answer
    assert post(GOOD, method="GET")[0] == 404  # GET on the API path is just a missing file
    assert calls == []


def test_endpoint_refuses_a_second_rebuild_while_one_runs(tmp_path):
    serve = load_script("serve_catalog")
    entered, release = threading.Event(), threading.Event()

    def slow(piece, params, regen_dir):
        entered.set()
        release.wait(10)
        return {"piece": piece}

    server = serve.make_server("127.0.0.1", 0, tmp_path, regenerate=slow)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    statuses = []

    def send():
        connection = HTTPConnection("127.0.0.1", port, timeout=15)
        payload = json.dumps(GOOD).encode()
        connection.request(
            "POST",
            "/api/regenerate",
            body=payload,
            headers={
                "Origin": f"http://127.0.0.1:{port}",
                "Content-Type": "application/json",
                "Content-Length": str(len(payload)),
            },
        )
        response = connection.getresponse()
        response.read()
        statuses.append(response.status)
        connection.close()

    try:
        first = threading.Thread(target=send)
        first.start()
        assert entered.wait(10)
        send()  # while the first one holds the lock
        release.set()
        first.join(timeout=15)
    finally:
        release.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)
    assert sorted(statuses) == [200, 429]


# ---------- the real rebuild, in a subprocess ----------


def test_regeneration_builds_in_a_subprocess_under_the_given_folder(tmp_path):
    serve = load_script("serve_catalog")
    exports = ROOT / "projects" / PIECE / "exports"
    before = sorted(path.name for path in exports.glob("*")) if exports.is_dir() else []
    scripts_before = {
        path: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (ROOT / "projects" / PIECE).glob("*.py")
    }

    result = serve.run_regeneration(PIECE, {"PITCH": 6.0}, tmp_path / "regen")

    assert result["params"] == {"PITCH": 6.0}
    assert result["blocks"][0]["glb"].startswith(f"regen/{PIECE}/")
    for rel in (result["blocks"][0]["glb"], result["stl"]):
        assert (tmp_path / rel).is_file()
    rows = {row["label"]: row for row in result["dimensions"]["rows"]}
    pitch = rows["Hole pitch"]
    assert pitch["modelled"] == pytest.approx(6.0, abs=0.001)
    assert pitch["status"] == "off"  # specified 5.0 +/- 0.2
    assert rows["Thickness"]["status"] == "ok"

    # A repeat is answered from the folder.
    assert serve.run_regeneration(PIECE, {"PITCH": 6.0}, tmp_path / "regen") == result

    after = sorted(path.name for path in exports.glob("*")) if exports.is_dir() else []
    assert after == before
    assert scripts_before == {
        path: hashlib.sha256(path.read_bytes()).hexdigest() for path in scripts_before
    }


def test_regeneration_reports_a_model_that_does_not_build(tmp_path):
    serve = load_script("serve_catalog")
    # Inside the bounds, but the holes no longer fit the plate.
    with pytest.raises(RequestError) as error:
        serve.run_regeneration(PIECE, {"FIRST_DIAMETER": 9.0}, tmp_path / "regen")
    assert error.value.status == 422
    assert not list((tmp_path / "regen").glob("*/*"))  # nothing half-written is kept


# ---------- README spec and print log ----------

README = """# Piece

## Critical measures

| Measure | Value (mm) | Tolerance (mm) | Why |
| --- | --- | --- | --- |
| Width | 15.5 | ± 0.2 | fixed |
| Hole | Ø1.7 | ± 0,05 | grip |
| Pitch | 1.0, 1.1 … 2.0 | ± 0.001 | experiment |
| Free | 3 | the value under test | tbd |
| Not measured | 9 | ± 1 | tbd |

## Prints

| Date | Commit | Material | Measured | Result |
| --- | --- | --- | --- | --- |
| | | | | |
"""


def test_critical_rows_parse_value_and_tolerance():
    rows = {row["label"]: row for row in spec.critical_rows(README)}
    assert (rows["Width"]["specified"], rows["Width"]["tol"]) == (15.5, 0.2)
    assert (rows["Hole"]["specified"], rows["Hole"]["tol"]) == (1.7, 0.05)
    assert rows["Pitch"]["specified"] is None  # several numbers: no single value to compare
    assert rows["Free"]["tol"] is None


def test_compare_gives_a_verdict_only_where_there_is_something_to_compare():
    rows = spec.critical_rows(README)
    measured = {"Width": 15.6, "Hole": 1.8, "Pitch": 5.0, "Free": 3.1}
    by_label = {row["label"]: row for row in spec.compare(rows, measured)}
    assert by_label["Width"]["status"] == "ok"
    assert by_label["Hole"]["status"] == "off" and by_label["Hole"]["delta"] == pytest.approx(0.1)
    assert by_label["Pitch"]["status"] == "info"
    assert by_label["Free"]["status"] == "info"
    assert by_label["Not measured"]["status"] is None
    assert by_label["Not measured"]["modelled"] is None  # nothing is invented
    assert spec.unmatched(rows, {"Width": 1, "Typo": 2}) == ["Typo"]


def test_print_log_empty_and_filled():
    assert spec.print_log(README) == {
        "columns": ["Date", "Commit", "Material", "Measured", "Result"],
        "rows": [],
    }
    filled = README.replace("| | | | | |", "| 2026-11-02 | abc | PLA | 1.4 | fits |")
    assert spec.print_log(filled)["rows"] == [["2026-11-02", "abc", "PLA", "1.4", "fits"]]
    assert spec.print_log("# No tables here") is None


# Building the threaded coupon is slow-tier (see test_calibration_thread.py), so only
# its modelled-measures check is deselected from the fast subset.
PIECE_PARAMS = [
    pytest.param(
        piece,
        marks=pytest.mark.slow if piece == "calibration-thread" else (),
        id=piece,
    )
    for piece in public_piece_ids()
]


@pytest.mark.parametrize("piece", PIECE_PARAMS)
def test_modelled_measures_match_readme_rows_and_do_not_fail(piece, built):
    path = ROOT / "projects" / piece / "README.md"
    if not path.is_file():
        pytest.skip("no README")
    module = load_module(piece)
    shape = built(piece)
    modelled, error = spec.load_modelled(piece, module, shape)
    assert error == ""
    assert spec.unmatched(spec.critical_rows(path.read_text(encoding="utf-8")), modelled) == []
    panel = spec.dimensions(piece, module, shape)
    assert panel["error"] == ""
    # What the model says about itself agrees with the README, for the pieces that have values.
    assert [row for row in panel["rows"] if row["status"] == "off"] == []


def test_one_measure_that_fails_does_not_hide_the_others(tmp_path):
    folder = tmp_path / "projects" / "demo"
    folder.mkdir(parents=True)
    (folder / "spec_measures.py").write_text(
        "def modelled(part, shape):\n"
        "    return {'Good': lambda: 2.0, 'Bad': lambda: 1 / 0, 'Plain': 3}\n",
        encoding="utf-8",
    )
    values, error = spec.load_modelled("demo", object(), None, root=tmp_path)
    assert values == {"Good": 2.0, "Plain": 3}
    assert "Bad" in error


def test_regenerated_model_keeps_the_measures_that_still_work(tmp_path):
    serve = load_script("serve_catalog")
    # A wall as low as the base: the height probe misses the material, the rest is measured.
    result = serve.run_regeneration("calibration-walls", {"WALL_HEIGHT": 0.6}, tmp_path / "regen")
    rows = {row["label"]: row for row in result["dimensions"]["rows"]}
    assert rows["Wall height above the base"]["modelled"] is None
    assert "Wall height above the base" in result["dimensions"]["error"]
    assert rows["Thinnest wall"]["modelled"] == pytest.approx(0.4, abs=0.01)
    assert rows["Thinnest wall"]["status"] == "ok"
