from collections import defaultdict
from datetime import UTC
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest

from sentinel.data import episode

VERSION = "iforest-1"
GAUGES = ("pool", "memory", "queue", "upstream_ms")


def windows(events):
    groups = defaultdict(list)
    for e in events:
        groups[
            e.service,
            e.timestamp.astimezone(UTC).replace(second=0, microsecond=0),
        ].append(e)
    for (service, t), rows in sorted(groups.items()):
        yield dict(
            service=service,
            time=t.isoformat(),
            rpm=len(rows),
            errors=sum(e.status >= 500 for e in rows) / len(rows),
            p95=float(np.percentile([e.latency_ms for e in rows], 95)),
            **{
                k: max(
                    (getattr(e, k) for e in rows if getattr(e, k) is not None),
                    default=None,
                )
                for k in GAUGES
            },
            ids=sorted(e.id for e in rows),
            peaks={k: max(rows, key=lambda e: getattr(e, k) or 0).id for k in GAUGES},
        )


def vector(w):
    return [
        w[k] if w[k] is not None else default
        for k, default in zip(
            ("rpm", "errors", "p95", *GAUGES), (16, 0, 145, 0.53, 0.63, 11, 57)
        )
    ]


def train():
    rows = [vector(w) for i in range(1100, 1120) for w in windows(episode(i)[0])]
    return IsolationForest(random_state=42, n_estimators=80, contamination=0.02).fit(
        rows
    )


@lru_cache
def detector():
    path = Path(f"data/{VERSION}.joblib")
    return joblib.load(path) if path.exists() else train()


def score(rows):
    if not rows:
        return []
    predictions = detector().predict([vector(w) for w in rows])
    return [
        dict(w, flagged=bool(p == -1 or w["errors"] >= 0.05 or w["p95"] >= 400))
        for w, p in zip(rows, predictions)
    ]


def groups(rows):
    from datetime import datetime, timedelta

    current = []
    for w in rows:
        if current and (
            not w["flagged"]
            or w["service"] != current[-1]["service"]
            or datetime.fromisoformat(w["time"])
            - datetime.fromisoformat(current[-1]["time"])
            != timedelta(minutes=1)
        ):
            yield current
            current = []
        if w["flagged"]:
            current.append(w)
    if current:
        yield current


if __name__ == "__main__":
    Path("data").mkdir(exist_ok=True)
    joblib.dump(train(), f"data/{VERSION}.joblib")
