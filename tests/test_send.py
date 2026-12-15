"""Sending a sliced job to the printer (light_cad/printer.py, scripts/send.py).

Everything runs on fakes: no socket is opened and no printer or real secrets file is touched.
Files are written to tmp_path only.
"""

import importlib.util
import json
import shutil
import socket
import ssl
import subprocess
import threading
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("build123d")  # light_cad.bambu, used to read the slice report, needs it

from light_cad import printer  # noqa: E402
from light_cad.parts import ROOT  # noqa: E402

CODE = "s3cr3t-c0de-9917"  # fake access code; must never appear in any output
SERIAL = "01P00A123456789"
IP = "192.168.1.50"
CERT = b"fake-der-certificate"
OTHER_CERT = b"another-der-certificate"
ENV = {printer.ENV_IP: IP, printer.ENV_SERIAL: SERIAL, printer.ENV_ACCESS_CODE: CODE}

spec = importlib.util.spec_from_file_location("send_script", ROOT / "scripts" / "send.py")
send = importlib.util.module_from_spec(spec)
spec.loader.exec_module(send)


def slice_info(outside: bool = False) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<config><plate>
  <metadata key="index" value="1"/>
  <metadata key="prediction" value="600"/>
  <metadata key="weight" value="5.0"/>
  <metadata key="outside" value="{str(outside).lower()}"/>
  <filament id="1" type="PLA" used_m="1.0" used_g="3.0"/>
