import sqlalchemy as db
from fastapi.testclient import TestClient

from sentinel.api import app, s
from sentinel.data import episode


def test_api(tmp_path, monkeypatch):
    monkeypatch.setattr(
        s, "engine", db.create_engine("sqlite:///" + str(tmp_path / "test.db"))
    )
    monkeypatch.setenv("FAKE_MODEL", "1")
    rows = [e.model_dump(mode="json") for e in episode(0, 0)[0]]
    with TestClient(app) as c:
        assert c.post("/events", json=[{}]).status_code == 422
        assert c.post("/events?process=false", json=rows).json()["inserted"] == len(
            rows
        )
        assert s.batch() == 6 and s.batch() == 0
        assert c.post("/events", json=rows).json() == {"inserted": 0, "processed": 0}
        queue = c.get("/incidents").json()
        assert len(queue) == 1
        url = "/incidents/" + queue[0]["id"]
        assert c.get(url).json()["diagnosis"]["cause"] == "pool"
        assert c.post(url + "/reviews", json={"decision": "correct"}).status_code == 422
        assert c.post(url + "/reviews", json={"decision": "accept"}).is_success
        assert len(c.get(url).json()["reviews"]) == 1
