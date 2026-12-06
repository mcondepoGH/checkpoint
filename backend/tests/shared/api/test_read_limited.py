import asyncio

import pytest

from app.core.errors import ApiError
from app.shared.api.deps import read_limited


class FakeRequest:
    def __init__(self, chunks, content_length=None):
        self.headers = {} if content_length is None else {"content-length": str(content_length)}
        self._chunks, self.read = chunks, 0

    async def stream(self):
        for c in self._chunks:
            self.read += 1
            yield c


def run(req, n=10):
    return asyncio.run(read_limited(req, n, "err.test.big"))


def test_reads_whole_body_within_limit():
    assert run(FakeRequest([b"abc", b"def"])) == b"abcdef"
    assert run(FakeRequest([])) == b""


def test_content_length_over_limit_rejects_without_reading():
    req = FakeRequest([b"x"], content_length=11)
    with pytest.raises(ApiError) as e:
        run(req)
    assert e.value.status_code == 400 and e.value.detail["code"] == "err.test.big" and req.read == 0


def test_stream_over_limit_stops_early():
    req = FakeRequest([b"123456", b"789012", b"never"])
    with pytest.raises(ApiError) as e:
        run(req)
    assert e.value.detail["code"] == "err.test.big" and req.read == 2
