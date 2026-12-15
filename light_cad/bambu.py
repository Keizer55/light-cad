"""Bambu Studio on this machine: find it, open files in it, slice from the command line.

Nothing here talks to the network or the printer: it starts the Bambu Studio installed on this
computer and reads the files it writes.

- `find_studio()`: the executable, from `BAMBU_STUDIO` (optional, see .env.example) or the usual
  install paths.
- `open_in_studio(paths)`: opens 3MF/STL files in the app, without waiting for it to close.
- `arrange_plates(...)`: combines multiple 3MF files into one native Bambu Studio multi-plate 3MF.
- `slice_plate(...)`: slices a 3MF with the profiles exported to `printer/bambu-studio/` and
  returns what Bambu Studio reports (time, filament, warnings), read from the sliced 3MF.
- `flatten_preset(...)`: a preset with its `inherits`/`include` chain resolved, because the
  command line does not resolve them (it keeps `from` and the system ancestor: see its docstring).
- `load_overrides(path)` and `merged_process(...)`: per-part process settings from
  `projects/<part>/print.json`, merged over the base process profile.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from light_cad.parts import ROOT

ENV_VAR = "BAMBU_STUDIO"  # optional: full path to the Bambu Studio executable
PROFILES = ROOT / "printer" / "bambu-studio"  # machine.json, process.json, filament.json
PROFILE_FILES = ("machine.json", "process.json", "filament.json")
KINDS = ("machine", "process", "filament")  # preset kinds; also the system profile folder names
MAX_INHERIT_DEPTH = 16  # levels of inherits/include followed before giving up
# The A1's factory plate (confirmed 2026-12-02). The command line uses "Cool Plate" unless told
# otherwise and ignores the machine preset's default bed type.
BED_TYPE = "Textured PEI Plate"
# Values of Bambu Studio's `curr_bed_type` option (enum_values in src/libslic3r/PrintConfig.cpp).
BED_TYPES = (
    "Cool Plate",
    "Engineering Plate",
    "High Temp Plate",
    "Textured PEI Plate",
    "Supertack Plate",
    "3D Effect Plate",
)
SLICE_TIMEOUT = 600  # s, one plate; Bambu Studio slices a calibration plate in seconds
ARRANGE_TIMEOUT = 120  # s, packing multiple 3MFs into one multi-plate 3MF takes ~1-2 s

# Process preset keys a part's print.json may override. Names are Bambu Studio's own, checked
# against resources/profiles/BBL/process/fdm_process_*.json and src/libslic3r/PrintConfig.cpp in
# github.com/bambulab/BambuStudio (note its spelling "elefant_foot_compensation"). Anything else
# is refused, so a typo or a machine/filament key cannot slip into a slice.
PROCESS_KEYS = (
    "layer_height",
    "initial_layer_print_height",
    "wall_loops",
    "top_shell_layers",
    "bottom_shell_layers",
    "sparse_infill_density",
    "sparse_infill_pattern",
    "enable_support",
    "support_type",
    "support_threshold_angle",
    "support_on_build_plate_only",
    "brim_type",
    "brim_width",
    "elefant_foot_compensation",
    "seam_position",
    "ironing_type",
    "only_one_wall_top",
    "xy_hole_compensation",
    "xy_contour_compensation",
    "detect_thin_wall",
    "outer_wall_speed",
    "inner_wall_speed",
    "initial_layer_speed",
)


def _candidates() -> list[Path]:
    """Where Bambu Studio installs itself by default, for this operating system."""
    if sys.platform == "win32":
        roots = [os.environ.get(name) for name in ("PROGRAMFILES", "PROGRAMFILES(X86)")]
        return [Path(root) / "Bambu Studio" / "bambu-studio.exe" for root in roots if root]
    if sys.platform == "darwin":
        return [Path("/Applications/BambuStudio.app/Contents/MacOS/BambuStudio")]
    found = shutil.which("bambu-studio")
    return [Path(found)] if found else []


def find_studio() -> Path:
    """The Bambu Studio executable, or SystemExit saying how to point at it."""
    configured = os.environ.get(ENV_VAR, "").strip()
    if configured:
        path = Path(configured)
        if path.is_file():
            return path
        raise SystemExit(f"{ENV_VAR} points to {path}, which does not exist")
    for path in _candidates():
        if path.is_file():
            return path
    raise SystemExit(
        "Bambu Studio not found in its usual install folder. Set "
        f"{ENV_VAR} to the full path of bambu-studio.exe (see .env.example)."
    )


def open_in_studio(paths: list[Path], studio: Path | None = None) -> None:
    """Open `paths` in Bambu Studio and return at once; the app keeps running on its own.

    Its standard streams go to the null device: a caller that captures output (the catalog's
    worker) would otherwise wait until the app is closed.
    """
    studio = studio or find_studio()
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(  # no shell; fixed argument list of our own paths
        [str(studio), *[str(path) for path in paths]],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        creationflags=flags,
    )


def arrange_plates(
    paths: list[Path],
    out: Path,
    studio: Path | None = None,
    profiles_dir: Path = PROFILES,
) -> Path:
    """Combine `paths` into one Bambu Studio multi-plate 3MF (`--arrange 1 --orient 0`).

    Keeps our `PRINT_ROTATIONS` (`--orient 0`), nests blocks that fit on the A1 bed, and splits
    overflow onto separate plates. Loads flattened `machine.json` and `process.json` when
    present so the bed size matches the A1; falls back without them if unavailable.
    """
    studio = studio or find_studio()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        settings_args: list[str] = []
        machine_src = profiles_dir / "machine.json"
        process_src = profiles_dir / "process.json"
        if machine_src.is_file() and process_src.is_file():
            try:
                flat_paths = []
                for kind, src in (("machine", machine_src), ("process", process_src)):
                    data = flatten_preset(src, kind, system_profile_dirs(studio, kind))
                    target = Path(tmp) / f"{kind}.json"
                    target.write_text(json.dumps(data, indent=4), encoding="utf-8")
                    flat_paths.append(str(target))
                settings_args = ["--load-settings", ";".join(flat_paths)]
            except (ValueError, OSError):
                settings_args = []

        command = [
            str(studio),
            "--arrange",
            "1",
            "--orient",
            "0",
            *settings_args,
            "--outputdir",
            str(out.parent),
            "--export-3mf",
            out.name,
            *(str(path) for path in paths),
        ]
        try:
            done = subprocess.run(  # no shell; fixed argument list of our own paths
                command,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=ARRANGE_TIMEOUT,
            )
        except subprocess.TimeoutExpired as error:
            raise RuntimeError(
                f"Bambu Studio took more than {ARRANGE_TIMEOUT} s to arrange plates"
            ) from error
    if done.returncode != 0 or not out.is_file():
        raise RuntimeError(f"Bambu Studio could not arrange plates: {_failure(done, out)}")
    return out


def profile_paths(folder: Path = PROFILES) -> list[Path]:
    """machine.json, process.json and filament.json, or SystemExit saying which are missing."""
    paths = [folder / name for name in PROFILE_FILES]
    missing = [path.name for path in paths if not path.is_file()]
    if missing:
        raise SystemExit(
            f"Missing Bambu Studio profiles in {folder}: {', '.join(missing)}. "
            "Export them as printer/bambu-studio/README.md says."
        )
    return paths


def slice_command(
    studio: Path, plate: Path, out: Path, profiles: list[Path], bed_type: str = BED_TYPE
) -> list[str]:
    """Bambu Studio command line that slices `plate` into `out` (a .gcode.3mf).

    `--arrange 0` and `--orient 0` keep the layout and orientation of `light_cad/plate.py`.
    `--curr-bed-type` is passed always: the command line would otherwise use "Cool Plate".
    """
    if bed_type not in BED_TYPES:
        raise ValueError(f"unknown bed type {bed_type!r}; one of: {', '.join(BED_TYPES)}")
    machine, process, filament = profiles
    return [
        str(studio),
        "--slice", "0",  # every plate in the file
        "--arrange", "0",
        "--orient", "0",
        "--load-settings", f"{machine};{process}",
        "--load-filaments", str(filament),
        "--curr-bed-type", bed_type,
        "--outputdir", str(out.parent),
        "--export-3mf", out.name,
        str(plate),
    ]  # fmt: skip


@dataclass
class PlateReport:
    """What Bambu Studio says about one sliced plate."""

    index: int
    seconds: int | None = None
    grams: float | None = None
    metres: float | None = None
    outside: bool = False  # some object is outside the printable area
    supports: bool = False  # the slice generated supports
    warnings: list[str] = field(default_factory=list)

    def summary(self) -> str:
        time = (
            "?"
            if self.seconds is None
            else f"{self.seconds // 3600} h {self.seconds // 60 % 60:02d} min"
        )
        grams = "?" if self.grams is None else f"{self.grams:.1f} g"
        metres = "" if self.metres is None else f" ({self.metres:.2f} m)"
        notes = []
        if self.outside:
            notes.append("OUTSIDE THE PLATE")
        if self.supports:
            notes.append("uses supports")
        notes.extend(self.warnings)
        tail = f" · {' · '.join(notes)}" if notes else ""
        return f"plate {self.index}: {time} · {grams}{metres}{tail}"


def _number(text: str | None, kind=float):
    try:
        return kind(float(text)) if text not in (None, "") else None
    except ValueError:
        return None


def read_slice_info(sliced: Path) -> list[PlateReport]:
    """The per-plate report that Bambu Studio writes into a sliced 3MF.

    It lives in `Metadata/slice_info.config`: one `<plate>` with `<metadata key=... value=...>`
    (prediction in seconds, weight in grams, outside, support_used), a `<filament>` per
    filament used (used_m, used_g) and a `<warning msg=...>` per warning.
    """
    with zipfile.ZipFile(sliced) as archive:
        try:
            xml = archive.read("Metadata/slice_info.config")
        except KeyError as error:
            raise ValueError(f"{sliced.name} has no Metadata/slice_info.config") from error
    reports = []
    for plate in ElementTree.fromstring(xml).iter("plate"):
        meta = {item.get("key"): item.get("value") for item in plate.iter("metadata")}
        filaments = list(plate.iter("filament"))
        metres = [_number(item.get("used_m")) for item in filaments]
        report = PlateReport(
            index=_number(meta.get("index"), int) or len(reports) + 1,
            seconds=_number(meta.get("prediction"), int),
            grams=_number(meta.get("weight")),
            metres=sum(m for m in metres if m is not None) if filaments else None,
            outside=meta.get("outside", "false").lower() == "true",
            supports=meta.get("support_used", "false").lower() == "true",
            warnings=[item.get("msg", "") for item in plate.iter("warning") if item.get("msg")],
        )
        reports.append(report)
    return reports


def slice_plate(
    plate: Path,
    out: Path,
    profiles: list[Path] | None = None,
    studio: Path | None = None,
    bed_type: str = BED_TYPE,
) -> list[PlateReport]:
    """Slice `plate` into `out` with Bambu Studio's command line and return its report.

    Raises RuntimeError with Bambu Studio's own message when slicing fails.
    """
    studio = studio or find_studio()
    profiles = profiles or profile_paths()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    try:
        done = subprocess.run(  # no shell; fixed argument list of our own paths
            slice_command(studio, plate, out, profiles, bed_type),
            capture_output=True,
            text=True,
            errors="replace",
            timeout=SLICE_TIMEOUT,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"Bambu Studio took more than {SLICE_TIMEOUT} s to slice") from error
    if done.returncode != 0 or not out.is_file():
        raise RuntimeError(f"Bambu Studio could not slice {plate.name}: {_failure(done, out)}")
    return read_slice_info(out)


def _failure(done: subprocess.CompletedProcess, out: Path) -> str:
    """Bambu Studio's reason: its result.json if it wrote one, else the end of its output."""
    result = out.parent / "result.json"
    if result.is_file():
        try:
            data = json.loads(result.read_text(encoding="utf-8", errors="replace"))
            message = data.get("error_string") or data.get("message")
            if message:
                return f"{message} (code {data.get('return_code', done.returncode)})"
        except (ValueError, AttributeError):
            pass
    lines = (done.stderr or done.stdout or "").strip().splitlines()
    return f"exit code {done.returncode}" + (f", {lines[-1][:300]}" if lines else "")


