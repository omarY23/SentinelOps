import pytest

from sentinel.data import dataset
from sentinel.detect import groups, score, windows
from sentinel.evaluate import summarize
from sentinel.investigate import investigate
from sentinel.release import digest, validate
from sentinel.retrieve import retrieve


def test_revalidate(monkeypatch):
    monkeypatch.setenv("FAKE_MODEL", "1")
    rows = []
    for events, label in dataset("tune"):
        ws = next(
            g
            for g in groups(score(list(windows(events))))
            if any(label["start"] <= w["time"] < label["end"] for w in g)
        )
        hits = retrieve(ws)
        entry = dict(windows=ws, hits=hits, label=label, detected=True)
        for arm in ("router", "baseline"):
            d = investigate(ws, arm == "baseline", hits)
            if d["model"]:
                d.update(
                    model="qwen2.5:7b"
                    if d["attempted_route"] == "large"
                    else "qwen2.5:3b",
                    tokens=10,
                )
            entry[arm] = dict(**d, elapsed=1.0)
        rows.append(entry)
    report = {arm: summarize(rows, arm) for arm in ("router", "baseline")}
    validate(rows, report)
    rows[1]["router"]["event_ids"] = ["invented"]
    with pytest.raises(ValueError, match="Unsupported citation"):
        validate(rows, report)
    assert digest(b"abc\r\n") == digest(b"abc\n")
