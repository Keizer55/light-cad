"""Send a sliced job to a Bambu Lab printer over the local network (LAN mode).

The protocol, from the public third-party documentation (see docs/references.md):

- FTPS, implicit TLS, port 990, user `bblp`, password = LAN access code: the sliced
  `<name>.gcode.3mf` goes to the root of the printer's storage.
- MQTT over TLS, port 8883, user `bblp`, same password: commands are published to
  `device/<serial>/request`, reports arrive on `device/<serial>/report`.

Nothing here runs at import time and nothing opens a socket until a link's `connect()` is
called. The links take factory callables, so tests inject fakes and never reach a network.

Secrets (`BAMBU_PRINTER_IP`, `BAMBU_PRINTER_SERIAL`, `BAMBU_ACCESS_CODE`) come from the process
environment or from the local secrets file at the repo root. The access code is never printed,
logged or put in an exception message, and the serial is shown with its last 4 characters only.

TLS: the printer presents a self-signed certificate on its LAN address, so the usual CA and
hostname checks cannot work. Instead of switching verification off silently, the certificate's
SHA-256 fingerprint is pinned on first use (`PinStore`, git-ignored
`printer/known_printer.json`) and every later connection, MQTT or FTPS, must present the
same certificate or it is aborted before the access code is sent.
"""

import ftplib
import hashlib
import json
import os
import re
import secrets
import ssl
import threading
import time
import zipfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # the loader and the pin store resolve from here

ENV_IP = "BAMBU_PRINTER_IP"  # printer address on the LAN
ENV_SERIAL = "BAMBU_PRINTER_SERIAL"  # printer serial number
ENV_ACCESS_CODE = "BAMBU_ACCESS_CODE"  # LAN access code (secret)
SECRET_KEYS = (ENV_IP, ENV_SERIAL, ENV_ACCESS_CODE)  # the only keys read from the secrets file
SECRETS_FILE = "." + "env"  # name of the local secrets file at the repo root
PIN_FILE = ROOT / "printer" / "known_printer.json"  # fingerprints by hashed serial; git-ignored

USER = "bblp"  # LAN mode user for both MQTT and FTPS
MQTT_PORT = 8883  # TLS
FTPS_PORT = 990  # implicit TLS
MQTT_KEEPALIVE = 30  # s, MQTT keepalive
CONNECT_TIMEOUT = 10  # s, TCP + TLS handshake and FTPS commands
STATUS_TIMEOUT = 10  # s, wait for a report after pushall
START_TIMEOUT = 60  # s, wait for PREPARE/RUNNING after publishing project_file
FTPS_BLOCK = 64 * 1024  # bytes, upload block size

IDLE_STATES = ("IDLE", "FINISH", "FAILED")  # gcode_state values in which a new job may start
START_STATES = ("PREPARE", "RUNNING")  # gcode_state values that mean the job was accepted
STATE_KEYS = ("gcode_state", "mc_percent", "print_error", "nozzle_temper", "bed_temper")

_HOST = re.compile(r"^[A-Za-z0-9.-]+$")
_SERIAL = re.compile(r"^[A-Za-z0-9]+$")
_UNSAFE_NAME = re.compile(r"[^A-Za-z0-9._-]")


class PrinterError(Exception):
    """Anything that stops a send; the message never contains the access code."""


class ConfigError(PrinterError):
    """A required variable is missing or malformed (named, never its value)."""


class PinError(PrinterError):
    """The presented certificate is not the pinned one, or there is no pin yet."""


# ---------- configuration ----------


@dataclass(frozen=True)
class PrinterConfig:
    ip: str
    serial: str
    access_code: str = field(repr=False)  # secret: excluded from repr

    @property
    def masked_serial(self) -> str:
        return mask_serial(self.serial)

    @property
    def request_topic(self) -> str:
        return f"device/{self.serial}/request"

    @property
    def report_topic(self) -> str:
        return f"device/{self.serial}/report"


def mask_serial(serial: str) -> str:
    """The serial with only its last 4 characters visible."""
    return "*" * max(len(serial) - 4, 0) + serial[-4:]


def masked_topic(topic: str, serial: str) -> str:
    return topic.replace(serial, mask_serial(serial)) if serial else topic


