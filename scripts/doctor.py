"""Checks that this machine is ready for the Bambu Studio tooling and prints one markdown report.

    python scripts/doctor.py [--printer] [--json]

Paste the report back into the chat. It never starts Bambu Studio, never writes to the repo
(only stdout), never prints a secret and only touches the network with --printer: then a plain
TCP connect to the printer's MQTT and FTPS ports, with nothing sent.
"""

import argparse
import contextlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import re
import socket
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

# Allows importing common/ when the script is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import bambu  # noqa: E402
from common.parts import ROOT, piece_ids  # noqa: E402

PYTHON_MIN = (3, 11)  # first Python the repo supports
PYTHON_MAX = (3, 14)  # last Python build123d 0.13 supports
REQUIREMENT_FILES = ("requirements.txt", "requirements-dev.txt")  # pinned dependencies
FALLBACK_PORT = 3940  # catalog port if scripts/serve_catalog.py cannot be read
CONNECT_TIMEOUT = 3.0  # s, TCP connect to the printer
PRINTER_PORTS = {8883: "MQTT", 990: "FTPS"}  # port -> what the A1 serves there
IP_VAR = "BAMBU_PRINTER_IP"  # printer address, not a secret
SERIAL_VAR = "BAMBU_PRINTER_SERIAL"  # printer serial: only its last characters are shown
CODE_VAR = "BAMBU_ACCESS_CODE"  # printer access code: a secret, never shown
SERIAL_TAIL = 4  # characters of the serial that are shown
EXPECTED_MODEL = "a1"  # printer_model/printer_variant must mention it
EXPECTED_NOZZLE = 0.4  # mm, nozzle the A1 ships with
PRINTER_DOC = ROOT / "docs" / "printer.md"

OK, WARN, FAIL = "ok", "warning", "problem"
ICONS = {OK: "✅", WARN: "⚠️", FAIL: "❌"}


@dataclass
class Check:
    """The outcome of one check."""

    name: str
    status: str  # OK, WARN or FAIL
    detail: str
    fix: str = ""


# -- 1. Python ---------------------------------------------------------------------------------


def check_python(version=None, prefix=None, root: Path = ROOT) -> Check:
    version = tuple(version or sys.version_info[:3])
    prefix = Path(prefix or sys.prefix)
    text = ".".join(str(part) for part in version)
    in_venv = prefix.resolve() == (root / ".venv").resolve()
    venv = "running from the repo's .venv" if in_venv else f"NOT the repo's .venv ({prefix})"
    if not PYTHON_MIN <= tuple(version[:2]) <= PYTHON_MAX:
        return Check(
            "Python",
            FAIL,
            f"Python {text}; {venv}",
            "Create the venv with `py -3.14 -m venv .venv` (build123d 0.13 needs 3.11-3.14).",
        )
    if not in_venv:
        return Check(
            "Python",
            WARN,
            f"Python {text}; {venv}",
            r"Run with `.\.venv\Scripts\python.exe scripts\doctor.py`.",
        )
    return Check("Python", OK, f"Python {text}; {venv}")


# -- 2. Packages -------------------------------------------------------------------------------


def parse_requirements(path: Path, _seen: set | None = None) -> dict[str, str]:
    """name -> pinned version of every `name==version` line, following `-r other.txt`."""
    path = Path(path)
    seen = _seen if _seen is not None else set()
    if path in seen or not path.is_file():
        return {}
    seen.add(path)
    pins: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line.startswith("-r "):
            pins.update(parse_requirements(path.parent / line[3:].strip(), seen))
            continue
        match = re.fullmatch(r"([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?\s*==\s*([^\s;]+)", line)
        if match:
            pins[match.group(1)] = match.group(2)
    return pins


