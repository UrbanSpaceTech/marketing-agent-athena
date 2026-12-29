import base64

from athena.images_util import decode_image
from athena.jobs.ingestion_jobs import _attach_images


class _NothingStored:
    """Stands in for a session with no pictures saved yet."""

    def query(self, *args):
        return self

    def filter(self, *args):
        return self

    def all(self):
        return []


def _rows():
    return [{"source_id": str(i), "platform": "instagram", "interactions": i, "likes": 0,
             "_image_src": "x"} for i in range(5)]


def test_top_three_by_default_and_every_post_when_asked():
    top, every = _rows(), _rows()
    _attach_images(_NothingStored(), top, "fixture")
    _attach_images(_NothingStored(), every, "fixture", per_platform=None)
    assert sum(1 for r in top if r["image_b64"]) == 3
    assert sum(1 for r in every if r["image_b64"]) == 5


def test_only_real_images_are_served():
    encode = lambda data: base64.b64encode(data).decode()
    assert decode_image(encode(b"\x89PNG123"))[1] == "image/png"
    assert decode_image(encode(b"\xff\xd8123"))[1] == "image/jpeg"
    assert decode_image(encode(b"<html>")) is None
    assert decode_image("not base64!") is None
