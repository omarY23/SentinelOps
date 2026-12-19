from sentinel.evaluate import LARGE, SMALL, gate


def test_degraded():
    metrics = dict(
        n=200,
        critical=65,
        critical_recall=0.97,
        accuracy=0.9,
        missing=0,
        failed=0,
        tokens=50,
        seconds=4,
        calls=3,
        p50=1,
        p95=2,
        review_rate=0.1,
        recall5=0.95,
        misses=0,
        wrong=0,
        rejected=0,
    )
    report = dict(
        split="tune",
        models={SMALL: "a" * 64, LARGE: "b" * 64},
        code="a" * 40,
        data="v1",
        detector="v1",
        prompt="v1",
        token_reduction=0.2,
        drift={"false_alerts_per_hour": 1.0},
        image="sha256:" + "a" * 64,
        fake=False,
        vector=True,
        router=metrics.copy(),
        baseline=metrics,
    )
    assert gate(report)
    for bad in (dict(accuracy=0.87), dict(critical_recall=0.94), dict(missing=1)):
        assert not gate(dict(report, router=dict(metrics, **bad)))
    del report["router"]["p95"]
    assert not gate(report)
