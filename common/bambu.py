"""Bambu Studio on this machine: find it, open files in it, slice from the command line.

Nothing here talks to the network or the printer: it starts the Bambu Studio installed on this
computer and reads the files it writes.

- `find_studio()`: the executable, from `BAMBU_STUDIO` (optional, see .env.example) or the usual
  install paths.
- `open_in_studio(paths)`: opens 3MF/STL files in the app, without waiting for it to close.
- `slice_plate(...)`: slices a 3MF with the profiles exported to `printer/bambu-studio/` and
  returns what Bambu Studio reports (time, filament, warnings), read from the sliced 3MF.
"""

import json
import os
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from common.parts import ROOT

ENV_VAR = "BAMBU_STUDIO"  # optional: full path to the Bambu Studio executable
PROFILES = ROOT / "printer" / "bambu-studio"  # machine.json, process.json, filament.json
PROFILE_FILES = ("machine.json", "process.json", "filament.json")
SLICE_TIMEOUT = 600  # s, one plate; Bambu Studio slices a calibration plate in seconds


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


def slice_command(studio: Path, plate: Path, out: Path, profiles: list[Path]) -> list[str]:
    """Bambu Studio command line that slices `plate` into `out` (a .gcode.3mf).

    `--arrange 0` and `--orient 0` keep the layout and orientation of `common/plate.py`.
    """
    machine, process, filament = profiles
    return [
        str(studio),
        "--slice", "0",  # every plate in the file
        "--arrange", "0",
        "--orient", "0",
        "--load-settings", f"{machine};{process}",
        "--load-filaments", str(filament),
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
    plate: Path, out: Path, profiles: list[Path] | None = None, studio: Path | None = None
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
            slice_command(studio, plate, out, profiles),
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