def load_overrides(path: Path) -> dict | None:
    """The `print.json` of a part: its file data, or None when the file does not exist.

    Example (`projects/<part>/print.json`):

        {
          "proposed": "2026-12-02",
          "by": "AI (print-setup)",
          "material": "PLA",
          "process": {"layer_height": "0.12", "wall_loops": "4", "brim_type": "outer_only"},
          "notes": {"layer_height": "pins are 2 mm wide: finer layers keep their profile"}
        }

    `process` holds keys and values as Bambu Studio writes them in a process preset (strings, or
    lists of strings for per-extruder values); only `PROCESS_KEYS` are accepted. Numbers are
    converted to strings. `notes` is free text per key and is ignored when slicing. The returned
    dict has `process` (validated, never missing), `material` and `notes`, plus the other fields.
    Raises ValueError saying what is wrong and where.
    """
    path = Path(path)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"{path}: not valid JSON ({error})") from error
    if not isinstance(data, dict):
        raise ValueError(f"{path}: the top level must be an object")
    process = data.get("process")
    if not isinstance(process, dict) or not process:
        raise ValueError(f"{path}: 'process' must be a non-empty object")
    unknown = sorted(set(process) - set(PROCESS_KEYS))
    if unknown:
        raise ValueError(
            f"{path}: unknown process key(s): {', '.join(unknown)} "
            "(allowed: see PROCESS_KEYS in light_cad/bambu.py)"
        )
    clean = {}
    for key, value in process.items():
        if isinstance(value, bool):
            raise ValueError(f"{path}: process.{key} must be a string or number, not a boolean")
        if isinstance(value, int | float):
            clean[key] = str(value)
        elif isinstance(value, str):
            clean[key] = value
        elif isinstance(value, list) and value and all(isinstance(v, str) for v in value):
            clean[key] = list(value)
        else:
            raise ValueError(
                f"{path}: process.{key} must be a string, a number or a list of strings"
            )
    material = data.get("material")
    if material is not None and not isinstance(material, str):
        raise ValueError(f"{path}: 'material' must be a string")
    notes = data.get("notes", {})
    if not isinstance(notes, dict):
        raise ValueError(f"{path}: 'notes' must be an object")
    return {**data, "process": clean, "notes": notes}


