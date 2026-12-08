"""No image that is in git, or about to be, may say where it was taken."""

import subprocess
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]
SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
UNREADABLE = {".heic", ".heif"}  # Pillow no los abre: no se pueden comprobar
GPS_IFD = 0x8825


def has_location(path: Path) -> bool:
    if b"GPSLatitude" in path.read_bytes():  # XMP, en texto plano
        return True
    with Image.open(path) as image:
        return bool(image.getexif().get_ifd(GPS_IFD))


def repo_files() -> list[Path]:
    """Tracked files plus new ones that git does not ignore."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("needs git and a git checkout")
    paths = (ROOT / name.decode() for name in out.split(b"\0") if name)
    return [path for path in paths if path.is_file()]


def test_no_image_carries_a_location():
    bad = []
    for path in repo_files():
        suffix = path.suffix.lower()
        if suffix in UNREADABLE or (suffix in SUFFIXES and has_location(path)):
            bad.append(path.relative_to(ROOT).as_posix())
    assert not bad, f"remove the location metadata (or convert to JPEG) before committing: {bad}"


@pytest.mark.parametrize("with_gps", [True, False])
def test_has_location_detects_gps(tmp_path, with_gps):
    exif = Image.Exif()
    exif[274] = 6
    if with_gps:
        exif[GPS_IFD] = {1: "N", 2: (1.0, 2.0, 3.0)}
    path = tmp_path / "photo.jpg"
    Image.new("RGB", (8, 8)).save(path, exif=exif)
    assert has_location(path) is with_gps
