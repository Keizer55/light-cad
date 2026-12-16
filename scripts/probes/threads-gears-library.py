"""Harness for the threads-gears-library probe: which library draws thread and gear pairs?

Probe document, with the decision criterion written before running this:
docs/probes/threads-gears-library.md

Builds the reference cases T1 (M8x1.25), T2 (Tr10x2) and G1 (spur pair, module 1.5, 20/30 teeth)
with every candidate library that imports in the current environment, and checks H2 (one valid
solid per body), H3 (no interference in the assembled position), H4 (build time) and H6 (STEP and
STL export), and measures the real backlash of G1 (evidence for H5). H1, H5 and H7 are checked
by hand and recorded in the probe document.

    python scripts/probes/threads-gears-library.py

Run it in an environment with requirements.txt and the candidates installed; a candidate that does
not import is skipped.
The output goes to artifacts/probes/threads-gears-library/<YYYYMMDD_HHMMSS>/<library>/, with
results.json next to the exported STEP and STL files.
"""

import argparse
import importlib.util
import json
import math
import sys
import time
from datetime import datetime
from pathlib import Path

from build123d import Cylinder, Pos, Rot

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from light_cad.export import export_to  # noqa: E402

OUT = ROOT / "artifacts" / "probes" / "threads-gears-library"

# Reference cases (docs/probes/threads-gears-library.md). Sizes are the probe's, not the coupons'.
THREAD_LENGTH = 12.0  # mm, length of bolt and nut thread
RADIAL_CLEARANCE = 0.20  # mm, total radial clearance of a thread pair (a guess, not calibrated)
NUT_OD_T1 = 16.0  # mm, outer diameter of the M8 nut
NUT_OD_T2 = 18.0  # mm, outer diameter of the Tr10x2 nut
GEAR_MODULE = 1.5  # mm, module of the G1 pair
GEAR_TEETH = (20, 30)  # teeth of the G1 pinion and wheel
GEAR_PRESSURE_ANGLE = 20.0  # degrees
GEAR_FACE = 6.0  # mm, face width
GEAR_BACKLASH = 0.20  # mm, backlash of the G1 pair (a guess, not calibrated)
CENTRE_DISTANCE = GEAR_MODULE * sum(GEAR_TEETH) / 2  # mm, 37.5 theoretical

INTERFERENCE_LIMIT = 0.01  # mm³, H3
TIME_LIMIT = 60.0  # s, H4
PHASE_STEPS = 36  # rotations tried to find the assembled position of a thread pair


def solid_report(shape) -> dict:
    """H2: one valid solid with positive volume."""
    solids = shape.solids()
    return {
        "solids": len(solids),
        "valid": bool(shape.is_valid),
        "volume": round(shape.volume, 3),
        "ok": len(solids) == 1 and bool(shape.is_valid) and shape.volume > 0,
    }


def overlap(a, b) -> float:
    common = a.intersect(b)
    if common is None:
        return 0.0
    solids = common.solids() if hasattr(common, "solids") else common
    return sum(abs(x.volume) for x in solids)


def best_phase(fixed, moving, period_deg: float, steps: int) -> tuple[float, float]:
    """Smallest overlap of `moving` rotated about Z over one period: the assembled position."""
    best = (math.inf, 0.0)
    for i in range(steps):
        angle = period_deg * i / steps
        v = overlap(fixed, Rot(Z=angle) * moving)
        if v < best[0]:
            best = (v, angle)
        if v < INTERFERENCE_LIMIT:
            break
    return best


def gear_play(a, b, start_deg: float) -> float:
    """Backlash along the line of action: free rotation of the wheel each way until it touches."""

    def touches(delta: float) -> bool:
        turned = Pos(CENTRE_DISTANCE, 0, 0) * Rot(Z=start_deg + delta) * Pos(-CENTRE_DISTANCE, 0, 0)
        return overlap(a, turned * b) >= 1e-4

    free = []
    for sign in (1, -1):
        lo, hi = 0.0, 3.0  # degrees
        for _ in range(18):
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if touches(sign * mid) else (mid, hi)
        free.append(lo)
    wheel_pitch_radius = GEAR_MODULE * GEAR_TEETH[1] / 2
    circumferential = math.radians(sum(free)) * wheel_pitch_radius
    return circumferential * math.cos(math.radians(GEAR_PRESSURE_ANGLE))


def thread_pair_bd_warehouse(case: str):
    from bd_warehouse.thread import IsoThread, MetricTrapezoidalThread

    comp = RADIAL_CLEARANCE / 2  # half on the bolt, half on the nut
    if case == "T1":
        ext = IsoThread(8, 1.25, THREAD_LENGTH, external=True, end_finishes=("fade", "fade"),
                        manufacturing_compensation=comp)
        inn = IsoThread(8, 1.25, THREAD_LENGTH, external=False, end_finishes=("fade", "fade"),
                        manufacturing_compensation=comp)
        nut_od = NUT_OD_T1
    else:
        ext = MetricTrapezoidalThread("10x2", THREAD_LENGTH, external=True,
                                      manufacturing_compensation=comp)
        inn = MetricTrapezoidalThread("10x2", THREAD_LENGTH, external=False,
                                      manufacturing_compensation=comp)
        nut_od = NUT_OD_T2
    # The core and the bore sit in the middle of the thread's `interference` band: a body surface
    # that coincides with the thread root makes OCCT return an empty or wrong fuse.
    core = Cylinder(ext.root_radius - comp - ext.interference / 2, THREAD_LENGTH, align=None)
    bolt = core.fuse(*ext.solids()).clean()
    ring = Cylinder(nut_od / 2, THREAD_LENGTH, align=None) - Cylinder(
        inn.root_radius + comp + inn.interference / 2, THREAD_LENGTH, align=None
    )
    nut = ring.fuse(*inn.solids()).clean()
    return bolt, nut, 360.0