def merged_process(base: Path, overrides: dict, out: Path, label: str = "print.json") -> Path:
    """Write the base process preset with `overrides` on top to `out` and return `out`.

    `overrides` is the `process` mapping of `load_overrides`. Keys of the base that are not
    overridden, `inherits` and `from` included, stay as they are. `name` becomes
    "<base name> + <label>" so the preset is recognisable in Bambu Studio. Only `out` is written.
    """
    data = json.loads(Path(base).read_text(encoding="utf-8"))
    data.update(overrides)
    data["name"] = f"{data.get('name', Path(base).stem)} + {label}"
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=4, ensure_ascii=False), encoding="utf-8")
    return out


def system_profile_dirs(studio: Path, kind: str) -> list[Path]:
    """Bambu Studio's own `<kind>` presets (BBL vendor), in the install that `studio` belongs to.

    Windows/Linux: `<folder of the executable>/resources/profiles/BBL/<kind>`; macOS:
    `<app>/Contents/Resources/profiles/BBL/<kind>`. Only folders that exist are returned.
    """
    if kind not in KINDS:
        raise ValueError(f"unknown preset kind {kind!r}; one of: {', '.join(KINDS)}")
    studio = Path(studio)
    roots = [studio.parent / "resources"]
    if len(studio.parents) > 1:
        roots += [studio.parents[1] / "Resources", studio.parents[1] / "resources"]
    found = []
    for root in roots:
        folder = root / "profiles" / "BBL" / kind
        if folder.is_dir() and folder not in found:
            found.append(folder)
    return found


