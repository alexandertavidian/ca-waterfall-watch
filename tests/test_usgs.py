import gzip
import http.client
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import usgs  # noqa: E402


class FakeResponse:
    def __init__(self, body: bytes, gz: bool = False):
        self.body = gzip.compress(body) if gz else body
        self.headers = {"Content-Encoding": "gzip"} if gz else {}

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_urlopen(outcomes):
    calls = []

    def opener(req, timeout=None):
        calls.append(req.full_url)
        out = outcomes[len(calls) - 1]
        if isinstance(out, Exception):
            raise out
        return out

    return opener, calls


def test_get_retries_a_cut_off_download(monkeypatch):
    opener, calls = fake_urlopen([http.client.IncompleteRead(b"partial"), FakeResponse(b'{"ok": 1}', gz=True)])
    monkeypatch.setattr(usgs.urllib.request, "urlopen", opener)
    assert usgs._get("dv/?x", wait=0) == '{"ok": 1}'
    assert len(calls) == 2


def test_get_gives_up_after_the_last_try(monkeypatch):
    opener, calls = fake_urlopen([TimeoutError()] * 3)
    monkeypatch.setattr(usgs.urllib.request, "urlopen", opener)
    with pytest.raises(TimeoutError):
        usgs._get("iv/?x", retries=3, wait=0)
    assert len(calls) == 3


def test_daily_merges_one_request_per_gauge(monkeypatch):
    def fake_get(path, **kw):
        site = path.split("sites=")[1].split("&")[0]
        return '{"value": {"timeSeries": [{"site": "%s"}]}}' % site

    monkeypatch.setattr(usgs, "_get", fake_get)
    out = usgs._daily(["111", "222"])
    assert [t["site"] for t in out["value"]["timeSeries"]] == ["111", "222"]
