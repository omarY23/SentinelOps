import uuid
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import sqlalchemy as db
from fastapi import Body, FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from sentinel import storage as s
from sentinel.data import Event


@asynccontextmanager
async def lifespan(app):
    with s.engine.begin() as c:
        if c.dialect.name == "postgresql":
            c.execute(db.text("SELECT pg_advisory_xact_lock(71948)"))
        s.meta.create_all(c)
    yield


app = FastAPI(
    lifespan=lifespan,
    telemetry={
        "tracing": False,
        "logs": False,
        "operation_spans": False,
        "auto_configure": False,
    },
)


@app.get("/live")
def live():
    return {"ok": True}


@app.get("/ready")
def ready():
    with s.engine.connect() as c:
        c.execute(db.text("SELECT 1"))
    return live()


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/events")
def post(
    events: Annotated[list[Event], Body(min_length=1, max_length=5000)],
    process: bool = True,
):
    count = s.ingest(events)
    return dict(inserted=count, processed=s.batch() if process else 0)


@app.get("/incidents")
def queue():
    with s.engine.connect() as c:
        return [
            dict(
                id=b["id"],
                service=b["timeline"][0]["service"],
                time=b["timeline"][0]["time"],
                route=b["diagnosis"]["route"],
            )
            for b in c.scalars(db.select(s.incidents.c.body))
            if b["active"]
        ]


def read(c, id):
    body = c.scalar(db.select(s.incidents.c.body).where(s.incidents.c.id == id))
    if not body:
        raise HTTPException(404, "Unknown incident")
    return body


@app.get("/incidents/{id}")
def incident(id: str):
    with s.engine.connect() as c:
        b = read(c, id)
        b["reviews"] = list(
            c.scalars(db.select(s.reviews.c.body).where(s.reviews.c.incident == id))
        )
        b["events"] = list(
            c.scalars(
                db.select(s.raw.c.body).where(
                    s.raw.c.id.in_([i for w in b["timeline"] for i in w["ids"]])
                )
            )
        )
        return b


class Review(BaseModel):
    decision: Literal["accept", "correct"]
    correction: str = Field(default="", max_length=1000)


@app.post("/incidents/{id}/reviews")
def review(id: str, review: Review):
    if review.decision == "correct" and not review.correction.strip():
        raise HTTPException(422, "Correction required")
    with s.engine.begin() as c:
        diagnosis = read(c, id)["diagnosis"]
        if review.decision == "accept" and not diagnosis["cause"]:
            raise HTTPException(422, "A human diagnosis is required")
        body = dict(**review.model_dump(), trace_id=diagnosis["trace_id"])
        c.execute(
            s.reviews.insert().values(id=uuid.uuid4().hex, incident=id, body=body)
        )
        return body
