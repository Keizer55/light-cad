"""Explicit parameter schema: comment brackets, PARAMS dict, validation, JSON output.

Everything goes to tmp_path; the real part scripts are only read.
"""

import json

import pytest

pytest.importorskip("build123d")

from light_cad import param_schema  # noqa: E402
from light_cad.parts import (  # noqa: E402
    RequestError,
    _params_from_source,
    discover_params,
    load_module,
    validate_request,
)

SOURCE = (
    "WIDTH = 15.5  # mm, total width\n"
    "CLEARANCE = 0.2  # mm, fit clearance [0.05..0.5; step 0.05; group fit]\n"
    "COUNT = 5  # slots per face [1..12]\n"
    "STEP = 0.05  # mm, clearance step [choices: 0.025, 0.05, 0.1]\n"
    "NAME = 'box'  # base name, not a parameter\n"
    "FLAG = True  # not declared, not a parameter\n"
    "ROUNDED = True  # rounded corners\n"
    "MATERIAL = 'PLA'  # filament\n"
    "PARAMS = {\n"
    "    'ROUNDED': {'type': 'boolean', 'group': 'shape'},\n"
    "    'MATERIAL': {'type': 'string', 'choices': ['PLA', 'PETG']},\n"
    "    'WIDTH': {'max': 40.0},\n"
    "}\n"
    "\n"
    "def build():\n"
    "    return (WIDTH, CLEARANCE, COUNT, STEP, ROUNDED, MATERIAL)\n"
)


@pytest.fixture
def piece(tmp_path):
    folder = tmp_path / "widget"
    folder.mkdir()
    (folder / "part.py").write_text(SOURCE, encoding="utf-8")
    return tmp_path


def found(source=SOURCE):
    return {param.name: param for param in _params_from_source(source)}


# ---------- discovery ----------


def test_comment_schema_declares_bounds_step_choices_and_group():
    params = found()
    clearance = params["CLEARANCE"]
    assert (clearance.minimum, clearance.maximum) == (0.05, 0.5)
    assert clearance.step == 0.05
    assert clearance.group == "fit"
    assert clearance.bounds_declared and clearance.schema_declared
    assert (clearance.minimum_source, clearance.maximum_source) == ("declared", "declared")
    assert clearance.description == "fit clearance"  # bracket stripped
    assert (params["COUNT"].minimum, params["COUNT"].maximum) == (1, 12)
    assert params["STEP"].choices == (0.025, 0.05, 0.1)


def test_undeclared_bounds_stay_heuristic_and_are_flagged():
    width = found("WIDTH = 15.5  # mm, total width\n")["WIDTH"]
    assert (width.minimum, width.maximum) == (1.55, 155.0)
    assert not width.bounds_declared and not width.schema_declared
    assert (width.minimum_source, width.maximum_source) == ("heuristic", "heuristic")


def test_params_dict_overrides_comment_and_opts_in_bool_and_string():
    params = found()
    assert "NAME" not in params and "FLAG" not in params  # unchanged old behaviour
    assert params["ROUNDED"].kind == "boolean"
    assert params["MATERIAL"].kind == "string"
    assert params["MATERIAL"].choices == ("PLA", "PETG")
    width = params["WIDTH"]  # PARAMS declares only the maximum
    assert width.maximum == 40.0 and width.maximum_source == "declared"
    assert width.minimum_source == "heuristic" and not width.bounds_declared
    assert width.schema_declared


def test_schema_is_json_serialisable(piece):
    schema = param_schema("widget", projects_dir=piece)
    assert json.loads(json.dumps(schema)) == schema
    by_name = {entry["name"]: entry for entry in schema}
    assert by_name["CLEARANCE"]["type"] == "number"
    assert by_name["COUNT"]["type"] == "integer"
    assert by_name["ROUNDED"]["min"] is None
    assert by_name["STEP"]["choices"] == [0.025, 0.05, 0.1]


