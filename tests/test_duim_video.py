"""Video's krijgen een echt voorplaatje (beeld uit de video) in plaats van een grijs vlak."""
import os
import app

HIER = os.path.dirname(os.path.abspath(__file__))


def test_videobeeld_geeft_een_plaatje():
    im = app.videobeeld(os.path.join(HIER, "sjabloon.mp4"))
    assert im is not None and im.size[0] > 10 and im.size[1] > 10


def test_videobeeld_kapot_bestand_geeft_none(tmp_path):
    p = tmp_path / "kapot.mp4"; p.write_bytes(b"geen video")
    assert app.videobeeld(str(p)) is None
