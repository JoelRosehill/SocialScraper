"""Offline smoke tests for internet_face_matcher.

These run with no network and no Ollama. Face detection is stubbed so the tests
pass even when dlib/face_recognition can't detect real faces in synthetic images.

Run with either:
    python test_matcher.py
    pytest test_matcher.py
"""

import json
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

import internet_face_matcher as m
import social_scraper as s


def _make_gallery(tmp: Path):
    """Create a gallery with two solid-color images and a manifest."""
    Image.new("RGB", (32, 32), (255, 0, 0)).save(tmp / "alice.jpg")
    Image.new("RGB", (32, 32), (0, 0, 255)).save(tmp / "bob.png")
    (tmp / "notanimage.txt").write_text("ignore me")
    (tmp / m.MANIFEST_NAME).write_text(
        json.dumps({"alice.jpg": {"platform": "MockNet", "label": "alice.doe"}})
    )


def test_iter_gallery_images_skips_non_images():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        _make_gallery(tmp)
        names = [p.name for p in m.iter_gallery_images(tmp)]
        assert names == ["alice.jpg", "bob.png"]


def test_load_manifest_ok_and_missing():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        _make_gallery(tmp)
        manifest = m.load_manifest(tmp)
        assert manifest["alice.jpg"]["platform"] == "MockNet"
    with tempfile.TemporaryDirectory() as d:
        assert m.load_manifest(Path(d)) == {}


def test_load_image_array_reads_and_rejects():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        good = tmp / "good.png"
        Image.new("RGB", (10, 10), (1, 2, 3)).save(good)
        arr = m.load_image_array(good)
        assert arr is not None and arr.shape == (10, 10, 3)

        bad = tmp / "bad.png"
        bad.write_text("not really a png")
        assert m.load_image_array(bad) is None


def test_match_gallery_with_stubbed_faces(monkeypatch):
    """Alice is within threshold, Bob is not; verify the returned match."""
    target = np.zeros(128)

    def fake_encodings(image_array):
        # The dominant channel of the first pixel encodes which "person" this
        # is. Red (alice) -> matches target; anything else -> no match.
        # (JPEG is lossy, so test the dominant channel, not an exact value.)
        r, g, b = (int(x) for x in image_array[0, 0, :3])
        is_red = r > g and r > b
        return [np.zeros(128)] if is_red else [np.ones(128)]

    def fake_distance(known, unknown):
        return np.array([float(np.linalg.norm(known[0] - unknown))])

    monkeypatch.setattr(m.face_recognition, "face_encodings", fake_encodings)
    monkeypatch.setattr(m.face_recognition, "face_distance", fake_distance)

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        _make_gallery(tmp)
        matches = m.match_gallery(target, tmp, threshold=0.6)

    assert len(matches) == 1
    assert matches[0]["file"] == "alice.jpg"
    assert matches[0]["platform"] == "MockNet"
    assert matches[0]["face_distance"] == 0.0


def test_scraper_extract_image_url_prefers_og():
    html = """
    <html><head>
      <meta property="og:image" content="/media/alice.jpg">
      <meta name="twitter:image" content="/media/other.jpg">
    </head><body>
      <img class="profile-photo" src="/media/fallback.jpg">
    </body></html>
    """
    url = s.extract_image_url(html, "http://127.0.0.1:8000/MockNet/alice.doe")
    assert url == "http://127.0.0.1:8000/media/alice.jpg"


def test_scraper_extract_image_url_jsonld_and_avatar_fallback():
    jsonld = """
    <html><head><script type="application/ld+json">
    {"@type":"Person","image":{"@type":"ImageObject","contentUrl":"/media/j.png"}}
    </script></head><body></body></html>
    """
    assert s.extract_image_url(jsonld, "http://127.0.0.1:8000/") == (
        "http://127.0.0.1:8000/media/j.png"
    )

    avatar = '<html><body><img class="avatar" src="/media/av.png"></body></html>'
    assert s.extract_image_url(avatar, "http://127.0.0.1:8000/") == (
        "http://127.0.0.1:8000/media/av.png"
    )

    assert s.extract_image_url("<html></html>", "http://127.0.0.1:8000/") is None


def test_scraper_loopback_guard():
    # Loopback targets are allowed.
    s.ensure_loopback("http://127.0.0.1:8000/x")
    s.ensure_loopback("http://localhost:8000/x")
    # A real external host is refused.
    try:
        s.ensure_loopback("http://example.com/profile")
    except s.ScrapeError:
        pass
    else:
        raise AssertionError("expected ScrapeError for non-loopback host")


def test_generate_report_no_matches_needs_no_ollama():
    report = m.generate_report("a person", [], model="unused")
    assert "No matching profiles" in report
    assert report.startswith("# OSINT Report")


def _run_all():
    import types

    class _MP:
        """Minimal monkeypatch shim so tests run under plain python too."""

        def __init__(self):
            self._undo = []

        def setattr(self, obj, name, value):
            self._undo.append((obj, name, getattr(obj, name)))
            setattr(obj, name, value)

        def undo(self):
            for obj, name, old in reversed(self._undo):
                setattr(obj, name, old)

    passed = 0
    for name, fn in sorted(globals().items()):
        if not (name.startswith("test_") and isinstance(fn, types.FunctionType)):
            continue
        mp = _MP()
        try:
            if "monkeypatch" in fn.__code__.co_varnames[: fn.__code__.co_argcount]:
                fn(mp)
            else:
                fn()
            print(f"PASS {name}")
            passed += 1
        finally:
            mp.undo()
    print(f"\n{passed} passed")


if __name__ == "__main__":
    _run_all()
