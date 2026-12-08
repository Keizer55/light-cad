"""scripts/view.py carga la pieza y apunta al visor de localhost, sin abrir nada."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("build123d")
pytest.importorskip("ocp_viewer")

ROOT = Path(__file__).resolve().parents[1]


def load_view():
    spec = importlib.util.spec_from_file_location("lc_view", ROOT / "scripts" / "view.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_load_part_rejects_unknown_piece():
    with pytest.raises(SystemExit):
        load_view().load_part("does-not-exist")


def test_viewer_url_is_localhost():
    view = load_view()
    assert view.HOST == "127.0.0.1"
    assert view.URL.startswith("http://127.0.0.1:")


def test_viewer_starts_unbuffered_so_dropped_models_are_seen(tmp_path, monkeypatch):
    view = load_view()
    started = []

    class FakeProcess:
        pid = 1

    def fake_popen(cmd, **kwargs):
        started.append(cmd)
        return FakeProcess()

    monkeypatch.setattr(view, "LOG_DIR", tmp_path)
    monkeypatch.setattr(view, "LOG", tmp_path / "ocp-viewer.log")
    monkeypatch.setattr(view, "PID", tmp_path / "ocp-viewer.pid")
    monkeypatch.setattr(view.subprocess, "Popen", fake_popen)

    view.start_viewer()

    (cmd,) = started
    assert cmd[1] == "-u"  # sin búfer: el log tiene que enseñar "No browser registered" al momento
    assert Path(cmd[2]) == view.SERVER


def test_stop_without_pid_says_so(tmp_path, monkeypatch, capsys):
    view = load_view()
    monkeypatch.setattr(view, "PID", tmp_path / "ocp-viewer.pid")
    view.stop_viewer()
    assert "No hay visor arrancado" in capsys.readouterr().out


def test_stop_does_not_kill_a_reused_pid(tmp_path, monkeypatch, capsys):
    view = load_view()
    pid_file = tmp_path / "ocp-viewer.pid"
    # Un proceso vivo que no es el visor, como el que recibiría el pid de un visor muerto.
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        pid_file.write_text(str(other.pid), encoding="utf-8")
        monkeypatch.setattr(view, "PID", pid_file)

        view.stop_viewer()

        assert "No hay visor arrancado" in capsys.readouterr().out
        assert not pid_file.exists()
        assert other.poll() is None  # sigue vivo
    finally:
        other.kill()
        other.wait(timeout=10)


def test_scene_of_a_multi_block_piece_has_one_named_object_per_block():
    scene = load_view().make_scene("lamp-truncated-triangle", None, explode=True)
    assert scene.names == ["bottom", "plate", "middle", "top"]
    assert len(scene.objects) == 4
    assert scene.explode
    assert scene.alphas[scene.names.index("middle")] < 1.0  # el central es translúcido


def test_scene_of_a_single_piece_is_the_whole_piece(capsys):
    scene = load_view().make_scene("calibration-fit", None, explode=True)
    assert scene.names == ["calibration-fit"]
    assert len(scene.objects) == 1
    assert not scene.explode
    assert "no define assembly()" in capsys.readouterr().out
