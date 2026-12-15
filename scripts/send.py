"""Send a sliced 3MF to the printer over the LAN (FTPS upload + MQTT start command).

    python scripts/send.py <sliced.gcode.3mf> [--plate N] [--timelapse]
                           [--trust-new-cert] [--go]
    python scripts/send.py --status

Without `--go` it is a dry run: it validates the file, shows what would be uploaded and the
exact MQTT payload (serial masked), shows the printer's state when it can be reached
(read-only), and stops. With `--go` it refuses unless the printer is idle or finished, prints a
checklist, asks for the last 4 characters of the serial, uploads, starts the print and waits up
to 60 s for the printer to report PREPARE or RUNNING. Ctrl+C before the start command is
published means nothing was started.

Needs LAN Only mode and Developer Mode on the printer; the variables are documented in
.env.example. The printer's certificate is pinned on first use (`--trust-new-cert`).
"""

import argparse
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from light_cad import printer  # noqa: E402

CONFIRM_CHARS = 4  # characters of the serial the user must type to start a print
EXIT_REFUSED = 1  # the send was refused or failed
EXIT_USAGE = 2  # bad arguments or an unusable file
EXIT_INTERRUPTED = 130  # Ctrl+C


@dataclass
class Deps:
    """Everything that touches the outside world, replaceable by tests."""

    config: printer.PrinterConfig
    pins: printer.PinStore
    mqtt_factory: Callable = printer.default_mqtt_client
    ftp_factory: Callable = printer.default_ftp_client
    ask: Callable[[str], str] = input
    out: Callable[[str], None] = print
    status_timeout: float = printer.STATUS_TIMEOUT
    start_timeout: float = printer.START_TIMEOUT
    extra: dict = field(default_factory=dict)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("file", nargs="?", type=Path, help="sliced .gcode.3mf")
    parser.add_argument("--plate", type=int, default=1, help="plate number inside the file")
    parser.add_argument("--timelapse", action="store_true", help="record a timelapse")
    parser.add_argument(
        "--trust-new-cert",
        action="store_true",
        help="pin the printer's certificate if it has none yet (first use, own network only)",
    )
    parser.add_argument("--go", action="store_true", help="really send it (default: dry run)")
    parser.add_argument("--status", action="store_true", help="read-only printer status")
    return parser


def connect_mqtt(deps: Deps, trust_new: bool) -> printer.MqttLink:
    link = printer.MqttLink(
        deps.config,
        lambda der: deps.pins.verify(deps.config.serial, der, trust_new),
        deps.mqtt_factory,
    )
    link.connect()
    return link


def _show_state(deps: Deps, state: dict) -> None:
    deps.out(f"printer {deps.config.masked_serial}: {printer.describe_state(state)}")


def _show_plan(deps: Deps, job: printer.SlicedJob, payload: dict) -> None:
    out = deps.out
    out(f"file       : {job.path.name} ({job.size} bytes, md5 {job.md5})")
    out(f"report     : {job.report.summary()}")
    out(f"bed type   : {job.bed_type or 'not recorded in the file'}")
    out(
        "AMS not supported yet: load the filament on the external spool / AMS slot "
        "the slice expects"
    )
    out(f"upload     : ftps://{deps.config.ip}:{printer.FTPS_PORT}/{job.remote_name}")
    topic = printer.masked_topic(deps.config.request_topic, deps.config.serial)
    out(f"MQTT topic : {topic}")
    out("MQTT payload:")
    out(json.dumps(payload, indent=2))


def execute(args: argparse.Namespace, deps: Deps) -> int:
    out = deps.out
    if args.status:
        link = None
        try:
            link = connect_mqtt(deps, args.trust_new_cert)
            _show_state(deps, link.request_status(deps.status_timeout))
            return 0
        except printer.PrinterError as error:
            out(f"error: {error}")
            return EXIT_REFUSED
        finally:
            if link:
                link.close()

    try:
        job = printer.validate_sliced(args.file, args.plate)
    except printer.PrinterError as error:
        out(f"error: {error}")
        return EXIT_USAGE
    payload = printer.project_file_payload(
        job.plate, job.remote_name, job.md5, sequence_id=1, timelapse=args.timelapse,
    )  # fmt: skip
    _show_plan(deps, job, payload)

    link = None
    published = False
    try:
        state: dict = {}
        try:
            link = connect_mqtt(deps, args.trust_new_cert)
            state = link.request_status(deps.status_timeout)
            _show_state(deps, state)
        except printer.PinError as error:
            out(f"error: {error}")
            return EXIT_REFUSED
        except printer.PrinterError as error:
            out(f"printer state unavailable: {error}")
            if args.go:
                return EXIT_REFUSED

        if not args.go:
            out("Dry run: nothing was uploaded or started. Add --go to send it.")
            return 0

        if state.get("gcode_state") not in printer.IDLE_STATES:
            out(
                f"refused: the printer must be {'/'.join(printer.IDLE_STATES)} "
                f"(it reports {state.get('gcode_state', 'nothing')})."
            )
            return EXIT_REFUSED

        out("\nBefore starting, check:")
        out("  - the plate is clear and clean")
        out("  - the right filament is loaded")
        out(f"  - the physical plate matches the bed type of the slice ({job.bed_type or '?'})")
        want = deps.config.serial[-CONFIRM_CHARS:]
        try:
            answer = deps.ask(f"Type the last {CONFIRM_CHARS} characters of the serial to start: ")
        except EOFError:
            answer = ""
        if answer.strip() != want:
            out("Aborted: confirmation did not match. Nothing was started.")
            return EXIT_REFUSED

        ftps = printer.FtpsLink(
            deps.config,
            lambda der: deps.pins.verify(deps.config.serial, der, args.trust_new_cert),
            deps.ftp_factory,
        )
        try:
            ftps.connect()
            out(f"Uploading {job.remote_name} ...")
            sent = ftps.upload(job.path, job.remote_name)
        finally:
            ftps.close()
        out(f"Uploaded, the printer holds {sent} bytes.")

        after = link.start_print(payload)
        published = True
        out("Start command sent; waiting for the printer ...")
        if link.wait_for_state(printer.START_STATES, deps.start_timeout, after):
            out(f"Print started: gcode_state={link.state.get('gcode_state')}")
            return 0
        out(
            f"The printer did not report {'/'.join(printer.START_STATES)} within "
            f"{deps.start_timeout:g} s. The file is uploaded; look at the printer screen "
            "(LAN Only and Developer Mode must be on)."
        )
        return EXIT_REFUSED
    except printer.PrinterError as error:
        out(f"error: {error}")
        return EXIT_REFUSED
    except KeyboardInterrupt:
        out(
            "Interrupted after the start command was sent: check the printer."
            if published
            else "Interrupted: nothing was started."
        )
        return EXIT_INTERRUPTED
    finally:
        if link:
            link.close()


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.status and args.file is None:
        parser.error("give a sliced .gcode.3mf or --status")
    try:
        config = printer.load_config()
    except printer.ConfigError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_USAGE
    return execute(args, Deps(config, printer.PinStore()))


if __name__ == "__main__":
    sys.exit(main())