@pytest.mark.parametrize(
    "source",
    [
        "X = 1.0  # mm, x [2..1]\n",  # min above max
        "X = 5.0  # mm, x [0..1]\n",  # default outside declared bounds
        "X = 0.2  # mm, x [0..1; step 0]\n",  # non-positive step
        "X = 0.23  # mm, x [0..1; step 0.05]\n",  # default off the step grid
        "X = 0.2  # mm, x [choices: 0.1, 0.3]\n",  # default not a choice
        "X = 0.2  # mm, x [0..1; colour red]\n",  # unknown clause
        "X = 1.0\nPARAMS = {'Y': {'min': 0}}\n",  # PARAMS names a non-parameter
        "X = 1.0\nPARAMS = {'X': {'colour': 'red'}}\n",  # unknown schema key
        "X = 'a'\nPARAMS = {'X': {'type': 'number'}}\n",  # type does not match default
        "X = 1.0\nPARAMS = {'X': {'min': 'low'}}\n",  # bound is not a number
    ],
)
def test_bad_schema_is_an_author_error(source):
    with pytest.raises(ValueError):
        _params_from_source(source)


def test_bracket_that_is_not_a_schema_stays_in_the_description():
    param = found("WIDTH = 15.5  # mm, total width [see spec]\n")["WIDTH"]
    assert param.description == "total width [see spec]"
    assert not param.schema_declared


# ---------- validation ----------


def test_validate_accepts_declared_values_and_drops_defaults(piece):
    _, clean = validate_request(
        "widget",
        {"CLEARANCE": 0.35, "COUNT": 12, "STEP": 0.1, "ROUNDED": False,
         "MATERIAL": "PETG", "WIDTH": 15.5},
        projects_dir=piece,
    )
    assert clean == {
        "CLEARANCE": 0.35,
        "COUNT": 12,
        "STEP": 0.1,
        "ROUNDED": False,
        "MATERIAL": "PETG",
    }


@pytest.mark.parametrize(
    ("values", "status", "message"),
    [
        ({"CLEARANCE": 0.6}, 422, "CLEARANCE must be between 0.05 and 0.5"),
        ({"CLEARANCE": 0.23}, 422, "step grid"),  # off grid: refused, not snapped
        ({"COUNT": 13}, 422, "COUNT must be between 1 and 12"),
        ({"STEP": 0.075}, 422, "STEP must be one of"),
        ({"ROUNDED": 1}, 400, "ROUNDED must be true or false"),  # bool is not int here
        ({"ROUNDED": 0}, 400, "ROUNDED must be true or false"),
        ({"MATERIAL": "ABS"}, 422, "MATERIAL must be one of"),
        ({"MATERIAL": 3}, 400, "MATERIAL must be a string"),
        ({"WIDTH": 41}, 422, "WIDTH must be between"),  # declared max, heuristic min
    ],
)
def test_validate_enforces_the_declared_schema(piece, values, status, message):
    with pytest.raises(RequestError) as error:
        validate_request("widget", values, projects_dir=piece)
    assert error.value.status == status
    assert message in str(error.value)


def test_overrides_reach_bool_and_string_parameters(piece):
    module = load_module(
        "widget", overrides={"ROUNDED": False, "MATERIAL": "PETG"}, projects_dir=piece
    )
    assert module.build()[-2:] == (False, "PETG")
    with pytest.raises(ValueError):
        load_module("widget", overrides={"ROUNDED": 1}, projects_dir=piece)


# ---------- the migrated real part ----------


def test_calibration_clearance_declares_its_clearances():
    params = {param.name: param for param in discover_params("calibration-clearance")}
    first = params["FIRST_CLEARANCE"]
    assert (first.default, first.minimum, first.maximum, first.step) == (0.10, 0.05, 0.30, 0.05)
    assert first.bounds_declared
    assert params["CLEARANCE_STEP"].choices == (0.025, 0.05, 0.1)
    # The heuristic would have allowed a 1.0 mm first clearance; the schema refuses it.
    with pytest.raises(RequestError):
        validate_request("calibration-clearance", {"FIRST_CLEARANCE": 1.0})
    _, clean = validate_request("calibration-clearance", {"FIRST_CLEARANCE": 0.15})
    assert clean == {"FIRST_CLEARANCE": 0.15}
