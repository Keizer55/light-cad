"""Build identity: a stable fingerprint of piece + parameters + core version.

The server's mesh cache, exports and version history need a cache key that means
"exactly this build": the same piece source, the same resolved parameter values
and the same core version must always produce the same key, on any platform,
and changing any of the three must change it. `build_identity` returns that key
plus the data it was derived from, as one JSON-serialisable dict;
`build_fingerprint` is the key alone.

Computing the identity is cheap and safe to do before deciding whether to
build: it reads the piece folder and the parameter declarations from the syntax
tree (`discover_params` / `validate_request`), and never runs the part script
or builds geometry.

The source hash reuses `light_cad.versions.model_fingerprint`: SHA-256 over
every `*.py` file and `print.json` in the piece folder (length-prefixed,
sorted by name), so local helper modules in the folder are covered. Imports
from outside the folder (`light_cad.tolerances`, `build123d`, `bd_warehouse`,
...) are not hashed file by file; the core version in the identity is the
proxy for `light_cad` changes, and third-party geometry libraries are pinned
by the core's own dependency ranges. That is the documented trade-off: a
tolerances change without a core version bump does not change the fingerprint.
"""

import hashlib
import json
import unicodedata
from pathlib import Path

import light_cad
from light_cad.parts import ROOT, Param, discover_params, validate_request
from light_cad.projects import read_variant
from light_cad.versions import collect_piece_files, model_fingerprint

# Versioned so the canonicalisation can evolve without silently reusing keys:
# a new scheme gets a new schema string and therefore different fingerprints.
SCHEMA = "light-cad/build-identity@1"


def build_identity(
    piece: str, params: dict | None = None, *, projects_dir: Path | None = None
) -> dict:
    """The build identity of `piece` with parameter overrides `params`.

    `params` is checked with `validate_request` first, so a bad request raises
    `RequestError` exactly as in `inspect_part`. The returned dict holds the
    resolved parameters (every parameter, defaults filled in, values coerced
    to their declared type), the core version, the source hash of the piece
    folder, and `fingerprint`: SHA-256 over the canonical serialisation of
    those fields, suitable as a cache key. The part script is not run and no
    geometry is built.
    """
    piece, applied = validate_request(piece, params or {}, projects_dir=projects_dir)
    declared = discover_params(piece, projects_dir=projects_dir)
    root = Path(projects_dir) if projects_dir is not None else ROOT / "projects"
    variant = read_variant(piece, projects_dir=root)
    saved = variant["parameters"] if variant is not None else {}
    resolved = {
        param.name: _canonical_value(
            param, applied.get(param.name, saved.get(param.name, param.default))
        )
        for param in declared
    }
    files, script = collect_piece_files(piece, projects_dir=root)
    identity = {
        "schema": SCHEMA,
        "piece": piece,
        "params": resolved,
        "core_version": light_cad.__version__,
        "source_hash": model_fingerprint(files),
        "script": script,
        "files": sorted(
            name for name in files if name.endswith(".py") or name in ("print.json", "variant.json")
        ),
    }
    identity["fingerprint"] = _fingerprint(identity, declared)
    return identity


def build_fingerprint(
    piece: str, params: dict | None = None, *, projects_dir: Path | None = None
) -> str:
    """Only the fingerprint of `build_identity(piece, params)`: the cache key."""
    return build_identity(piece, params, projects_dir=projects_dir)["fingerprint"]


def _canonical_value(param: Param, value):
    """`value` coerced to the parameter's declared type, ready for JSON.

    A number parameter always resolves to float (so `6` and `6.0` are the same
    build), an integer parameter to int, `-0.0` to `0.0`, and a string to its
    NFC normal form. Booleans stay booleans, never 0/1.
    """
    if param.kind == "boolean":
        return bool(value)
    if param.kind == "string":
        return unicodedata.normalize("NFC", value)
    if param.kind == "integer":
        return int(value)
    return float(value) + 0.0  # -0.0 becomes 0.0


def _fingerprint(identity: dict, declared: list[Param]) -> str:
    """SHA-256 over the canonical serialisation of the identity fields.

    Canonical form: JSON with sorted keys and no insignificant whitespace,
    where each parameter is a `[name, type, value]` triple sorted by name, so
    dict ordering cannot matter and `true`, `1` and `1.0` hash differently
    even before type coercion. Floats use Python's shortest round-trip
    representation, which is platform-independent for IEEE 754 doubles.
    """
    kinds = {param.name: param.kind for param in declared}
    canonical = {
        "schema": identity["schema"],
        "piece": identity["piece"],
        "params": [
            [name, kinds[name], _canonical_json_value(identity["params"][name])]
            for name in sorted(identity["params"])
        ],
        "core_version": identity["core_version"],
        "source_hash": identity["source_hash"],
    }
    payload = json.dumps(
        canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _canonical_json_value(value):
    """A resolved value in its hashed form: floats as round-trip repr strings.

    Hashing the repr instead of the JSON number keeps the fingerprint stable
    even if a JSON encoder's float formatting ever changes; the identity dict
    itself still carries plain numbers for consumers.
    """
    if isinstance(value, float):
        return repr(value + 0.0)
    return value
