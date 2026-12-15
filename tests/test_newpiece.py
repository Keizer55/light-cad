"""light_cad/newpiece.py and the catalog's POST /api/new-piece.

Every folder is made under tmp_path: the real projects/ is never written.
"""

import base64
import importlib.util
import io
import json
import re
import shutil
import subprocess
import threading
from datetime import date
from http.client import HTTPConnection
from pathlib import Path

import pytest
from PIL import Image

from light_cad import newpiece
from light_cad.newpiece import NewPieceError, create_draft, escape_markdown, process_image

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 2)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def image_bytes(fmt="PNG", size=(40, 30), color=(200, 30, 30), **save) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, fmt, **save)
    return buffer.getvalue()


def exif_with_gps(orientation: int | None = None) -> Image.Exif:
    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"  # Make
    exif[0x9286] = "a private comment"  # UserComment
    if orientation:
        exif[0x0112] = orientation
    gps = exif.get_ifd(0x8825)
    gps[1] = "N"
    gps[2] = (41.0, 23.0, 1.0)
    gps[3] = "E"
    gps[4] = (2.0, 10.0, 5.0)
    return exif


def request(**extra) -> dict:
    base = {"name": "Soporte de tubo", "slug": "tube-holder"}
    base.update(extra)
    return base


@pytest.fixture
def projects(tmp_path):
    folder = tmp_path / "projects"
    folder.mkdir()
    return folder


# ---------- validation ----------


@pytest.mark.parametrize(
    "slug",
    ["Tube", "tube_holder", "tube holder", "-tube", "tube-", "tu--be", "a" * 51, "", "tubé", "a.b"]
    + [
        "../x",
        "..",
        "a/b",
        "a\\b",
        "C:",
        "_template",
        ".hidden",
        "con",
        "nul",
        "com1",
        "lpt9",
        "aux",
    ],
)
def test_bad_slugs_are_refused(projects, slug):
    with pytest.raises(NewPieceError) as error:
        create_draft(request(slug=slug), projects)
    assert error.value.status == 422
    assert list(projects.iterdir()) == []


@pytest.mark.parametrize("slug", ["a", "tube-holder", "x1", "a" * 50, "com10", "console"])
def test_good_slugs_are_accepted(projects, slug):
    assert create_draft(request(slug=slug), projects, TODAY)["slug"] == slug


def test_slug_must_be_a_string(projects):
    with pytest.raises(NewPieceError) as error:
        create_draft(request(slug=["a"]), projects)
    assert error.value.status == 422


@pytest.mark.parametrize(
    "payload",
    [
        [],
        "x",
        {"slug": "a"},  # no name
        {"name": "A"},  # no slug
        {"name": "A", "slug": "a", "extra": 1},
        {"name": "A", "slug": "a", "material": "wood"},
        {"name": "A", "slug": "a", "material": None},
        {"name": 5, "slug": "a"},
        {"name": "A", "slug": "a", "purpose": 5},
        {"name": "A", "slug": "a", "measures": {}},
        {"name": "A", "slug": "a", "measures": ["x"]},
        {"name": "A", "slug": "a", "measures": [{"what": "x", "extra": 1}]},
        {"name": "A", "slug": "a", "measures": [{"value": "20"}]},
        {"name": "A", "slug": "a", "measures": [{"value": True}]},
        {"name": "A", "slug": "a", "measures": [{"value": float("inf")}]},
        {"name": "A", "slug": "a", "images": {}},
        {"name": "A", "slug": "a", "images": ["x"]},
        {"name": "A", "slug": "a", "images": [{"data": "x", "name": "evil.jpg"}]},
        {"name": "A", "slug": "a", "images": [{"caption": "x"}]},
        {"name": "A", "slug": "a", "images": [{"data": 5}]},
    ],
)
def test_strict_schema_is_enforced(projects, payload):
    with pytest.raises(NewPieceError) as error:
        create_draft(payload, projects)
    assert error.value.status in (400, 422)
    assert list(projects.iterdir()) == []


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "x" * 81},
        {"name": "   "},
        {"purpose": "x" * 4001},
        {"measures": [{"what": "x" * 121}]},
        {"measures": [{"why": "x" * 301}]},
        {"measures": [{"value": -1}]},
        {"measures": [{"value": 0}]},
        {"measures": [{"value": 10**6}]},
        {"measures": [{"tolerance": -0.1}]},
        {"measures": [{"what": "x"}] * 31},
        {"images": [{"data": "x", "caption": "x" * 201}]},
    ],
)
def test_length_and_range_caps(projects, payload):
    with pytest.raises(NewPieceError) as error:
        create_draft(request(**payload), projects)
    assert error.value.status == 422
    assert list(projects.iterdir()) == []


def test_at_most_ten_images(projects):
    data = b64(image_bytes())
    with pytest.raises(NewPieceError) as error:
        create_draft(request(images=[{"data": data}] * 11), projects)
    assert error.value.status == 422
    assert list(projects.iterdir()) == []