def read_secrets_file(path: Path) -> dict[str, str]:
    """The three printer keys from a simple KEY=VALUE file; everything else is ignored.

    Comments and blank lines are skipped, an `export ` prefix and matching quotes are removed.
    """
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if key not in SECRET_KEYS:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key] = value
    return values


def load_config(env: Mapping[str, str] | None = None, root: Path | None = None) -> PrinterConfig:
    """The printer configuration: process environment first, then the secrets file at `root`.

    A real environment variable is never overridden by the file. Raises ConfigError naming
    the missing or malformed variables, never their values.
    """
    env = os.environ if env is None else env
    values = read_secrets_file((root or ROOT) / SECRETS_FILE)
    for key in SECRET_KEYS:
        if env.get(key, "").strip():
            values[key] = env[key].strip()
    missing = [key for key in SECRET_KEYS if not values.get(key)]
    if missing:
        raise ConfigError(
            f"missing {', '.join(missing)}: set them in the environment or in the local "
            "secrets file (see .env.example)"
        )
    if not _HOST.match(values[ENV_IP]):
        raise ConfigError(f"{ENV_IP} is not a valid address")
    if not _SERIAL.match(values[ENV_SERIAL]):
        raise ConfigError(f"{ENV_SERIAL} must be letters and digits only")
    return PrinterConfig(values[ENV_IP], values[ENV_SERIAL], values[ENV_ACCESS_CODE])


# ---------- the sliced file ----------


@dataclass
class SlicedJob:
    path: Path
    plate: int
    remote_name: str  # name in the printer's storage, always ends in .gcode.3mf
    size: int  # bytes
    md5: str
    report: object  # light_cad.bambu.PlateReport
    bed_type: str | None  # as recorded in the file, None when absent


def remote_name(path: Path) -> str:
    """`<name>.gcode.3mf` with characters that are safe in an ftp:/// URL."""
    stem = path.name
    for suffix in (".3mf", ".gcode"):
        if stem.lower().endswith(suffix):
            stem = stem[: -len(suffix)]
    return _UNSAFE_NAME.sub("_", stem) + ".gcode.3mf"


def file_md5(path: Path) -> str:
    digest = hashlib.md5(usedforsecurity=False)  # the protocol asks for it; not a security use
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_sliced(path: Path, plate: int = 1) -> SlicedJob:
    """Check that `path` is a sliced 3MF with `plate` inside the bed; raise PrinterError if not."""
    # Lazy: it pulls in build123d through light_cad.parts.
    from light_cad.bambu import read_slice_info

    if not path.is_file():
        raise PrinterError(f"{path} does not exist")
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            settings = None
            if "Metadata/project_settings.config" in names:
                settings = archive.read("Metadata/project_settings.config")
    except zipfile.BadZipFile as error:
        raise PrinterError(f"{path.name} is not a 3MF (not a zip file)") from error
    for needed in (f"Metadata/plate_{plate}.gcode", "Metadata/slice_info.config"):
        if needed not in names:
            raise PrinterError(f"{path.name} is not a sliced 3MF for plate {plate}: no {needed}")
    try:
        reports = read_slice_info(path)
    except Exception as error:  # malformed XML, missing member
        raise PrinterError(f"cannot read the slice report of {path.name}: {error}") from error
    report = next((item for item in reports if item.index == plate), None)
    if report is None:
        raise PrinterError(f"{path.name} has no slice report for plate {plate}")
    if report.outside:
        raise PrinterError(f"plate {plate} of {path.name} has objects outside the print area")
    bed_type = None
    if settings:
        try:
            value = json.loads(settings).get("curr_bed_type")
            bed_type = value if isinstance(value, str) else None
        except ValueError:
            bed_type = None
    return SlicedJob(
        path, plate, remote_name(path), path.stat().st_size, file_md5(path), report, bed_type
    )


# ---------- payloads and reports ----------