def _index(folder: Path) -> dict[str, Path]:
    """name -> file of every preset JSON under `folder` (first one wins on a repeated name)."""
    names: dict[str, Path] = {}
    for path in sorted(folder.rglob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("name"), str):
            names.setdefault(data["name"], path)
    return names


def flatten_preset(path: Path, kind: str, search: list[Path]) -> dict:
    """The preset at `path` with its `inherits` and `include` resolved into one flat dict.

    Bambu Studio's command line does not follow `inherits`: a user preset would slice with only
    its own keys and defaults for the rest. Parents are looked up by `name` in the preset's own
    folder, then in each folder of `search` (see `system_profile_dirs`). Order, lowest to highest
    priority: the `inherits` parent (itself flattened), each `include` in turn, the preset's own
    keys. The result has no `include` and keeps `name`. It keeps who the preset is for the
    command line, which decides whether a process fits the printer from the machine's *system*
    name (its `name` when `from` is "system", else its `inherits`; proven in
    artifacts/slice-experiments, 2026-12-02): a copy of a system preset keeps `from: "system"`
    and has no `inherits`; a user preset gets `from: "User"` and `inherits` = its nearest system
    ancestor (none if it has none). ValueError on a cycle, more than `MAX_INHERIT_DEPTH` levels
    or a parent that is not found.
    """
    if kind not in KINDS:
        raise ValueError(f"unknown preset kind {kind!r}; one of: {', '.join(KINDS)}")
    path = Path(path)
    folders = [path.parent, *search]
    indexes: dict[Path, dict[str, Path]] = {}  # each folder is read once per call

    def find(name: str, child: str) -> dict:
        for folder in folders:
            if folder not in indexes:
                indexes[folder] = _index(folder) if folder.is_dir() else {}
            if name in indexes[folder]:
                return json.loads(indexes[folder][name].read_text(encoding="utf-8"))
        where = ", ".join(str(folder) for folder in folders)
        raise ValueError(f"{child!r} needs the {kind} preset {name!r}, not found in: {where}")

    def resolve(data: dict, chain: list[str]) -> dict:
        name = data.get("name", "?")
        if name in chain:
            raise ValueError(f"preset cycle: {' -> '.join([*chain, name])}")
        if len(chain) >= MAX_INHERIT_DEPTH:
            raise ValueError(
                f"more than {MAX_INHERIT_DEPTH} levels of inherits/include at {name!r}"
            )
        chain = [*chain, name]
        flat: dict = {}
        parent = data.get("inherits")
        if parent:
            flat.update(resolve(find(parent, name), chain))
        includes = data.get("include") or []
        if isinstance(includes, str):
            includes = [includes]
        for included in includes:
            flat.update(resolve(find(included, name), chain))
        flat.update({k: v for k, v in data.items() if k not in ("inherits", "include")})
        return flat

    def system_ancestor(data: dict) -> str | None:
        """Name of the nearest `inherits` ancestor that is a system preset (not a template)."""
        fallback = None
        name = data.get("inherits")
        for _ in range(MAX_INHERIT_DEPTH):
            if not name:
                break
            parent = find(name, data.get("name", "?"))
            if parent.get("from") == "system":
                if str(parent.get("instantiation", "true")).lower() != "false":
                    return parent.get("name", name)
                fallback = fallback or parent.get("name", name)
            data, name = parent, parent.get("inherits")
        return fallback

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: the top level must be an object")
    flat = resolve(data, [])
    flat.pop("inherits", None)
    flat.pop("include", None)
    flat.setdefault("type", kind)
    if data.get("from") == "system":
        flat["from"] = "system"
    else:
        flat["from"] = "User"
        ancestor = system_ancestor(data)
        if ancestor:
            flat["inherits"] = ancestor
    return flat
