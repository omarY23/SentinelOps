"""Seeded request logs with resource gauges. Labels never enter Event."""

from datetime import UTC, datetime, timedelta
from random import Random
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

Ratio = Annotated[float, Field(ge=0, le=1)]


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: str = Field(pattern=r"^[a-zA-Z0-9._-]{1,100}$")
    service: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,60}$")
    timestamp: AwareDatetime
    status: int = Field(ge=100, le=599)
    latency_ms: float = Field(ge=0)
    pool: Ratio | None = None
    memory: Ratio | None = None
    queue: int | None = Field(default=None, ge=0)
    upstream_ms: float | None = Field(default=None, ge=0)
    log: str = Field(max_length=2048)


CAUSES = ("pool", "upstream", "memory", "queue")
SPLITS = {"train": (0, 600), "tune": (600, 200), "final": (800, 200)}


def episode(seed, template=None, missing=False, shift=False):
    rng = Random(seed)
    cause = CAUSES[template % 4] if template is not None else None
    variant = template // 4 if cause else 0
    start = datetime(2025, 1, 1, tzinfo=UTC) + timedelta(minutes=seed * 10)
    events = []
    for minute in range(6):
        active = cause and 2 <= minute <= 4
        for i in range(rng.randint(12, 20) * (2 if shift else 1)):
            gauges = dict(
                pool=rng.uniform(0.25, 0.55),
                memory=rng.uniform(0.35, 0.65),
                queue=rng.randrange(12),
                upstream_ms=rng.uniform(15, 60),
            )
            delay = rng.uniform(55, 160)
            status = 200
            if active:
                severity = (1, 0.8, 1.15, 0.9, 1.1)[variant]
                if variant == 1:
                    severity *= 0.55 + 0.25 * (minute - 2)
                if variant == 2 and minute == 3:
                    severity *= 0.55
                if variant == 3:
                    severity *= 1.3 - 0.25 * (minute - 2)
                delay += rng.uniform(600, 1400) * severity
                status = 503 if i == 0 or rng.random() < 0.25 * severity else 200
                gauges[{"upstream": "upstream_ms"}.get(cause, cause)] = dict(
                    pool=rng.uniform(0.96, 1),
                    memory=rng.uniform(0.94, 1),
                    queue=int(400 * severity),
                    upstream=rng.uniform(450, 750) * severity,
                )[cause]
            if missing:
                gauges["pool"] = None
            events.append(
                Event(
                    id=f"{seed}-{minute}-{i}",
                    service="checkout",
                    timestamp=start + timedelta(minutes=minute, seconds=i),
                    status=status,
                    latency_ms=delay,
                    log=f"POST /checkout HTTP {status}",
                    **gauges,
                )
            )
    return events, dict(
        seed=seed,
        template=template,
        cause=cause,
        critical=bool(cause and seed % 3 == 0),
        runbook=f"rb-{cause}" if cause else None,
        start=(start + timedelta(minutes=2)).isoformat(),
        end=(start + timedelta(minutes=5)).isoformat(),
    )


def dataset(split, shift=False):
    offset, n = SPLITS[split]
    for i in range(n):
        yield episode(
            offset + i, offset // 50 + i % (n // 50), missing=i % 20 == 0, shift=shift
        )


def seed_data():
    import json
    from pathlib import Path

    Path("data").mkdir(exist_ok=True)
    for split in [*SPLITS, "healthy"]:
        rows = (
            dataset(split)
            if split != "healthy"
            else (episode(i) for i in range(1000, 1120))
        )
        with (
            open(f"data/{split}.jsonl", "w") as inputs,
            open(f"data/{split}.labels.jsonl", "w") as labels,
        ):
            for events, label in rows:
                print(json.dumps(label), file=labels)
                for e in events:
                    print(e.model_dump_json(), file=inputs)


if __name__ == "__main__":
    seed_data()