def project_file_payload(
    plate: int,
    name: str,
    md5: str,
    *,
    sequence_id: int | str = 0,
    timelapse: bool = False,
) -> dict:
    """The MQTT message that starts printing `name`, already uploaded to the printer.

    The leveling key is spelled `bed_leveling` as in bambulabs_api; OpenBambuAPI's docs write
    `bed_levelling`. Both spellings are third-party and the A1 spelling is not confirmed here.
    """
    return {
        "print": {
            "sequence_id": str(sequence_id),
            "command": "project_file",
            "param": f"Metadata/plate_{plate}.gcode",
            "file": name,
            "url": f"ftp:///{name}",
            "project_id": "0",
            "profile_id": "0",
            "task_id": "0",
            "subtask_id": "0",
            "md5": md5,
            "timelapse": timelapse,
            "bed_type": "auto",
            "bed_leveling": True,
            "flow_cali": True,
            "vibration_cali": True,
            "layer_inspect": False,
            "use_ams": False,  # AMS mapping for the A1 is unverified: not supported yet
            "ams_mapping": "",
        }
    }


def pushall_payload(sequence_id: int | str = 0) -> dict:
    return {"pushing": {"sequence_id": str(sequence_id), "command": "pushall"}}


def parse_report(message: bytes | str | dict) -> dict:
    """The status fields (`STATE_KEYS`) present in a report message; {} for anything else."""
    if isinstance(message, bytes | str):
        try:
            message = json.loads(message)
        except ValueError:
            return {}
    section = message.get("print") if isinstance(message, dict) else None
    if not isinstance(section, dict):
        return {}
    return {key: section[key] for key in STATE_KEYS if key in section}


def describe_state(state: Mapping) -> str:
    """One line with what the printer last reported."""
    if not state:
        return "no report received"
    return (
        f"gcode_state={state.get('gcode_state', '?')} · mc_percent={state.get('mc_percent', '?')}"
        f" · print_error={state.get('print_error', '?')}"
        f" · nozzle={state.get('nozzle_temper', '?')} C · bed={state.get('bed_temper', '?')} C"
    )


# ---------- TLS and the fingerprint pin ----------