def test_ten_images_are_accepted(projects):
    data = b64(image_bytes())
    result = create_draft(request(images=[{"data": data}] * 10), projects, TODAY)
    assert result["files"] == [
        "README.md",
        "boceto.jpg",
        *[f"referencia-{n}.jpg" for n in range(2, 11)],
    ]


def test_an_existing_folder_is_refused_in_any_case_and_left_alone(projects):
    existing = projects / "Tube-Holder"
    existing.mkdir()
    (existing / "keep.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(NewPieceError) as error:
        create_draft(request(), projects)
    assert error.value.status == 409
    assert (existing / "keep.txt").read_text(encoding="utf-8") == "mine"
    assert [path.name for path in projects.iterdir()] == ["Tube-Holder"]


def test_a_second_draft_with_the_same_slug_is_refused(projects):
    create_draft(request(), projects, TODAY)
    before = (projects / "tube-holder" / "README.md").read_text(encoding="utf-8")
    with pytest.raises(NewPieceError) as error:
        create_draft(request(name="Other"), projects, TODAY)
    assert error.value.status == 409
    assert (projects / "tube-holder" / "README.md").read_text(encoding="utf-8") == before


def test_path_traversal_writes_nothing_outside_the_folder(tmp_path, projects):
    for slug in ["..", "../escape", "..\\escape", "a/../../escape", "/abs", "C:\\x"]:
        with pytest.raises(NewPieceError):
            create_draft(request(slug=slug), projects)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["projects"]
    assert list(projects.iterdir()) == []


def test_image_names_come_from_the_server_never_from_the_client(projects):
    data = b64(image_bytes())
    with pytest.raises(NewPieceError):
        create_draft(request(images=[{"data": data, "filename": "../../evil.jpg"}]), projects)
    result = create_draft(request(images=[{"data": data}, {"data": data}]), projects, TODAY)
    assert sorted(path.name for path in (projects / "tube-holder").iterdir()) == [
        "README.md",
        "boceto.jpg",
        "referencia-2.jpg",
    ]
    assert result["prompt"] == "/new-piece tube-holder"


def test_only_the_draft_folder_is_written_and_no_script(projects):
    create_draft(request(images=[{"data": b64(image_bytes())}]), projects, TODAY)
    assert [path.name for path in projects.iterdir()] == ["tube-holder"]
    assert not list((projects / "tube-holder").glob("*.py"))


# ---------- images ----------


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_jpeg_png_and_webp_are_accepted_and_come_out_as_jpeg(fmt):
    out = process_image(b64(image_bytes(fmt)))
    image = Image.open(io.BytesIO(out))
    assert image.format == "JPEG" and image.size == (40, 30)


def test_gps_exif_is_stripped_from_a_jpeg():
    raw = image_bytes("JPEG", exif=exif_with_gps())
    assert b"SecretCamera" in raw and b"Exif" in raw  # the test input really has it
    assert Image.open(io.BytesIO(raw)).getexif().get_ifd(0x8825)
    out = process_image(b64(raw))
    assert b"SecretCamera" not in out and b"private comment" not in out and b"Exif" not in out
    reread = Image.open(io.BytesIO(out))
    assert not reread.getexif()
    assert not reread.getexif().get_ifd(0x8825)
    assert set(reread.info) <= {"jfif", "jfif_version", "jfif_unit", "jfif_density", "dpi"}
    # No segment other than JFIF (APP0): no EXIF/XMP (APP1), ICC (APP2), IPTC (APP13), comment.
    assert not re.search(rb"\xff[\xe1-\xef\xfe]", _segment_markers(out))


def _segment_markers(jpeg: bytes) -> bytes:
    """The marker bytes of the segments before the scan, to look for metadata segments."""
    markers = bytearray()
    position = 2
    while position + 4 <= len(jpeg) and jpeg[position] == 0xFF:
        marker = jpeg[position + 1]
        markers += bytes([0xFF, marker])
        if marker == 0xDA:  # start of scan: image data follows
            break
        position += 2 + int.from_bytes(jpeg[position + 2 : position + 4], "big")
    return bytes(markers)


def test_icc_profile_xmp_and_comment_are_stripped():
    buffer = io.BytesIO()
    Image.new("RGB", (30, 30), (1, 2, 3)).save(
        buffer, "JPEG", icc_profile=b"ICCPROFILE" + b"\0" * 200, comment=b"hello comment"
    )
    raw = buffer.getvalue()
    assert b"ICCPROFILE" in raw and b"hello comment" in raw
    out = process_image(b64(raw))
    assert b"ICCPROFILE" not in out and b"hello comment" not in out
    assert "icc_profile" not in Image.open(io.BytesIO(out)).info


def test_png_text_chunks_and_exif_are_stripped():
    from PIL.PngImagePlugin import PngInfo

    info = PngInfo()
    info.add_text("Author", "Secret Person")
    info.add_text("Description", "private note", zip=True)
    info.add_itxt("XML:com.adobe.xmp", "<x:xmpmeta>gps 41.38 2.17</x:xmpmeta>")
    raw = image_bytes("PNG", pnginfo=info, exif=exif_with_gps())
    assert b"Secret Person" in raw and b"xmpmeta" in raw
    reread = Image.open(io.BytesIO(raw))
    assert reread.text["Author"] == "Secret Person"
    out = process_image(b64(raw))
    assert b"Secret Person" not in out and b"xmpmeta" not in out and b"SecretCamera" not in out
    assert not Image.open(io.BytesIO(out)).getexif()


def test_exif_orientation_is_applied_and_removed():
    # 40x20 image whose left half is red and right half blue; orientation 6 = rotate 90 CW.
    image = Image.new("RGB", (40, 20), (255, 0, 0))
    image.paste((0, 0, 255), (20, 0, 40, 20))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=95, exif=exif_with_gps(orientation=6))
    out = Image.open(io.BytesIO(process_image(b64(buffer.getvalue()))))
    assert out.size == (20, 40)  # turned upright
    assert not out.getexif()
    top, bottom = out.getpixel((10, 5)), out.getpixel((10, 35))
    assert top[0] > 200 and top[2] < 60  # red went to the top after turning clockwise
    assert bottom[2] > 200 and bottom[0] < 60


