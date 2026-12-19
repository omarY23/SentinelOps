import json
import os
import time
import uuid

import httpx
from pydantic import BaseModel, ConfigDict

from sentinel import telemetry as t
from sentinel.retrieve import BOOKS, retrieve, signals, summary

SMALL = "qwen2.5:3b"
LARGE = "qwen2.5:7b"
PROMPT = "grounded-v2"


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cause: str
    event_id: str
    runbook_id: str
    check_id: str


def generate(model, payload):
    if os.getenv("FAKE_MODEL") == "1":
        cause = next(iter(payload["symptoms"]), "unknown")
        return Answer(
            cause=cause,
            event_id=payload["event_ids"][0],
            runbook_id="rb-" + cause,
            check_id=cause,
        ), 0
    schema = Answer.model_json_schema()
    for field, values in {
        "event_id": payload["event_ids"],
        "runbook_id": [*payload["runbooks"], "unknown"],
        "cause": [*BOOKS, "unknown"],
        "check_id": [*BOOKS, "unknown"],
    }.items():
        schema["properties"][field]["enum"] = values
    response = httpx.post(
        os.getenv("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/generate",
        timeout=float(os.getenv("MODEL_TIMEOUT", "120")),
        json={
            "model": model,
            "format": schema,
            "stream": False,
            "options": {"temperature": 0, "num_predict": 120},
            "prompt": "Choose the most supported symptom as cause or unknown. Copy one exact event_id, matching rb- runbook_id and check_id (same as cause). Data: "
            + json.dumps(payload),
        },
    )
    response.raise_for_status()
    data = response.json()
    return Answer.model_validate_json(data["response"]), data[
        "prompt_eval_count"
    ] + data["eval_count"]


def investigate(rows, baseline=False, hits=None):
    with t.span("investigate") as root:
        result = dict(
            trace_id=f"{root.get_span_context().trace_id:032x}"
            if root.is_recording()
            else uuid.uuid4().hex,
            prompt=PROMPT,
            model=None,
            calls=0,
            tokens=0,
            seconds=0.0,
            hits=[],
            cause=None,
            event_ids=[],
            runbook_ids=[],
            check=None,
        )

        def finish(reason=None):
            if reason:
                result.update(reason=reason, route="human")
            t.routes.labels(result["route"]).inc()
            root.set_attribute("route", result["route"])
            return result

        with t.span("retrieval"):
            try:
                result["hits"] = retrieve(rows) if hits is None else hits
            except Exception:
                return finish("missing evidence: retrieval offline")
            books = {
                h["id"]: BOOKS[h["id"][3:]]
                for h in result["hits"]
                if h["id"] in {"rb-" + k for k in BOOKS}
            }
            if not books:
                return finish("missing evidence: no runbooks")
        with t.span("routing"):
            signs = signals(rows)
            exact = list(signs) == ["pool"] and any(
                (w["pool"] or 0) >= 0.95 and w["errors"] >= 0.05 and w["p95"] >= 400
                for w in rows
            )
            route = (
                "large" if baseline or len(signs) != 1 else "rule" if exact else "small"
            )
            result.update(route=route, attempted_route=route)
            ids = [
                w["peaks"]["upstream_ms" if key == "upstream" else key]
                for key, times in signs.items()
                for w in rows
                if w["time"] in times
            ] or [rows[0]["ids"][0]]
        if route == "rule":
            answer = Answer(
                cause="pool", event_id=ids[0], runbook_id="rb-pool", check_id="pool"
            )
        else:
            if route == "large" and os.getenv("PROFILE") == "small":
                return finish("large model disabled")
            result["model"] = (
                "fake"
                if os.getenv("FAKE_MODEL") == "1"
                else LARGE
                if route == "large"
                else SMALL
            )
            for attempt in range(3):
                start = time.perf_counter()
                result["calls"] += 1
                t.calls.inc()
                try:
                    with t.span("generation"), t.latency.time():
                        answer, count = generate(
                            result["model"],
                            dict(**summary(rows), event_ids=ids, runbooks=books),
                        )
                    t.tokens.inc(count)
                    result["tokens"] = count
                    break
                except httpx.HTTPError:
                    t.failed.inc()
                    if attempt == 2:
                        return finish("inference unavailable")
                    t.retries.inc()
                except (KeyError, ValueError, TypeError):
                    t.failed.inc()
                    return finish("invalid response")
                finally:
                    result["seconds"] += time.perf_counter() - start
        cause = answer.cause
        if (
            len(signs) != 1
            or cause not in signs
            or answer.event_id not in ids
            or answer.runbook_id not in books
            or answer.runbook_id != "rb-" + cause
            or answer.check_id != cause
        ):
            return finish("unsupported or missing evidence")
        result.update(
            cause=cause,
            event_ids=[answer.event_id],
            runbook_ids=[answer.runbook_id],
            check=BOOKS[cause],
        )
        return finish()