def check_packages(files=None, root: Path = ROOT, installed=None) -> Check:
    """`installed(name)` returns a version or None; it defaults to importlib.metadata."""

    def lookup(name):
        try:
            return importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            return None

    installed = installed or lookup
    pins: dict[str, str] = {}
    for name in files if files is not None else [root / f for f in REQUIREMENT_FILES]:
        pins.update(parse_requirements(Path(name)))
    if not pins:
        return Check("Packages", WARN, "no pinned packages found", "Check requirements.txt.")
    missing, differ = [], []
    for name, wanted in sorted(pins.items()):
        have = installed(name)
        if have is None:
            missing.append(f"{name}=={wanted}")
        elif have != wanted:
            differ.append(f"{name} {have} (pinned {wanted})")
    fix = "Run `pip install -r requirements-dev.txt` inside the venv."
    if missing:
        detail = f"missing: {', '.join(missing)}"
        if differ:
            detail += f"; different version: {', '.join(differ)}"
        return Check("Packages", FAIL, detail, fix)
    if differ:
        return Check("Packages", WARN, f"different version: {', '.join(differ)}", fix)
    return Check("Packages", OK, f"{len(pins)} pinned packages installed at the pinned version")


# -- 3. Bambu Studio ---------------------------------------------------------------------------