def test_transparency_is_flattened_on_white():
    buffer = io.BytesIO()
    Image.new("RGBA", (20, 20), (0, 0, 0, 0)).save(buffer, "PNG")
    pixel = Image.open(io.BytesIO(process_image(b64(buffer.getvalue())))).getpixel((10, 10))
    assert min(pixel) > 250


def test_palette_png_with_transparency_and_16_bit_gray_work():
    palette = Image.new("P", (10, 10), 0)
    palette.putpalette([255, 0, 0] * 256)
    buffer = io.BytesIO()
    palette.save(buffer, "PNG", transparency=0)
    assert Image.open(io.BytesIO(process_image(b64(buffer.getvalue())))).size == (10, 10)
    deep = Image.new("I;16", (10, 10), 30000)
    buffer = io.BytesIO()
    deep.save(buffer, "PNG")
    out = Image.open(io.BytesIO(process_image(b64(buffer.getvalue()))))
    assert out.mode == "RGB"


def test_large_images_are_reduced_to_2400_px_and_under_2_mb():
    noise = Image.effect_noise((3000, 2000), 40)  # grayscale, so the PNG stays under 10 MB
    buffer = io.BytesIO()
    noise.save(buffer, "PNG")
    assert len(buffer.getvalue()) < newpiece.MAX_IMAGE_BYTES
    out = process_image(b64(buffer.getvalue()))
    image = Image.open(io.BytesIO(out))
    assert max(image.size) <= newpiece.MAX_SIDE
    assert abs(image.width / image.height - 1.5) < 0.01  # same proportions
    assert len(out) <= newpiece.MAX_OUT_BYTES


def test_an_image_that_will_not_fit_in_the_budget_is_shrunk_further(monkeypatch):
    monkeypatch.setattr(newpiece, "MAX_OUT_BYTES", 60_000)
    noise = Image.effect_noise((1500, 1000), 60)
    buffer = io.BytesIO()
    noise.save(buffer, "PNG")
    out = process_image(b64(buffer.getvalue()))
    assert len(out) <= 60_000
    assert Image.open(io.BytesIO(out)).width < 1500


def test_an_image_that_cannot_fit_even_when_small_is_refused(monkeypatch):
    monkeypatch.setattr(newpiece, "MAX_OUT_BYTES", 1000)
    buffer = io.BytesIO()
    Image.effect_noise((900, 900), 60).save(buffer, "PNG")
    with pytest.raises(NewPieceError) as error:
        process_image(b64(buffer.getvalue()))
    assert error.value.status == 422


