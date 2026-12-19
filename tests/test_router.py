import httpx

from sentinel import investigate as inv
from sentinel.data import episode
from sentinel.detect import windows


def sample(n=0, missing=False):
    return list(windows(episode(0, n, missing)[0]))[2:5]


def test_rule_and_abstention(monkeypatch):
    monkeypatch.setenv("FAKE_MODEL", "1")
    assert inv.investigate(sample())["cause"] == "pool"
    assert inv.investigate(sample(missing=True))["route"] == "human"
    assert inv.investigate(sample(1))["cause"] == "upstream"
    monkeypatch.setattr(
        inv,
        "generate",
        lambda *a: (
            inv.Answer(
                cause="upstream",
                event_id="bad",
                runbook_id="rb-upstream",
                check_id="upstream",
            ),
            10,
        ),
    )
    assert inv.investigate(sample(1))["route"] == "human"


def test_failure(monkeypatch):
    def offline(*args):
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(inv, "generate", offline)
    assert inv.investigate(sample(2))["calls"] == 3
    monkeypatch.setattr(inv, "retrieve", offline)
    assert "missing evidence" in inv.investigate(sample())["reason"]