def read_file_version(path: Path) -> str | None:
    """The executable's version resource (Windows only); None when it cannot be read."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    version = ctypes.WinDLL("version", use_last_error=True)
    version.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
    version.GetFileVersionInfoSizeW.restype = wintypes.DWORD
    version.GetFileVersionInfoW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
    ]
    version.GetFileVersionInfoW.restype = wintypes.BOOL
    version.VerQueryValueW.argtypes = [
        ctypes.c_void_p,
        wintypes.LPCWSTR,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.UINT),
    ]
    version.VerQueryValueW.restype = wintypes.BOOL

    size = version.GetFileVersionInfoSizeW(str(path), None)
    if not size:
        return None
    buffer = ctypes.create_string_buffer(size)
    if not version.GetFileVersionInfoW(str(path), 0, size, buffer):
        return None
    pointer, length = ctypes.c_void_p(), wintypes.UINT()

    # Product version string of the first language/codepage pair.
    if version.VerQueryValueW(buffer, "\\VarFileInfo\\Translation", ctypes.byref(pointer), length):
        if length.value >= 4:
            language, codepage = ctypes.cast(pointer, ctypes.POINTER(wintypes.WORD * 2)).contents
            block = f"\\StringFileInfo\\{language:04x}{codepage:04x}\\ProductVersion"
            if version.VerQueryValueW(buffer, block, ctypes.byref(pointer), length) and length:
                text = ctypes.wstring_at(pointer.value).strip()
                if text:
                    return text

    # Fallback: the fixed VS_FIXEDFILEINFO block (four 16-bit parts in two DWORDs).
    if version.VerQueryValueW(buffer, "\\", ctypes.byref(pointer), length) and length.value >= 16:
        values = ctypes.cast(pointer, ctypes.POINTER(wintypes.DWORD * 4)).contents
        ms, ls = values[2], values[3]  # dwFileVersionMS, dwFileVersionLS
        return f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}"
    return None


def check_studio() -> Check:
    try:
        studio = bambu.find_studio()
    except SystemExit as error:
        return Check(
            "Bambu Studio",
            FAIL,
            str(error),
            f"Install Bambu Studio or set {bambu.ENV_VAR} to the full path of bambu-studio.exe.",
        )
    try:
        version = read_file_version(studio) if sys.platform == "win32" else None
    except Exception as error:  # ctypes failures must not stop the report
        version = None
        note = f"version resource unreadable ({error})"
    else:
        note = "version not read (not Windows)" if sys.platform != "win32" else None
    if version:
        return Check("Bambu Studio", OK, f"{studio}; version {version}")
    return Check(
        "Bambu Studio",
        WARN,
        f"{studio}; {note or 'no version resource in the executable'}",
        "Check the version in Bambu Studio's About box and tell me.",
    )


def check_studio_env() -> Check:
    value = os.environ.get(bambu.ENV_VAR, "").strip()
    if value:
        return Check(f"{bambu.ENV_VAR} variable", OK, f"set: {value}")
    return Check(
        f"{bambu.ENV_VAR} variable",
        OK,
        "unset (the usual install folders are searched)",
    )


def check_system_profiles() -> Check:
    try:
        studio = bambu.find_studio()
    except SystemExit:
        return Check(
            "System profiles",
            FAIL,
            "cannot look: Bambu Studio not found",
            "Fix the Bambu Studio check first.",
        )
    parts, empty = [], []
    for kind in bambu.KINDS:
        folders = bambu.system_profile_dirs(studio, kind)
        count = sum(len(list(folder.rglob("*.json"))) for folder in folders)
        parts.append(f"{kind}: {count} JSON in {len(folders)} folder(s)")
        if not count:
            empty.append(kind)
    detail = "; ".join(parts)
    if empty:
        return Check(
            "System profiles",
            FAIL,
            detail,
            f"No system {', '.join(empty)} presets found: `inherits` cannot be resolved. "
            "Tell me where Bambu Studio keeps resources/profiles/BBL.",
        )
    return Check("System profiles", OK, detail)


# -- 4. Presets --------------------------------------------------------------------------------


def _search_dirs(kind: str) -> list[Path]:
    try:
        return bambu.system_profile_dirs(bambu.find_studio(), kind)
    except SystemExit:
        return []


def check_presets(folder: Path | None = None, search=None) -> list[Check]:
    """One check per preset kind. `search(kind)` returns the system folders to inherit from."""
    folder = Path(folder) if folder is not None else bambu.PROFILES
    search = search or _search_dirs
    checks = []
    for kind, filename in zip(bambu.KINDS, bambu.PROFILE_FILES, strict=True):
        name = f"Preset {kind}"
        path = folder / filename
        if not path.is_file():
            checks.append(
                Check(
                    name,
                    FAIL,
                    f"{path} is missing",
                    "Export it as printer/bambu-studio/README.md says.",
                )
            )
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("the top level must be an object")
        except ValueError as error:
            checks.append(
                Check(name, FAIL, f"{filename}: not valid JSON ({error})", "Export it again.")
            )
            continue
        own = len(raw) - sum(key in raw for key in ("inherits", "include"))
        head = f"name={raw.get('name')!r}; inherits={raw.get('inherits')!r}; {own} own keys"
        try:
            flat = bambu.flatten_preset(path, kind, search(kind))
        except (ValueError, OSError) as error:
            checks.append(
                Check(
                    name,
                    FAIL,
                    f"{head}; flatten failed: {error}",
                    "Install Bambu Studio (its system presets are the parents) or export a "
                    "preset without `inherits`.",
                )
            )
            continue
        detail = f"{head}; flattened: {len(flat)} keys"
        status, fix = OK, ""
        if kind == "machine":
            model = _first(flat.get("printer_model"))
            variant = _first(flat.get("printer_variant"))
            nozzle = _first(flat.get("nozzle_diameter"))
            detail += (
                f"; printer_model={model}; printer_variant={variant}; nozzle_diameter={nozzle}"
            )
            looks_a1 = EXPECTED_MODEL in f"{model} {flat.get('name', '')}".lower()
            try:
                good_nozzle = abs(float(nozzle) - EXPECTED_NOZZLE) < 1e-6
            except (TypeError, ValueError):
                good_nozzle = False
            if not (looks_a1 and good_nozzle):
                status = WARN
                fix = (
                    f"Expected a Bambu Lab A1 with a {EXPECTED_NOZZLE} mm nozzle: "
                    "re-export the machine preset."
                )
        elif kind == "filament":
            detail += f"; filament_type={_first(flat.get('filament_type'))}"
        else:
            detail += (
                f"; layer_height={_first(flat.get('layer_height'))}"
                f"; elefant_foot_compensation={_first(flat.get('elefant_foot_compensation'))}"
            )
        checks.append(Check(name, status, detail, fix))
    return checks


def _first(value):
    """Preset values are strings or lists of strings (one per extruder): show the first."""
    if isinstance(value, list):
        return value[0] if value else None
    return value


# -- 5. Bed type -------------------------------------------------------------------------------


def check_bed_type(doc: Path = PRINTER_DOC) -> Check:
    detail = f"slicing with {bambu.BED_TYPE!r}"
    try:
        rows = [
            line
            for line in Path(doc).read_text(encoding="utf-8").splitlines()
            if "plate" in line.lower() and line.lstrip().startswith("|")
        ]
    except OSError:
        return Check("Bed type", WARN, f"{detail}; {doc} not readable", "Check docs/printer.md.")
    if any("❓" in row for row in rows):
        return Check(
            "Bed type",
            WARN,
            f"{detail}; docs/printer.md still has the build plate unconfirmed (❓)",
            f"Check which plate is on the A1 and confirm it ({bambu.BED_TYPE} is assumed).",
        )
    return Check("Bed type", OK, f"{detail}; plate confirmed in docs/printer.md")


# -- 6. print.json -----------------------------------------------------------------------------


def check_print_json(root: Path = ROOT, pieces=None) -> Check:
    pieces = piece_ids() if pieces is None else pieces
    have, problems = 0, []
    for piece in pieces:
        path = root / "projects" / piece / "print.json"
        try:
            if bambu.load_overrides(path) is not None:
                have += 1
        except ValueError as error:
            have += 1
            problems.append(f"{piece}: {error}")
    detail = f"{have} of {len(pieces)} pieces have print.json"
    if problems:
        return Check(
            "print.json",
            FAIL,
            f"{detail}; rejected: {' | '.join(problems)}",
            "Fix the file(s) named above.",
        )
    return Check("print.json", OK, f"{detail}; all accepted by load_overrides")


# -- 7. Catalog port ---------------------------------------------------------------------------


def catalog_port() -> int:
    """DEFAULT_PORT of scripts/serve_catalog.py, or FALLBACK_PORT if it cannot be loaded."""
    try:
        spec = importlib.util.spec_from_file_location(
            "lc_serve_catalog", ROOT / "scripts" / "serve_catalog.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return int(module.DEFAULT_PORT)
    except Exception:
        return FALLBACK_PORT


def check_catalog_port(port: int | None = None) -> Check:
    port = catalog_port() if port is None else port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError as error:
            return Check(
                "Catalog port",
                WARN,
                f"127.0.0.1:{port} is in use ({error.strerror or error})",
                "Close the other catalog server or pass --port to scripts/serve_catalog.py.",
            )
    return Check("Catalog port", OK, f"127.0.0.1:{port} is free")


# -- 8. Printer variables ----------------------------------------------------------------------


def _printer_values() -> dict[str, str]:
    """The printer variables as scripts/send.py sees them: the secrets file, then the environment.

    Only presence and the non-secret parts are ever reported; the access code value is not.
    """
    try:
        from common.printer import SECRETS_FILE, read_secrets_file

        values = read_secrets_file(ROOT / SECRETS_FILE)
    except ImportError:  # send.py's dependency is not installed: environment only
        values = {}
    for name in (IP_VAR, SERIAL_VAR, CODE_VAR):
        if os.environ.get(name, "").strip():
            values[name] = os.environ[name]
    return {name: values.get(name, "").strip() for name in (IP_VAR, SERIAL_VAR, CODE_VAR)}


def check_printer_env() -> Check:
    values = _printer_values()
    ip, serial, code = values[IP_VAR], values[SERIAL_VAR], values[CODE_VAR]
    parts = [
        f"{IP_VAR}: {'set: ' + ip if ip else 'unset'}",
        f"{SERIAL_VAR}: {'set (ends ...' + serial[-SERIAL_TAIL:] + ')' if serial else 'unset'}",
        f"{CODE_VAR}: {f'set ({len(code)} characters)' if code else 'unset'}",
    ]
    missing = [
        name for name, value in ((IP_VAR, ip), (SERIAL_VAR, serial), (CODE_VAR, code)) if not value
    ]
    if missing:
        return Check(
            "Printer variables",
            WARN,
            "; ".join(parts),
            f"Only needed to send to the printer: set {', '.join(missing)} (see .env.example).",
        )
    return Check("Printer variables", OK, "; ".join(parts))


# -- 9. Printer reachability (--printer) -------------------------------------------------------


def probe_port(host: str, port: int, timeout: float = CONNECT_TIMEOUT) -> str:
    """'reachable', 'refused' or 'timeout' (other errors: 'error: ...'). Sends nothing."""
    try:
        with contextlib.closing(socket.create_connection((host, port), timeout=timeout)):
            return "reachable"
    except ConnectionRefusedError:
        return "refused"
    except (TimeoutError, socket.timeout):
        return "timeout"
    except OSError as error:
        return f"error: {error.strerror or error}"


def check_printer_connection(host: str | None = None, ports=None) -> Check:
    host = (host if host is not None else _printer_values()[IP_VAR]).strip()
    if not host:
        return Check(
            "Printer connection",
            WARN,
            f"{IP_VAR} is unset: nothing to connect to",
            f"Set {IP_VAR} to the printer's address (Bambu Studio > Device > printer info).",
        )
    ports = ports or PRINTER_PORTS
    results = {port: probe_port(host, port) for port in ports}
    detail = "; ".join(
        f"{host}:{port} ({ports[port]}) {result}" for port, result in results.items()
    )
    if all(result == "reachable" for result in results.values()):
        return Check("Printer connection", OK, detail)
    return Check(
        "Printer connection",
        FAIL,
        detail,
        "Check the printer is on, on the same network, and LAN mode is enabled on it.",
    )


# -- 10. Git -----------------------------------------------------------------------------------


def _git(args: list[str], root: Path) -> str | None:
    try:
        done = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, timeout=20, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def check_git(root: Path = ROOT) -> Check:
    branch = _git(["rev-parse", "--abbrev-ref", "HEAD"], root)
    if branch is None:
        return Check("Git", WARN, "not a git repository (or git not installed)", "Install git.")
    status = _git(["status", "--porcelain"], root)
    changed = len(status.splitlines()) if status else 0
    if changed:
        return Check(
            "Git",
            WARN,
            f"branch {branch}; {changed} changed file(s) in the working tree",
            "Expected while testing; commit or stash before pulling.",
        )
    return Check("Git", OK, f"branch {branch}; working tree clean")


# -- Report ------------------------------------------------------------------------------------


def run_checks(printer: bool = False) -> list[Check]:
    checks = [check_python(), check_packages(), check_studio(), check_studio_env()]
    checks.append(check_system_profiles())
    checks.extend(check_presets())
    checks += [check_bed_type(), check_print_json(), check_catalog_port(), check_printer_env()]
    if printer:
        checks.append(check_printer_connection())
    checks.append(check_git())
    return checks


def header(root: Path = ROOT) -> str:
    commit = _git(["rev-parse", "--short", "HEAD"], root) or "no commit"
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    return f"{stamp} · {platform.system()} {platform.release()} · commit {commit}"


def summary(checks: list[Check]) -> str:
    count = {status: sum(c.status == status for c in checks) for status in (OK, WARN, FAIL)}
    return f"{count[OK]} ok · {count[WARN]} warning · {count[FAIL]} problem"


def render(checks: list[Check]) -> str:
    lines = ["# light-cad doctor", "", header(), ""]
    for check in checks:
        lines.append(f"- {ICONS[check.status]} **{check.name}**: {check.detail}")
        if check.status != OK and check.fix:
            lines.append(f"  - fix: {check.fix}")
    lines += ["", f"**Summary**: {summary(checks)}"]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check this machine for the Bambu Studio tooling.")
    parser.add_argument(
        "--printer", action="store_true", help="also test a TCP connection to the printer"
    )
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    checks = run_checks(printer=args.printer)
    if args.json:
        print(
            json.dumps(
                {
                    "header": header(),
                    "summary": summary(checks),
                    "checks": [asdict(check) for check in checks],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print(render(checks))
    return 1 if any(check.status == FAIL for check in checks) else 0


if __name__ == "__main__":
    with contextlib.suppress(AttributeError, OSError):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to a legacy codepage
    sys.exit(main())