</plate></config>"""


def sliced(path: Path, plate: int = 1, outside: bool = False) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Metadata/slice_info.config", slice_info(outside))
        archive.writestr(f"Metadata/plate_{plate}.gcode", "; gcode")
        archive.writestr(
            "Metadata/project_settings.config", json.dumps({"curr_bed_type": "Textured PEI Plate"})
        )
    return path


# ---------- fakes ----------


class FakeSocket:
    def __init__(self, cert):
        self.cert = cert

    def getpeercert(self, binary_form=False):
        return self.cert


class FakeMqttClient:
    """Stands in for a paho client; answers pushall and project_file like a printer would."""

    def __init__(self, state="IDLE", cert=CERT, after_start="PREPARE", log=None):
        self.state, self.cert, self.after_start = state, cert, after_start
        self.log = log if log is not None else []
        self.published = []
        self.on_message = None
        self.on_connect = None
        self.on_socket_open = None

    def connect(self, host, port, keepalive):
        self.log.append("mqtt.connect")
        self.on_socket_open(self, None, FakeSocket(self.cert))  # like paho: before CONNECT
        self.log.append("mqtt.send_connect")

    def socket(self):
        return FakeSocket(self.cert)

    def loop_start(self):
        pass

    def loop_stop(self):
        pass

    def disconnect(self):
        self.log.append("mqtt.disconnect")

    def subscribe(self, topic):
        pass

    def _report(self, **fields):
        body = json.dumps({"print": fields}).encode()
        self.on_message(self, None, SimpleNamespace(payload=body))

    def publish(self, topic, payload):
        body = json.loads(payload)
        self.published.append((topic, body))
        if "pushing" in body:
            self._report(gcode_state=self.state, mc_percent=0, print_error=0, nozzle_temper=25.0)
        elif body.get("print", {}).get("command") == "project_file":
            self.log.append("mqtt.publish_project_file")
            if self.after_start:
                self._report(gcode_state=self.after_start)


class FakeFtp:
    def __init__(self, log, cert=CERT, size_delta=0):
        self.log, self.cert, self.size_delta = log, cert, size_delta
        self.stored = {}

    def connect(self, host, port, timeout):
        self.log.append("ftp.connect")

    def peer_certificate(self):
        return self.cert

    def login(self, user, password):
        self.log.append("ftp.login")

    def prot_p(self):
        pass

    def storbinary(self, cmd, handle, blocksize):
        self.log.append("ftp.upload")
        self.stored[cmd.removeprefix("STOR ")] = handle.read()

    def size(self, name):
        return len(self.stored[name]) + self.size_delta

    def quit(self):
        pass

    def close(self):
        pass


def make_deps(tmp_path, *, state="IDLE", answer=SERIAL[-4:], cert=CERT, after_start="PREPARE"):
    log, lines = [], []
    pins = printer.PinStore(tmp_path / "known_printer.json", today=lambda: "2026-12-02")
    mqtt = FakeMqttClient(state=state, cert=cert, after_start=after_start, log=log)
    ftp = FakeFtp(log, cert=cert)
    deps = send.Deps(
        config=printer.PrinterConfig(IP, SERIAL, CODE),
        pins=pins,
        mqtt_factory=lambda config: mqtt,
        ftp_factory=lambda config: ftp,
        ask=lambda prompt: answer,
        out=lines.append,
        status_timeout=0.05,
        start_timeout=0.05,
    )
    return deps, mqtt, ftp, log, lines


def run(tmp_path, argv, **kwargs):
    deps, mqtt, ftp, log, lines = make_deps(tmp_path, **kwargs)
    args = send.build_parser().parse_args(argv)
    code = send.execute(args, deps)
    return code, mqtt, ftp, log, "\n".join(lines)


@pytest.fixture
def job(tmp_path):
    return sliced(tmp_path / "part.gcode.3mf")


@pytest.fixture
def pinned(tmp_path):
    printer.PinStore(tmp_path / "known_printer.json").verify(SERIAL, CERT, trust_new=True)


# ---------- payload ----------


def test_payload_is_the_documented_project_file_message():
    payload = printer.project_file_payload(2, "a.gcode.3mf", "abc", sequence_id=7)["print"]
    assert payload["command"] == "project_file"
    assert payload["param"] == "Metadata/plate_2.gcode"
    assert payload["file"] == "a.gcode.3mf"
    assert payload["url"] == "ftp:///a.gcode.3mf"
    assert payload["md5"] == "abc"
    assert payload["sequence_id"] == "7"
    assert payload["bed_leveling"] is True
    assert payload["use_ams"] is False and payload["ams_mapping"] == ""
    assert payload["timelapse"] is False
    timelapse = printer.project_file_payload(1, "a.gcode.3mf", "abc", timelapse=True)
    assert timelapse["print"]["timelapse"] is True


def test_serial_is_masked_to_its_last_four():
    assert printer.mask_serial(SERIAL) == "*" * (len(SERIAL) - 4) + SERIAL[-4:]
    topic = printer.masked_topic(f"device/{SERIAL}/request", SERIAL)
    assert SERIAL not in topic and topic.endswith(f"{SERIAL[-4:]}/request")
    assert CODE not in repr(printer.PrinterConfig(IP, SERIAL, CODE))


def test_parse_report_keeps_only_status_fields():
    body = json.dumps({"print": {"gcode_state": "RUNNING", "mc_percent": 3, "wifi_signal": "-40"}})
    assert printer.parse_report(body) == {"gcode_state": "RUNNING", "mc_percent": 3}
    assert printer.parse_report(b"not json") == {}
    assert printer.parse_report({"info": {}}) == {}


# ---------- configuration ----------


def test_environment_wins_over_the_secrets_file(tmp_path):
    (tmp_path / printer.SECRETS_FILE).write_text(
        f"# comment\n\n{printer.ENV_IP}=10.0.0.9\nexport {printer.ENV_SERIAL}='FILESERIAL1'\n"
        f'{printer.ENV_ACCESS_CODE}="filecode"\nOTHER_KEY=ignored\n',
        encoding="utf-8",
    )
    config = printer.load_config({printer.ENV_IP: IP}, root=tmp_path)
    assert config.ip == IP  # the real variable wins
    assert config.serial == "FILESERIAL1" and config.access_code == "filecode"
    assert "OTHER_KEY" not in printer.read_secrets_file(tmp_path / printer.SECRETS_FILE)


def test_missing_variables_are_named_without_values(tmp_path):
    with pytest.raises(printer.ConfigError) as caught:
        printer.load_config({printer.ENV_IP: IP, printer.ENV_SERIAL: SERIAL}, root=tmp_path)
    message = str(caught.value)
    assert printer.ENV_ACCESS_CODE in message and IP not in message and SERIAL not in message
    with pytest.raises(printer.ConfigError, match=printer.ENV_SERIAL):
        printer.load_config({**ENV, printer.ENV_SERIAL: "bad/serial#"}, root=tmp_path)


def test_default_loader_reads_the_repo_root_name():
    assert printer.SECRETS_FILE == "." + "env"
    assert printer.ROOT == ROOT


# ---------- sliced file validation ----------


def test_valid_sliced_file(job):
    result = printer.validate_sliced(job, 1)
    assert result.remote_name == "part.gcode.3mf"
    assert result.size == job.stat().st_size and len(result.md5) == 32
    assert result.bed_type == "Textured PEI Plate"


@pytest.mark.parametrize("kind", ["not-a-zip", "unsliced", "wrong-plate", "outside", "missing"])
def test_invalid_files_are_refused(tmp_path, kind):
    path = tmp_path / "x.3mf"
    if kind == "not-a-zip":
        path.write_text("hello")
    elif kind == "unsliced":
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("3D/3dmodel.model", "<model/>")
    elif kind == "wrong-plate":
        sliced(path, plate=2)
    elif kind == "outside":
        sliced(path, outside=True)
    else:
        path = tmp_path / "nothing.3mf"
    with pytest.raises(printer.PrinterError):
        printer.validate_sliced(path, 1)


def test_remote_name_is_safe():
    assert printer.remote_name(Path("my part (1).3mf")) == "my_part__1_.gcode.3mf"
    assert printer.remote_name(Path("a.gcode.3mf")) == "a.gcode.3mf"


# ---------- dry run, status ----------


def test_dry_run_shows_the_plan_and_never_uploads_or_publishes(tmp_path, job, pinned):
    code, mqtt, ftp, log, text = run(tmp_path, [str(job)])
    assert code == 0
    assert "Dry run" in text and "project_file" in text and "gcode_state=IDLE" in text
    assert "ftp.connect" not in log and "ftp.upload" not in log
    assert "mqtt.publish_project_file" not in log
    assert all("pushing" in body for _, body in mqtt.published)
    assert SERIAL not in text and CODE not in text and SERIAL[-4:] in text


def test_status_is_read_only(tmp_path, pinned):
    code, mqtt, ftp, log, text = run(tmp_path, ["--status"])
    assert code == 0 and "gcode_state=IDLE" in text
    assert [list(body) for _, body in mqtt.published] == [["pushing"]]
    assert CODE not in text and SERIAL not in text


def test_invalid_file_stops_before_any_connection(tmp_path):
    bad = tmp_path / "bad.3mf"
    bad.write_text("x")
    code, _, _, log, text = run(tmp_path, [str(bad), "--go"])
    assert code == send.EXIT_USAGE and log == []


# ---------- --go ----------


def test_go_refuses_when_the_printer_is_running(tmp_path, job, pinned):
    code, _, ftp, log, text = run(tmp_path, [str(job), "--go"], state="RUNNING")
    assert code == send.EXIT_REFUSED and "refused" in text
    assert "ftp.connect" not in log and "mqtt.publish_project_file" not in log


def test_go_aborts_on_a_wrong_confirmation(tmp_path, job, pinned):
    code, _, ftp, log, text = run(tmp_path, [str(job), "--go"], answer="nope")
    assert code == send.EXIT_REFUSED and "Aborted" in text
    assert "ftp.connect" not in log and "mqtt.publish_project_file" not in log


def test_go_uploads_then_publishes_then_waits_for_prepare(tmp_path, job, pinned):
    code, mqtt, ftp, log, text = run(tmp_path, [str(job), "--go"])
    assert code == 0 and "Print started: gcode_state=PREPARE" in text
    assert log.index("ftp.upload") < log.index("mqtt.publish_project_file")
    assert ftp.stored["part.gcode.3mf"] == job.read_bytes()
    topic, body = mqtt.published[-1]
    assert topic == f"device/{SERIAL}/request"
    assert body["print"]["md5"] == printer.file_md5(job)
    assert CODE not in text and SERIAL not in text


def test_go_reports_when_the_printer_never_starts(tmp_path, job, pinned):
    code, _, _, _, text = run(tmp_path, [str(job), "--go"], after_start=None)
    assert code == send.EXIT_REFUSED and "did not report" in text


def test_a_wrong_upload_size_never_publishes(tmp_path, job, pinned):
    deps, mqtt, ftp, log, lines = make_deps(tmp_path)
    ftp.size_delta = -1
    args = send.build_parser().parse_args([str(job), "--go"])
    assert send.execute(args, deps) == send.EXIT_REFUSED
    assert "mqtt.publish_project_file" not in log and "size mismatch" in "\n".join(lines)


# ---------- certificate pin ----------


def test_first_use_needs_trust_new_cert_and_stores_the_fingerprint(tmp_path, job):
    code, _, _, log, text = run(tmp_path, [str(job)])
    assert code == send.EXIT_REFUSED and "--trust-new-cert" in text
    assert not (tmp_path / "known_printer.json").exists()

    code, *_ = run(tmp_path, [str(job), "--trust-new-cert"])
    assert code == 0
    stored = json.loads((tmp_path / "known_printer.json").read_text())
    assert stored[printer.pin_key(SERIAL)] == {
        "sha256": printer.fingerprint(CERT),
        "date": "2026-12-02",
    }
    assert CODE not in json.dumps(stored) and SERIAL not in json.dumps(stored)


def test_a_changed_certificate_aborts_before_the_code_is_sent(tmp_path, job, pinned):
    code, mqtt, ftp, log, text = run(tmp_path, [str(job), "--go"], cert=OTHER_CERT)
    assert code == send.EXIT_REFUSED and "does not match the pinned" in text
    assert "ftp.login" not in log and "mqtt.publish_project_file" not in log
    assert "mqtt.send_connect" not in log  # the pin failed before CONNECT was sent


def test_ftps_checks_the_same_pin(tmp_path):
    pins = printer.PinStore(tmp_path / "pins.json")
    pins.verify(SERIAL, CERT, trust_new=True)
    log = []
    config = printer.PrinterConfig(IP, SERIAL, CODE)
    link = printer.FtpsLink(
        config, lambda der: pins.verify(SERIAL, der), lambda c: FakeFtp(log, cert=OTHER_CERT)
    )
    with pytest.raises(printer.PinError):
        link.connect()
    assert "ftp.login" not in log
    assert pins.verify(SERIAL, CERT) == "pinned"


# ---------- the access code never leaks ----------


def test_access_code_is_not_in_errors(tmp_path):
    config = printer.PrinterConfig(IP, SERIAL, CODE)

    class Down(FakeMqttClient):
        def connect(self, host, port, keepalive):
            raise OSError("no route")

    link = printer.MqttLink(config, lambda der: None, lambda c: Down())
    with pytest.raises(printer.PrinterError) as caught:
        link.connect()
    assert CODE not in str(caught.value) and SERIAL not in str(caught.value)

    class BadLogin(FakeFtp):
        def login(self, user, password):
            import ftplib

            raise ftplib.error_perm(f"530 bad login {password}")

    ftps = printer.FtpsLink(config, lambda der: None, lambda c: BadLogin([]))
    with pytest.raises(printer.PrinterError) as caught:
        ftps.connect()
    assert CODE not in str(caught.value)


def test_unreachable_printer_in_dry_run_still_succeeds(tmp_path, job, capsys):
    deps, *_ = make_deps(tmp_path)

    class Down(FakeMqttClient):
        def connect(self, host, port, keepalive):
            raise OSError("no route")

    deps.mqtt_factory = lambda config: Down()
    lines = []
    deps.out = lines.append
    args = send.build_parser().parse_args([str(job)])
    assert send.execute(args, deps) == 0
    text = "\n".join(lines)
    assert "state unavailable" in text and CODE not in text
    assert capsys.readouterr().out == ""


# ---------- real sockets on 127.0.0.1: nothing secret is sent before the pin is checked ----------


@pytest.fixture
def tls_material(tmp_path):
    """A throwaway self-signed certificate: (server context, DER bytes)."""
    if not shutil.which("openssl"):
        pytest.skip("openssl is not installed")
    key, pem = tmp_path / "key.pem", tmp_path / "cert.pem"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
         "-nodes", "-keyout", str(key), "-out", str(pem), "-days", "1", "-subj", "/CN=test"],
        check=True, capture_output=True,
    )  # fmt: skip
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(pem, key)
    return context, ssl.PEM_cert_to_DER_cert(pem.read_text())


class TlsServer:
    """One-shot TLS server on 127.0.0.1: handshakes, optionally greets, records every byte."""

    def __init__(self, context, greeting=b""):
        self.received = b""
        self._greeting = greeting
        self._listener = socket.socket()
        self._listener.bind(("127.0.0.1", 0))
        self._listener.listen(1)
        self._listener.settimeout(10)
        self.port = self._listener.getsockname()[1]
        self._context = context
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        try:
            raw, _ = self._listener.accept()
            raw.settimeout(1.5)
            with self._context.wrap_socket(raw, server_side=True) as conn:
                if self._greeting:
                    conn.sendall(self._greeting)
                try:
                    while chunk := conn.recv(4096):
                        self.received += chunk
                except (TimeoutError, OSError):
                    pass
        except (TimeoutError, OSError):
            pass  # the client hung up during the handshake or never came
        finally:
            self._listener.close()

    def finish(self) -> bytes:
        self._thread.join(15)
        return self.received


LOCAL = printer.PrinterConfig("127.0.0.1", SERIAL, CODE)


def test_real_paho_mismatched_pin_sends_no_connect_packet(tmp_path, tls_material):
    pytest.importorskip("paho.mqtt.client")
    context, der = tls_material
    server = TlsServer(context)
    pins = printer.PinStore(tmp_path / "pins.json")
    pins.verify(SERIAL, OTHER_CERT, trust_new=True)  # pinned to a different certificate
    link = printer.MqttLink(LOCAL, lambda d: pins.verify(SERIAL, d), port=server.port)
    with pytest.raises(printer.PinError) as caught:
        link.connect()
    assert CODE not in str(caught.value)
    assert server.finish() == b""  # no CONNECT, no password: zero bytes after the handshake


def test_real_paho_matching_pin_sends_connect(tmp_path, tls_material):
    pytest.importorskip("paho.mqtt.client")
    context, der = tls_material
    server = TlsServer(context)
    pins = printer.PinStore(tmp_path / "pins.json")
    pins.verify(SERIAL, der, trust_new=True)
    link = printer.MqttLink(LOCAL, lambda d: pins.verify(SERIAL, d), port=server.port)
    link.connect()
    try:
        deadline = 3.0
        while deadline > 0 and not server.received:
            threading.Event().wait(0.1)
            deadline -= 0.1
    finally:
        link.close()
    received = server.finish()
    assert received[:1] == b"\x10"  # MQTT CONNECT
    assert b"bblp" in received


def test_real_paho_unpinned_certificate_sends_nothing(tmp_path, tls_material):
    pytest.importorskip("paho.mqtt.client")
    context, _ = tls_material
    server = TlsServer(context)
    pins = printer.PinStore(tmp_path / "pins.json")
    link = printer.MqttLink(LOCAL, lambda d: pins.verify(SERIAL, d), port=server.port)
    with pytest.raises(printer.PinError, match="--trust-new-cert"):
        link.connect()
    assert server.finish() == b""
    assert not (tmp_path / "pins.json").exists()


@pytest.mark.parametrize("pin", ["wrong", "right"])
def test_real_ftps_login_only_after_the_pin_matches(tmp_path, tls_material, pin):
    context, der = tls_material
    server = TlsServer(context, greeting=b"220 hello\r\n")
    pins = printer.PinStore(tmp_path / "pins.json")
    pins.verify(SERIAL, der if pin == "right" else OTHER_CERT, trust_new=True)
    link = printer.FtpsLink(LOCAL, lambda d: pins.verify(SERIAL, d), port=server.port)
    if pin == "wrong":
        with pytest.raises(printer.PinError):
            link.connect()
        received = server.finish()
        assert b"USER" not in received and b"PASS" not in received and CODE.encode() not in received
    else:
        # The fake server answers nothing after the greeting, so the login times out; what
        # matters is that USER is only sent now that the pin matched, and the code is no error text.
        with pytest.raises(printer.PrinterError) as caught:
            link.connect()
        assert CODE not in str(caught.value)
        assert b"USER bblp" in server.finish()
