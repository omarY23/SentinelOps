import httpx
import pytest

from sentinel.data import episode
from sentinel.detect import windows
from sentinel.investigate import investigate


def test_queue(monkeypatch):
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    rows = list(windows(episode(10, 0)[0]))[2:5]
    item = dict(id="demo", service="checkout", route="rule", time=rows[0]["time"])
    body = dict(diagnosis=investigate(rows), timeline=rows, reviews=[], events=[])

    def get(url, **kwargs):
        return httpx.Response(
            200,
            json=body if url.endswith("/demo") else [item],
            request=httpx.Request("GET", url),
        )

    def post(url, json, **kwargs):
        body["reviews"].append(dict(**json, trace_id="test"))
        return httpx.Response(200, json={}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(httpx, "post", post)
    app = AppTest.from_file("../sentinel/ui.py", default_timeout=45).run()
    assert not app.exception
    next(b for b in app.button if b.label == "Accept").click().run()
    assert not app.exception and body["reviews"][0]["decision"] == "accept"
