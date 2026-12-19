import json
from pathlib import Path

import pytest

from sentinel.compare import comparison, reductions


@pytest.fixture
def report():
    return json.loads(Path("reports/tuning-0efef2c.json").read_text())


def test_saved_replay(report):
    stats, table = comparison(report)
    assert round(stats["p50_reduction_pct"], 2) == 58.05
    assert round(stats["p95_reduction_pct"], 2) == 24.66
    assert stats["tokens_saved"] == 28810
    assert stats["accuracy_change_pp"] == 0
    assert "20.03%" in table


def test_negative_reduction(report):
    report["router"]["p50"] = report["baseline"]["p50"] * 2
    assert reductions(report)["p50_reduction_pct"] == pytest.approx(-100)


@pytest.mark.parametrize(
    "key,value",
    [("tokens", 0), ("p95", float("nan")), ("n", 199), ("failed", 1), ("calls", 199)],
)
def test_bad_baseline(report, key, value):
    report["baseline"][key] = value
    with pytest.raises(ValueError):
        reductions(report)


def test_fake(report):
    report["fake"] = True
    with pytest.raises(ValueError):
        reductions(report)


def test_paired_model_times(report):
    for arm in ("baseline", "router"):
        report[arm].update(n=2, tokens=20, calls=2)
    report["router"].update(tokens=10, calls=1)
    rows = [
        dict(
            label={"seed": i},
            baseline=dict(seconds=4, tokens=10, calls=1),
            router=dict(seconds=i * 2, tokens=i * 10, calls=i),
        )
        for i in range(2)
    ]
    rows[0]["router"]["route"] = "rule"
    stats, _ = comparison(report, rows)
    assert stats["inference_p50_reduction_pct"] == 75
    rows[1]["router"]["calls"] = 2
    with pytest.raises(ValueError):
        comparison(report, rows)