def gear_pair_bd_warehouse():
    from bd_warehouse.gear import SpurGear

    # No backlash parameter: built nominal, at the theoretical centre distance (H5 fails).
    g1 = SpurGear(GEAR_MODULE, GEAR_TEETH[0], GEAR_PRESSURE_ANGLE, GEAR_FACE)
    g2 = SpurGear(GEAR_MODULE, GEAR_TEETH[1], GEAR_PRESSURE_ANGLE, GEAR_FACE)
    return g1, Pos(CENTRE_DISTANCE, 0, 0) * g2, 360.0 / GEAR_TEETH[1]


def gear_pair_py_gearworks():
    import py_gearworks as pgw

    # Backlash coefficient per gear (x module); mesh_to sums both gears' coefficients.
    coef = GEAR_BACKLASH / GEAR_MODULE / 2
    g1 = pgw.SpurGear(number_of_teeth=GEAR_TEETH[0], module=GEAR_MODULE, height=GEAR_FACE,
                      pressure_angle=math.radians(GEAR_PRESSURE_ANGLE), backlash=coef)
    g2 = pgw.SpurGear(number_of_teeth=GEAR_TEETH[1], module=GEAR_MODULE, height=GEAR_FACE,
                      pressure_angle=math.radians(GEAR_PRESSURE_ANGLE), backlash=coef)
    g2.mesh_to(g1)
    p1, p2 = g1.build_part(), g2.build_part()
    return p1, p2, float(math.dist(g1.center[:2], g2.center[:2]))


def run_case(lib: str, case: str, out: Path) -> dict:
    t0 = time.perf_counter()
    extra: dict = {}
    if lib == "bd_warehouse" and case in ("T1", "T2"):
        a, b, period = thread_pair_bd_warehouse(case)
    elif lib == "bd_warehouse" and case == "G1":
        a, b, period = gear_pair_bd_warehouse()
    elif lib == "py_gearworks" and case == "G1":
        a, b, distance = gear_pair_py_gearworks()
        period = None
        extra["centre_distance"] = round(distance, 4)
    else:
        return {"skipped": "case not offered by this library"}
    build_s = time.perf_counter() - t0

    report = {"build_s": round(build_s, 2), "a": solid_report(a), "b": solid_report(b), **extra}
    if period is None:
        report["overlap_mm3"] = round(overlap(a, b), 4)
        report["phase_deg"] = None
        angle = 0.0
    else:
        v, angle = best_phase(a, b, period, PHASE_STEPS)
        report["overlap_mm3"] = round(v, 4)
        report["phase_deg"] = round(angle, 2)
    if case == "G1":
        report["backlash_mm"] = round(gear_play(a, b, angle), 3)
        b = Pos(CENTRE_DISTANCE, 0, 0) * Rot(Z=angle) * Pos(-CENTRE_DISTANCE, 0, 0) * b
    elif period is not None:
        b = Rot(Z=angle) * b
    try:
        export_to(a, out, f"{case}-a")
        export_to(b, out, f"{case}-b")
        report["export_ok"] = True
    except Exception as exc:  # noqa: BLE001 - H6 records any export failure
        report["export_ok"] = False
        report["export_error"] = repr(exc)
    report["H2"] = report["a"]["ok"] and report["b"]["ok"]
    report["H3"] = report["overlap_mm3"] < INTERFERENCE_LIMIT
    report["H4"] = build_s < TIME_LIMIT
    report["H6"] = report["export_ok"]
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--libs", nargs="*", default=["bd_warehouse", "py_gearworks"])
    parser.add_argument("--cases", nargs="*", default=["T1", "T2", "G1"])
    args = parser.parse_args()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    results = {}
    for lib in args.libs:
        if importlib.util.find_spec(lib) is None:
            continue
        module = __import__(lib)
        out = OUT / stamp / lib
        results[lib] = {"version": getattr(module, "__version__", "?")}
        for case in args.cases:
            try:
                results[lib][case] = run_case(lib, case, out)
            except Exception as exc:  # noqa: BLE001 - a crash is a failed case, not a failed run
                results[lib][case] = {"error": repr(exc)}
            print(lib, case, json.dumps(results[lib][case]))
        (out / "results.json").parent.mkdir(parents=True, exist_ok=True)
        (out / "results.json").write_text(json.dumps(results[lib], indent=2))
    if not results:
        sys.exit("No candidate library importable in this environment.")


if __name__ == "__main__":
    main()
