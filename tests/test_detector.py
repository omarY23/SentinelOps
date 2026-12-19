from sentinel.data import dataset, episode
from sentinel.detect import groups, score, windows


def test_split():
    seen = set()
    for name, n in zip(("train", "tune", "final"), (600, 200, 200)):
        labels = [label for _, label in dataset(name)]
        templates = {item["template"] for item in labels}
        assert len(labels) == n and sum(item["critical"] for item in labels) >= 30
        assert seen.isdisjoint(templates)
        seen.update(templates)


def test_replay():
    events, label = episode(0, 0)
    assert events == episode(0, 0)[0] and "cause" not in events[0].model_dump()
    rows = score(list(windows(events)))
    assert all(w["flagged"] for w in rows[2:5])
    assert len(list(groups(rows[2:5]))) == 1
    assert len(list(groups([rows[2], rows[4]]))) == 2