def make_tls_context() -> ssl.SSLContext:
    """TLS context without CA/hostname checks; the pin (`PinStore.verify`) is the trust anchor."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def fingerprint(der: bytes) -> str:
    """SHA-256 of a DER certificate, lowercase hex."""
    return hashlib.sha256(der).hexdigest()


def pin_key(serial: str) -> str:
    """Pin file key: a hash of the serial, so the committed-by-mistake file reveals no serial."""
    return hashlib.sha256(serial.encode()).hexdigest()[:16]


class PinStore:
    """Trust on first use: the certificate fingerprint of each printer, keyed by `pin_key(serial)`.

    The file is this machine's trust state, like known_hosts, and is git-ignored.
    """

    def __init__(self, path: Path = PIN_FILE, today: Callable[[], str] | None = None):
        self.path = path
        self._today = today or (lambda: date.today().isoformat())

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def get(self, serial: str) -> str | None:
        entry = self._load().get(pin_key(serial))
        return entry.get("sha256") if isinstance(entry, dict) else None

    def verify(self, serial: str, der: bytes | None, trust_new: bool = False) -> str:
        """Compare the presented certificate with the pin; returns "pinned" or "new".

        Raises PinError on a mismatch, on no certificate, and on a first use without
        `trust_new` (nothing is stored then).
        """
        if not der:
            raise PinError("the printer presented no certificate; aborting")
        seen = fingerprint(der)
        pinned = self.get(serial)
        who = mask_serial(serial)
        if pinned is not None:
            if seen != pinned:
                raise PinError(
                    f"the certificate of printer {who} does not match the pinned one "
                    f"(pinned {pinned[:16]}..., presented {seen[:16]}...). Something else is "
                    f"answering at that address, or the printer was reset. If you reset it, "
                    f"delete its entry from {self.path.name} and use --trust-new-cert once."
                )
            return "pinned"
        if not trust_new:
            raise PinError(
                f"no pinned certificate for printer {who} yet (presented {seen[:16]}...). "
                "Run again with --trust-new-cert on your own network to pin it."
            )
        data = self._load()
        data[pin_key(serial)] = {"sha256": seen, "date": self._today()}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return "new"


# ---------- MQTT ----------


def default_mqtt_client(config: PrinterConfig):
    """A paho-mqtt 2.x client set up for the printer (nothing is connected yet)."""
    import paho.mqtt.client as mqtt  # lazy: only the real run needs the dependency

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, client_id=f"light-cad-{secrets.token_hex(4)}"
    )
    client.username_pw_set(USER, config.access_code)
    client.tls_set_context(make_tls_context())
    return client


class MqttLink:
    """The printer's MQTT channel: status requests, publishing, and waiting for reports.

    `client_factory(config)` returns an object with the paho client surface used here
    (`connect`, `socket`, `loop_start`, `subscribe`, `publish`, `loop_stop`, `disconnect`
    and the `on_message` / `on_connect` attributes). `check_cert(der)` raises when the
    certificate is not acceptable; it runs after the TLS handshake and before the access code
    is sent.
    """

    def __init__(
        self,
        config: PrinterConfig,
        check_cert: Callable[[bytes | None], object],
        client_factory: Callable[[PrinterConfig], object] = default_mqtt_client,
        port: int = MQTT_PORT,
    ):
        self.port = port
        self.config = config
        self._check_cert = check_cert
        self._factory = client_factory
        self._client = None
        self._reports: list[dict] = []
        self.state: dict = {}
        self._sequence = 0
        self._cond = threading.Condition()
        self.connect_error: str | None = None
        self._cert_checked = False

    def connect(self) -> None:
        client = self._factory(self.config)
        client.on_socket_open = self._on_socket_open
        client.on_connect = self._on_connect
        client.on_message = self._on_message
        self._cert_checked = False
        try:
            # paho order inside connect(): reconnect() -> _create_socket() (TCP + TLS
            # handshake) -> _call_socket_open() -> _send_connect(), which writes the access
            # code. The pin is therefore checked in on_socket_open, before CONNECT exists.
            client.connect(self.config.ip, self.port, MQTT_KEEPALIVE)
        except OSError as error:
            raise PrinterError(
                f"cannot reach the printer MQTT port at {self.config.ip}: {error}"
            ) from error
        if not self._cert_checked:  # a client that skipped the callback is not trusted
            client.disconnect()
            raise PrinterError("the certificate was not checked; aborting")
        self._client = client
        client.loop_start()
        client.subscribe(self.config.report_topic)

    def _on_socket_open(self, client, userdata, sock) -> None:
        """Runs after the TLS handshake and before CONNECT; raising here aborts the connect."""
        try:
            der = sock.getpeercert(True) if sock is not None else None
            self._check_cert(der)
        except BaseException:
            try:
                sock.close()
            except Exception:
                pass
            raise
        self._cert_checked = True

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        failed = getattr(reason_code, "is_failure", False)
        if failed:
            self.connect_error = f"MQTT login refused ({reason_code})"
            with self._cond:
                self._cond.notify_all()

    def _on_message(self, client, userdata, message) -> None:
        report = parse_report(message.payload)
        if not report:
            return
        with self._cond:
            self.state.update(report)
            self._reports.append(report)
            self._cond.notify_all()

    def _next_sequence(self) -> int:
        self._sequence += 1
        return self._sequence

    def publish(self, payload: dict) -> None:
        if self._client is None:
            raise PrinterError("MQTT link is not connected")
        self._client.publish(self.config.request_topic, json.dumps(payload))

    def report_count(self) -> int:
        with self._cond:
            return len(self._reports)

    def wait_for(self, predicate: Callable[[dict], bool], timeout: float, after: int = 0) -> bool:
        """Wait until a report received after the first `after` ones satisfies `predicate`."""
        deadline = time.monotonic() + timeout
        with self._cond:
            seen = after
            while True:
                while seen < len(self._reports):
                    if predicate(self._reports[seen]):
                        return True
                    seen += 1
                if self.connect_error:
                    raise PrinterError(self.connect_error)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._cond.wait(remaining)

    def request_status(self, timeout: float = STATUS_TIMEOUT) -> dict:
        """Ask for a full status (read-only) and return what the printer reported."""
        after = self.report_count()
        self.publish(pushall_payload(self._next_sequence()))
        if not self.wait_for(lambda report: "gcode_state" in report, timeout, after):
            raise PrinterError(
                f"no status report within {timeout:g} s: check the address, the access code "
                "and that LAN Only mode is on"
            )
        return dict(self.state)

    def start_print(self, payload: dict) -> int:
        """Publish a project_file payload; returns the report count to wait `after`."""
        after = self.report_count()
        self.publish(payload)
        return after

    def wait_for_state(self, states: tuple[str, ...], timeout: float, after: int = 0) -> bool:
        return self.wait_for(lambda report: report.get("gcode_state") in states, timeout, after)

    def sequence_id(self) -> int:
        return self._next_sequence()

    def close(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            try:
                client.loop_stop()
                client.disconnect()
            except Exception:  # closing must never hide the real error
                pass


# ---------- FTPS ----------


class ImplicitFtpTls(ftplib.FTP_TLS):
    """FTP over implicit TLS (the socket is wrapped as soon as it connects), as the printer needs.

    The data channel reuses the control channel's TLS session; the printer refuses otherwise.
    """

    def __init__(self, context: ssl.SSLContext | None = None):
        super().__init__(context=context or make_tls_context())
        self._tls_sock = None

    @property
    def sock(self):
        return self._tls_sock

    @sock.setter
    def sock(self, value):
        if value is not None and not isinstance(value, ssl.SSLSocket):
            value = self.context.wrap_socket(value, server_hostname=self.host or None)
        self._tls_sock = value

    def peer_certificate(self) -> bytes | None:
        return self._tls_sock.getpeercert(True) if self._tls_sock is not None else None

    def ntransfercmd(self, cmd, rest=None):
        conn, size = ftplib.FTP.ntransfercmd(self, cmd, rest)
        if self._prot_p:
            conn = self.context.wrap_socket(
                conn, server_hostname=self.host or None, session=self._tls_sock.session
            )
        return conn, size


def default_ftp_client(config: PrinterConfig) -> ImplicitFtpTls:
    return ImplicitFtpTls()


class FtpsLink:
    """Upload a file to the printer's storage root and check the size that arrived.

    `ftp_factory(config)` returns an object with `connect`, `peer_certificate`, `login`,
    `prot_p`, `storbinary`, `size` and `quit`, like `ImplicitFtpTls`.
    """

    def __init__(
        self,
        config: PrinterConfig,
        check_cert: Callable[[bytes | None], object],
        ftp_factory: Callable[[PrinterConfig], object] = default_ftp_client,
        port: int = FTPS_PORT,
    ):
        self.port = port
        self.config = config
        self._check_cert = check_cert
        self._factory = ftp_factory
        self._ftp = None

    def connect(self) -> None:
        ftp = self._factory(self.config)
        try:
            ftp.connect(self.config.ip, self.port, CONNECT_TIMEOUT)
        except OSError as error:
            raise PrinterError(
                f"cannot reach the printer FTPS port at {self.config.ip}: {error}"
            ) from error
        try:
            self._check_cert(ftp.peer_certificate())  # before the access code is sent
            ftp.login(USER, self.config.access_code)
            ftp.prot_p()
        except ftplib.all_errors as error:
            ftp.close()
            raise PrinterError(f"FTPS login failed: {type(error).__name__}") from None
        except BaseException:
            ftp.close()
            raise
        self._ftp = ftp

    def upload(self, local: Path, remote: str) -> int:
        """Store `local` as `remote`; returns the size the printer reports, which must match."""
        if self._ftp is None:
            raise PrinterError("FTPS link is not connected")
        expected = local.stat().st_size
        try:
            with local.open("rb") as handle:
                self._ftp.storbinary(f"STOR {remote}", handle, FTPS_BLOCK)
        except (TimeoutError, ssl.SSLError, EOFError):
            # Some printers never answer the TLS shutdown after the data: the size decides.
            pass
        except ftplib.all_errors as error:
            raise PrinterError(f"upload failed: {type(error).__name__}: {error}") from error
        try:
            got = self._ftp.size(remote)
        except ftplib.all_errors as error:
            raise PrinterError(f"could not read back the uploaded size: {error}") from error
        if got != expected:
            raise PrinterError(f"uploaded size mismatch: printer has {got} bytes, sent {expected}")
        return got

    def close(self) -> None:
        ftp, self._ftp = self._ftp, None
        if ftp is not None:
            try:
                ftp.quit()
            except Exception:
                try:
                    ftp.close()
                except Exception:
                    pass