@pytest.mark.parametrize(
    ("raw", "status"),
    [
        (b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>', 415),
        (b"GIF89a\x01\x00\x01\x00\x00\x00\x00;", 415),
        (b"%PDF-1.4 hello", 415),
        (b"BM" + b"\0" * 60, 415),  # BMP
        (b"not an image at all", 415),
        (b"<html><script>alert(1)</script></html>", 415),
    ],
)
def test_non_images_svg_and_gif_are_refused(raw, status):
    with pytest.raises(NewPieceError) as error:
        process_image(b64(raw))
    assert error.value.status == status


def test_gif_and_bmp_made_by_pillow_are_refused():
    for fmt in ("GIF", "BMP", "TIFF"):
        with pytest.raises(NewPieceError) as error:
            process_image(b64(image_bytes(fmt)))
        assert error.value.status == 415


def test_the_format_comes_from_the_bytes_not_from_a_claimed_name():
    with pytest.raises(NewPieceError):
        process_image(b64(image_bytes("GIF")), "boceto.jpg")
    assert process_image(b64(image_bytes("PNG")), "evil.svg")


def test_a_truncated_image_is_refused():
    raw = image_bytes("PNG", size=(200, 200))
    with pytest.raises(NewPieceError) as error:
        process_image(b64(raw[: len(raw) // 2]))
    assert error.value.status == 422


def test_invalid_base64_and_empty_data_are_refused():
    for data in ["***", "abc", "data:image/png;base64,AAAA", ""]:
        with pytest.raises(NewPieceError):
            process_image(data)


def test_oversized_pixel_count_is_refused(monkeypatch):
    monkeypatch.setattr(newpiece, "MAX_PIXELS", 1000)
    with pytest.raises(NewPieceError) as error:
        process_image(b64(image_bytes("PNG", size=(40, 30))))  # 1200 px
    assert error.value.status == 422


def test_a_real_decompression_bomb_is_refused_without_decoding_it(monkeypatch):
    # 60 MP of a single colour compresses to a few kB: small upload, huge decode.
    buffer = io.BytesIO()
    Image.new("L", (10000, 6000), 7).save(buffer, "PNG", compress_level=9)
    assert len(buffer.getvalue()) < 200_000
    with pytest.raises(NewPieceError) as error:
        process_image(b64(buffer.getvalue()))
    assert error.value.status == 422
    assert "megapixels" in str(error.value)


def test_a_decompression_bomb_warning_counts_as_an_error(monkeypatch):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(NewPieceError) as error:
        process_image(b64(image_bytes("PNG", size=(40, 30))))
    assert error.value.status == 422


def test_decoded_size_cap(monkeypatch):
    monkeypatch.setattr(newpiece, "MAX_IMAGE_BYTES", 100)
    with pytest.raises(NewPieceError) as error:
        process_image(b64(image_bytes("PNG", size=(200, 200))))
    assert error.value.status == 413


def test_nothing_is_left_behind_when_an_image_fails(projects):
    good = b64(image_bytes())
    with pytest.raises(NewPieceError):
        create_draft(request(images=[{"data": good}, {"data": b64(b"GIF89a....")}]), projects)
    assert list(projects.iterdir()) == []


def test_cleanup_after_a_failure_while_writing(projects, monkeypatch):
    original = Path.write_bytes

    def boom(self, data):
        if self.name == "referencia-2.jpg":
            raise OSError("disk full")
        return original(self, data)

    monkeypatch.setattr(Path, "write_bytes", boom)
    good = b64(image_bytes())
    with pytest.raises(OSError, match="disk full"):
        create_draft(request(images=[{"data": good}, {"data": good}]), projects, TODAY)
    assert list(projects.iterdir()) == []  # neither the folder nor the temporary one


def test_cleanup_when_the_rename_fails(projects, monkeypatch):
    def fail(src, dst):
        raise PermissionError("locked")

    monkeypatch.setattr(newpiece.os, "rename", fail)
    with pytest.raises(NewPieceError) as error:
        create_draft(request(images=[{"data": b64(image_bytes())}]), projects, TODAY)
    assert error.value.status == 500
    assert list(projects.iterdir()) == []


# ---------- README ----------


def readme_of(projects, **extra) -> str:
    create_draft(request(**extra), projects, TODAY)
    return (projects / "tube-holder" / "README.md").read_text(encoding="utf-8")


def test_readme_follows_the_template_and_marks_what_is_missing(projects):
    text = readme_of(projects)
    assert text.startswith("# Soporte de tubo\n")
    assert "| **Status** | 🔲 specification |" in text
    assert "Request (from the catalog form, 2026-12-02)" in text
    assert "## Sketch" in text and "No image was attached" in text
    assert "### Critical measures" in text
    assert "| ❓ ask the user | ❓ ask the user | ± | |" in text  # no measure was given
    assert "No image" in text
    assert "part.py" not in text  # there is no script to link
    assert "[`" not in text.split("## Specification")[0]  # no link before the specification


def test_readme_lists_the_images_the_measures_and_the_material(projects):
    data = b64(image_bytes())
    text = readme_of(
        projects,
        purpose="Holds a tube.\nSecond line.",
        material="PETG",
        measures=[
            {"what": "Inner diameter", "value": 20.4, "tolerance": 0.2, "why": "fits the tube"},
            {"what": "Wall"},
            {"what": "", "value": None, "tolerance": None, "why": ""},  # empty row: dropped
        ],
        images=[{"data": data, "caption": "Front"}, {"data": data}],
    )
    assert "![Main sketch](boceto.jpg)" in text
    assert "![Reference 2](referencia-2.jpg)" in text
    assert "**Main sketch** (`boceto.jpg`). Front" in text
    assert "No caption." in text
    assert "| Inner diameter | 20.4 | ± 0.2 | fits the tube |" in text
    assert "| Wall | ❓ ask the user | ± | ❓ ask the user |" in text
    assert text.count("\n| ") > 0 and "| **Material** | PETG |" in text
    quote = [line for line in text.splitlines() if line.startswith(">")]
    assert "> What it is for: Holds a tube\\." in quote
    assert "> Second line\\." in quote


def test_readme_images_are_found_by_the_catalog_builder(projects):
    pytest.importorskip("build123d")
    spec = importlib.util.spec_from_file_location(
        "lc_build_catalog", ROOT / "scripts" / "build_catalog.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    create_draft(request(images=[{"data": b64(image_bytes())}]), projects, TODAY)
    readme = projects / "tube-holder" / "README.md"
    assert [path.name for path in module._readme_assets(readme)] == ["boceto.jpg"]
    meta = module._readme_meta(readme)
    assert meta["title"] == "Soporte de tubo"
    assert "What it is for" not in meta["description"]  # only the first blockquote
    assert meta["status"] == "🔲 specification"


HOSTILE = [
    "| a | b |\n| --- | --- |",
    "# Heading\n## Another\n---\n===",
    "[click](javascript:alert(1)) ![x](http://evil/x.png) <script>alert(1)</script>",
    "<img src=x onerror=alert(1)> &lt;b&gt; &amp; &#x3C;",
    "http://evil.example and www.evil.example and me@evil.example",
    "`code` ```fence``` ~~~ - item\n1. item\n+ item\n* item\n> quote",
    "line\\\n\\# escaped",
    "<!-- comment --> <a href='x'>t</a> [ref]: http://x",
    "x" * 100 + "\u202e\u200b\x00\x07done",
]


MARKED = ROOT / "web" / "vendor" / "marked.esm.js"


def render_with_marked(documents: list[str]) -> list[str] | None:
    """HTML of each document as the catalog's own `marked` renders it (None without node)."""
    node = shutil.which("node")
    if node is None:
        return None
    script = (
        "import {marked} from process.argv[1];"
        "const docs = JSON.parse(process.argv[2]);"
        "marked.use({gfm: true, breaks: false});"
        "console.log(JSON.stringify(docs.map((d) => marked.parse(d))));"
    ).replace("process.argv[1]", json.dumps(MARKED.as_uri()))
    done = subprocess.run(
        [node, "--input-type=module", "-e", script, "x", json.dumps(documents)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_escape_markdown_escapes_every_ascii_punctuation_character():
    out = escape_markdown("a|b#c[d](e)<f>&g*h_i`j~k!l:m\\n")
    assert out == "a\\|b\\#c\\[d\\]\\(e\\)\\<f\\>\\&g\\*h\\_i\\`j\\~k\\!l\\:m\\\\n"
    assert escape_markdown("www.evil.example") == "www\\.evil\\.example"
    assert escape_markdown("plain words 123") == "plain words 123"


def hostile_readme(projects, text: str, slug: str) -> str:
    name = text.replace("\n", " ")[:80]
    create_draft(
        request(
            slug=slug,
            name=name,
            purpose=text,
            measures=[{"what": name, "value": 1, "why": name}],
            images=[{"data": b64(image_bytes()), "caption": name}],
            models=[{"data": b64(stl_box()), "name": name, "caption": name}],
        ),
        projects,
        TODAY,
    )
    return (projects / slug / "README.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("index", range(len(HOSTILE)))
def test_hostile_text_does_not_change_the_structure(projects, index):
    markdown = hostile_readme(projects, HOSTILE[index], f"h{index}")
    headings = [line for line in markdown.splitlines() if line.startswith("#")]
    assert headings[1:] == [
        "## Sketch",
        "## Reference models",
        "## Specification",
        "### Function",
        "### Critical measures",
        "### Fits",
        "### Printing",
        "## Prints",
        "## AI iterations",
    ]
    assert headings[0].startswith("# ") and not headings[0].startswith("## ")
    # Every character of user text that could mean markup is escaped; a raw `<` never appears
    # outside the template's own `<which face rests on the bed>` placeholders.
    user_part = markdown.split("### Fits")[0]
    assert not re.search(r"(?<!\\)<", user_part)


def test_hostile_text_renders_as_text_with_marked():
    rendered_input = []
    folders = []
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        projects = Path(tmp)
        for index, text in enumerate(HOSTILE):
            rendered_input.append(hostile_readme(projects, text, f"h{index}"))
            folders.append(f"h{index}")
    html = render_with_marked(rendered_input)
    if html is None:
        pytest.skip("node is not installed")
    for page in html:
        assert page.count("<h1") == 1
        assert page.count("<h2") == 5 and page.count("<h3") == 4
        # status, models, measures, fits, printing, prints, iterations
        assert page.count("<table") == 7
        for forbidden in ("<script", "<img src=x", "<a href=", "<blockquote><h", "<hr"):
            assert forbidden not in page, forbidden
        assert page.count("<img") == 1  # only the sketch the server wrote itself
        assert page.count("<img") == page.count('src="boceto.jpg"')


def test_tables_keep_their_column_count_with_pipes_in_the_text(projects):
    markdown = readme_of(
        projects,
        measures=[{"what": "a | b", "value": 1, "tolerance": 0.1, "why": "x | y | z"}],
    )
    row = next(line for line in markdown.splitlines() if line.startswith("| a"))
    cells = re.split(r"(?<!\\)\|", row.strip())
    assert len(cells) == 6  # '', 4 cells, ''


def test_control_and_invisible_characters_are_removed(projects):
    markdown = readme_of(
        projects, name="Tube\u202e\x00\u200b holder\r\nnext", purpose="a\x07b\u2028c"
    )
    assert "\u202e" not in markdown and "\x00" not in markdown and "\u200b" not in markdown
    assert markdown.startswith("# Tube holder next\n")
    assert "> What it is for: ab" in markdown


# ---------- drafts are not pieces ----------


def test_piece_ids_ignores_drafts_and_hidden_folders(tmp_path, monkeypatch):
    pytest.importorskip("build123d")
    from light_cad import parts

    root = tmp_path / "repo"
    projects = root / "projects"
    projects.mkdir(parents=True)
    monkeypatch.setattr(parts, "ROOT", root)
    create_draft(request(images=[{"data": b64(image_bytes())}]), projects, TODAY)
    (projects / "_template").mkdir()
    (projects / "_template" / "part.py").write_text("def build():\n    pass\n", encoding="utf-8")
    (projects / ".new-x-1234").mkdir()
    (projects / ".new-x-1234" / "part.py").write_text("def build():\n    pass\n", encoding="utf-8")
    real = projects / "real-piece"
    real.mkdir()
    (real / "part.py").write_text("def build():\n    pass\n", encoding="utf-8")
    (real / "notes.py").write_text("print('no build here')\n", encoding="utf-8")
    helper_only = projects / "helpers"
    helper_only.mkdir()
    (helper_only / "util.py").write_text("X = 1\n", encoding="utf-8")
    assert parts.piece_ids() == ["real-piece"]
    assert (projects / "tube-holder").is_dir()
    with pytest.raises(SystemExit):  # asked for by name, a draft is not a piece
        parts._script_path("tube-holder")


def test_a_folder_with_two_build_scripts_still_fails_loudly(tmp_path, monkeypatch):
    pytest.importorskip("build123d")
    from light_cad import parts

    projects = tmp_path / "repo" / "projects"
    folder = projects / "double"
    folder.mkdir(parents=True)
    for name in ("a.py", "b.py"):
        (folder / name).write_text("def build():\n    pass\n", encoding="utf-8")
    monkeypatch.setattr(parts, "ROOT", tmp_path / "repo")
    assert parts.piece_ids() == ["double"]
    with pytest.raises(SystemExit, match="a.py, b.py"):
        parts.load_module("double")


# ---------- the HTTP route ----------


def load_serve():
    path = ROOT / "scripts" / "serve_catalog.py"
    spec = importlib.util.spec_from_file_location("lc_serve_catalog_np", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def api(tmp_path):
    """A server whose new-piece hook writes under tmp_path/projects (the real one is untouched)."""
    pytest.importorskip("build123d")
    serve = load_serve()
    projects = tmp_path / "projects"
    projects.mkdir()
    calls = []

    def hook(body):
        calls.append(body)
        return serve.run_new_piece(body, projects)

    site = tmp_path / "site"
    site.mkdir()
    server = serve.make_server("127.0.0.1", 0, site, new_piece=hook)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def post(body=None, headers=None, raw=None, path="/api/new-piece", method="POST"):
        payload = raw if raw is not None else json.dumps(body).encode()
        sent = {
            "Origin": f"http://127.0.0.1:{port}",
            "Content-Type": "application/json",
            "Content-Length": str(len(payload)),
        }
        sent.update(headers or {})
        sent = {key: value for key, value in sent.items() if value is not None}
        connection = HTTPConnection("127.0.0.1", port, timeout=20)
        try:
            connection.request(method, path, body=payload, headers=sent)
            response = connection.getresponse()
            body_bytes = response.read()
            try:
                answer = json.loads(body_bytes)
            except ValueError:  # the static handler answers 404 with HTML
                answer = None
            return response.status, answer, dict(response.getheaders())
        finally:
            connection.close()

    yield post, calls, projects, serve
    server.shutdown()
    server.server_close()
    thread.join(timeout=10)


def test_route_creates_a_draft(api):
    post, calls, projects, _ = api
    body = request(images=[{"data": b64(image_bytes()), "caption": "x"}])
    status, payload, headers = post(body)
    assert status == 200
    assert payload == {
        "slug": "tube-holder",
        "folder": "projects/tube-holder",
        "files": ["README.md", "boceto.jpg"],
        "prompt": "/new-piece tube-holder",
    }
    assert not any(key.lower().startswith("access-control") for key in headers)
    assert (projects / "tube-holder" / "README.md").is_file()
    assert post(body)[0] == 409  # the same slug again: never overwritten


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Origin": "http://127.0.0.1:1"},
        {"Origin": "null"},
        {"Origin": ""},
        {"Origin": None},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
        {"Host": "evil.example"},
        {"Host": "evil.example:3940"},
    ],
)
def test_route_refuses_foreign_origin_or_host(api, headers):
    post, calls, projects, _ = api
    status, _, _ = post(request(), headers=headers)
    assert status == 403
    assert calls == [] and list(projects.iterdir()) == []


@pytest.mark.parametrize(
    ("kwargs", "status"),
    [
        ({"headers": {"Content-Type": "text/plain"}}, 415),
        ({"headers": {"Content-Type": "multipart/form-data"}}, 415),
        ({"headers": {"Content-Type": None}}, 415),
        ({"headers": {"Content-Length": "abc"}}, 411),
        ({"raw": b"not json"}, 400),
        ({"raw": b""}, 413),
        ({"raw": b'{"name": "A", "slug": "a", "measures": [{"value": NaN}]}'}, 400),
        ({"raw": b"[]"}, 400),  # a list is not a request
        ({"body": {"name": "A", "slug": "a", "extra": 1}}, 400),
        ({"body": {"name": "A", "slug": "../x"}}, 422),
    ],
)
def test_route_rejects_bad_requests(api, kwargs, status):
    post, _, projects, _ = api
    got, payload, _ = post(**kwargs)
    assert got == status, payload
    assert list(projects.iterdir()) == []


def test_route_has_its_own_body_cap_checked_before_reading(api, monkeypatch):
    post, calls, projects, serve = api
    monkeypatch.setattr(serve, "MAX_NEW_BODY", 2000)
    # Over the cap: refused from Content-Length alone (the server never reads the body).
    big = b'{"name": "A", "slug": "a", "purpose": "' + b"x" * 3000 + b'"}'
    status, _, _ = post(raw=big)
    assert status == 413
    assert calls == []
    # Over the old 4096-byte limit but under this route's cap: accepted when the cap allows it.
    monkeypatch.setattr(serve, "MAX_NEW_BODY", 40 * 1024 * 1024)
    medium = json.dumps(request(purpose="x" * 3900, images=[{"data": b64(image_bytes())}]))
    assert len(medium) > serve.MAX_BODY
    assert post(raw=medium.encode())[0] == 200
    # ...and the other routes keep their 4096 bytes.
    assert serve.MAX_BODY == 4096
    other = json.dumps({"piece": "x", "params": {}, "pad": "y" * 5000}).encode()
    assert post(raw=other, path="/api/regenerate")[0] == 413


def test_route_cap_is_40_mb_plus_the_models():
    models = -(-newpiece.MAX_MODELS * newpiece.MAX_MODEL_BYTES * 4 // 3)
    assert load_serve().MAX_NEW_BODY == 40 * 1024 * 1024 + models + 1024 * 1024
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "NEW_MAX_MODELS = 3" in app and "NEW_MAX_MODEL_BYTES = 25 * 1024 * 1024" in app


def test_route_only_answers_post(api):
    post, calls, projects, _ = api
    assert post(request(), method="GET")[0] == 404
    assert post(request(), method="PUT")[0] == 501
    assert post(request(), method="OPTIONS")[0] == 501
    assert post(request(), path="/api/new-piece?x=1")[0] == 404
    assert calls == [] and list(projects.iterdir()) == []


def test_route_reports_refusals_with_their_status(api):
    post, _, projects, _ = api
    assert post(request(images=[{"data": b64(b"GIF89a.....")}]))[0] == 415
    assert post(request(images=[{"data": "***"}]))[0] == 400
    assert list(projects.iterdir()) == []


def test_route_refuses_a_second_operation_while_one_runs(tmp_path):
    pytest.importorskip("build123d")
    serve = load_serve()
    entered, release = threading.Event(), threading.Event()

    def slow(body):
        entered.set()
        release.wait(10)
        return {"slug": "x"}

    server = serve.make_server("127.0.0.1", 0, tmp_path, new_piece=slow)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    statuses = []

    def send():
        payload = json.dumps(request()).encode()
        connection = HTTPConnection("127.0.0.1", port, timeout=15)
        connection.request(
            "POST",
            "/api/new-piece",
            body=payload,
            headers={
                "Origin": f"http://127.0.0.1:{port}",
                "Content-Type": "application/json",
                "Content-Length": str(len(payload)),
            },
        )
        response = connection.getresponse()
        response.read()
        statuses.append(response.status)
        connection.close()

    try:
        first = threading.Thread(target=send)
        first.start()
        assert entered.wait(10)
        send()
        release.set()
        first.join(timeout=15)
    finally:
        release.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)
    assert sorted(statuses) == [200, 429]


def test_the_default_hook_writes_under_the_repo_projects_only(monkeypatch, tmp_path):
    pytest.importorskip("build123d")
    serve = load_serve()
    seen = {}

    def fake(body, projects_dir):
        seen["dir"] = projects_dir
        return {"ok": True}

    monkeypatch.setattr(serve, "create_draft", fake)
    assert serve.run_new_piece({}) == {"ok": True}
    assert seen["dir"] == ROOT / "projects"


# ---------- 3D models ----------

STEP_TEXT = (
    b"ISO-10303-21;\nHEADER;\nFILE_NAME('secret-author.step');\nENDSEC;\nDATA;\nENDSEC;\n"
    b"END-ISO-10303-21;\n"
)


def box_triangles(x=10.0, y=20.0, z=30.0):
    import numpy as np

    c = [(i * x, j * y, k * z) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    tris = [(c[a], c[b], c[d]) for a, b, _, d in faces]
    tris += [(c[b], c[e], c[d]) for _, b, e, d in faces]
    return np.array(tris, dtype=float)


def stl_box(header=b"exported by SecretCad for jane", **size) -> bytes:
    from light_cad.refmodel import binary_stl

    raw = bytearray(binary_stl(box_triangles(**size)))
    raw[:80] = header.ljust(80, b"\0")
    return bytes(raw)


def ascii_stl(triangles) -> bytes:
    lines = [b"solid x"]
    for tri in triangles:
        lines += [b"facet normal 0 0 0", b"outer loop"]
        lines += [b"vertex %g %g %g" % tuple(vertex) for vertex in tri]
        lines += [b"endloop", b"endfacet"]
    return b"\n".join([*lines, b"endsolid x", b""])


def model(data: bytes, **extra) -> dict:
    return {"data": b64(data), "name": "phone.stl", "role": "fit", **extra}


def test_models_are_written_under_modelos_with_generated_names(projects):
    result = create_draft(
        request(
            models=[
                model(stl_box(), name="../../evil.step", caption="mi móvil"),
                model(STEP_TEXT, name="ref.step", role="reference"),
                model(ascii_stl(box_triangles(5, 5, 5)), name="cube.stl"),
            ]
        ),
        projects,
        TODAY,
    )
    folder = projects / "tube-holder"
    assert result["files"] == [
        "README.md",
        "modelos/modelo-1.stl",
        "modelos/modelo-2.step",
        "modelos/modelo-3.stl",
    ]
    assert sorted(path.name for path in (folder / "modelos").iterdir()) == [
        "modelo-1.stl",
        "modelo-2.step",
        "modelo-3.stl",
    ]
    stl = (folder / "modelos" / "modelo-1.stl").read_bytes()
    assert b"SecretCad" not in stl
    assert stl.startswith(b"light-cad reference model")
    assert (folder / "modelos" / "modelo-2.step").read_bytes() == STEP_TEXT
    # The ASCII STL is rewritten as binary.
    assert len((folder / "modelos" / "modelo-3.stl").read_bytes()) == 84 + 50 * 12
    readme = (folder / "README.md").read_text(encoding="utf-8")
    assert "## Reference models" in readme
    assert "not in git" in readme
    assert "| `modelos/modelo-1.stl` | The object the part must hold or fit |" in readme
    assert "10.0 × 20.0 × 30.0 (12 triangles)" in readme
    assert "STEP: open it to measure" in readme
    assert "A design reference" in readme
    assert escape_markdown("../../evil.step") in readme  # the client's name is only text
    assert "mi móvil" in readme
    assert not list(projects.glob("**/evil*"))


def test_readme_says_when_no_model_was_attached(projects):
    create_draft(request(), projects, TODAY)
    readme = (projects / "tube-holder" / "README.md").read_text(encoding="utf-8")
    assert "No 3D model was attached to the form." in readme
    assert not (projects / "tube-holder" / "modelos").exists()


@pytest.mark.parametrize(
    ("data", "status"),
    [
        (image_bytes(), 415),
        (b"PK\x03\x04" + b"\0" * 200, 415),  # a 3MF or any ZIP
        (b"hello", 415),
        (b"x" + b"\0" * 140, 415),  # length not 84 + 50n and no "solid"
        (b"solid x\nvertex 1 2 3\nendsolid\n", 422),  # not a whole triangle
        (b"solid x\nvertex 1 2 nan\nvertex 1 2 3\nvertex 1 2 3\n", 422),
        (b"ISO-10303-21;\nHEADER;\n", 422),  # no trailer
        (b"ISO-10303-21;\n\0\nEND-ISO-10303-21;\n", 422),
        (b"", 422),
    ],
)
def test_bad_models_are_refused_and_nothing_is_written(projects, data, status):
    with pytest.raises(NewPieceError) as caught:
        create_draft(request(models=[model(data)]), projects, TODAY)
    assert caught.value.status == status, str(caught.value)
    assert list(projects.iterdir()) == []


@pytest.mark.parametrize(
    ("models", "status"),
    [
        ("x", 400),
        ([{"data": "AAAA", "role": "fit", "path": "x"}], 400),
        ([{"name": "a.stl"}], 400),
        ([{"data": 3}], 400),
        ([{"data": "AAAA", "role": "copy"}], 400),
        ([{"data": "AAAA", "name": "x" * 500}], 422),
        ([{"data": "AAAA"}] * 4, 422),
        ([{"data": "@@@@"}], 400),
    ],
)
def test_model_request_shape(projects, models, status):
    with pytest.raises(NewPieceError) as caught:
        create_draft(request(models=models), projects, TODAY)
    assert caught.value.status == status, str(caught.value)
    assert list(projects.iterdir()) == []


def test_model_size_cap(projects, monkeypatch):
    monkeypatch.setattr(newpiece, "MAX_MODEL_BYTES", 500)
    with pytest.raises(NewPieceError) as caught:
        create_draft(request(models=[model(stl_box())]), projects, TODAY)
    assert caught.value.status == 413


def test_modelos_is_ignored_by_git():
    lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "projects/*/modelos/" in lines
