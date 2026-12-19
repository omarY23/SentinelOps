import os
import uuid
from datetime import timezone

import sqlalchemy as db
from sqlalchemy.dialects import postgresql, sqlite

from sentinel.data import Event
from sentinel.detect import VERSION, groups, score, windows
from sentinel.investigate import investigate
from sentinel.telemetry import span

engine = db.create_engine(
    os.getenv("DATABASE_URL", "sqlite:///sentinel.db"), pool_pre_ping=True
)
meta = db.MetaData()


def table(name, *keys):
    return db.Table(
        name,
        meta,
        *(db.Column(key, db.String, primary_key=True) for key in keys),
        db.Column("body", db.JSON, nullable=False),
    )


raw = table("events", "id")
features = table("windows", "service", "minute", "version")
incidents = table("incidents", "id")
reviews = table("reviews", "incident", "id")


def insert(c, table):
    return (postgresql if c.dialect.name == "postgresql" else sqlite).insert(table)


def ingest(events):
    with engine.begin() as c:
        stmt = insert(c, raw).on_conflict_do_nothing().returning(raw.c.id)
        return len(
            c.execute(
                stmt, [dict(id=e.id, body=e.model_dump(mode="json")) for e in events]
            ).all()
        )


def batch():
    with span("batch"):
        return _score_pending()


def _score_pending():
    with engine.begin() as c:
        if c.dialect.name == "postgresql":
            c.execute(db.text("SELECT pg_advisory_xact_lock(71949)"))
        else:
            c.execute(db.text("BEGIN IMMEDIATE"))
        old = {
            (r.service, r.minute): r.body
            for r in c.execute(features.select().where(features.c.version == VERSION))
        }
        dirty = {}
        for body in c.scalars(db.select(raw.c.body)):
            e = Event.model_validate(body)
            key = (
                e.service,
                e.timestamp.astimezone(timezone.utc)
                .replace(second=0, microsecond=0)
                .isoformat(),
            )
            dirty.setdefault(key, []).append(e)
        with span("detection"):
            todo = [
                next(windows(events))
                for key, events in dirty.items()
                if key not in old or len(events) != old[key]["rpm"]
            ]
            for w in score(todo):
                stmt = insert(c, features).values(
                    service=w["service"], minute=w["time"], version=VERSION, body=w
                )
                c.execute(
                    stmt.on_conflict_do_update(
                        index_elements=["service", "minute", "version"],
                        set_={"body": w},
                    )
                )
                old[w["service"], w["time"]] = w
        existing = {
            r.id: r.body
            for r in c.execute(incidents.select())
            if r.body["version"] == VERSION and r.body["active"]
        }
        for rows in groups([old[k] for k in sorted(old)]):
            first = rows[0]
            key = uuid.uuid5(
                uuid.NAMESPACE_URL, VERSION + first["service"] + first["time"]
            ).hex
            previous = existing.pop(key, None)
            if previous and previous["timeline"] == rows:
                continue
            body = dict(
                id=key,
                version=VERSION,
                active=True,
                timeline=rows,
                diagnosis=investigate(rows),
            )
            stmt = insert(c, incidents).values(id=key, body=body)
            c.execute(
                stmt.on_conflict_do_update(index_elements=["id"], set_={"body": body})
            )
        for key, body in existing.items():
            c.execute(
                incidents.update()
                .where(incidents.c.id == key)
                .values(body=dict(body, active=False))
            )
        return len(todo)


if __name__ == "__main__":
    meta.create_all(engine)
    print(batch())
