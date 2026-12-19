"""Bind a host replay to a verified local image without approving a rollout."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from sentinel.data import dataset
from sentinel.detect import groups, score, windows
from sentinel.evaluate import LARGE, SMALL, gate, summarize
from sentinel.retrieve import signals


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def verify_image(tag, revision):
    def command(*args):
        return subprocess.check_output(args)

    meta = json.loads(command("docker", "image", "inspect", tag))[0]
    if (meta["Config"]["Labels"] or {}).get(
        "org.opencontainers.image.revision"
    ) != revision:
        raise ValueError("Image revision differs from benchmark")
    inventory = json.loads(
        command(
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--entrypoint",
            "python",
            meta["Id"],
            "-c",
            """import hashlib,json,pathlib
files=[*pathlib.Path('sentinel').rglob('*.py'),pathlib.Path('uv.lock'),pathlib.Path('pyproject.toml')]
print(json.dumps({str(p):hashlib.sha256(p.read_bytes().replace(bytes([13,10]),bytes([10]))).hexdigest() for p in files}))""",
        )
    )
    paths = (
        command(
            "git",
            "ls-tree",
            "-r",
            "--name-only",
            revision,
            "sentinel",
            "uv.lock",
            "pyproject.toml",
        )
        .decode()
        .splitlines()
    )
    if inventory != {
        p: digest(command("git", "show", revision + ":" + p)) for p in paths
    }:
        raise ValueError("Source or lock mismatch")
    return meta["Id"]


def validate(records, report):
    if len(records) != 200:
        raise ValueError("Incomplete replay")
    for record, (events, label) in zip(records, dataset("tune"), strict=True):
        if record["label"] != label:
            raise ValueError("Unexpected tuning set")
        expected = next(
            (
                group
                for group in groups(score(list(windows(events))))
                if any(label["start"] <= w["time"] < label["end"] for w in group)
            ),
            [],
        )
        if record["windows"] != expected or bool(expected) != record["detected"]:
            raise ValueError("Detector mismatch")
        if len(record["hits"]) != 5:
            raise ValueError("Missing retrieval")
        for arm in ("baseline", "router"):
            d = record[arm]
            if arm == "baseline" and d["model"] != LARGE:
                raise ValueError("Invalid baseline")
            if d["model"] is not None and (
                d["model"] not in (SMALL, LARGE) or d["tokens"] <= 0 or d["calls"] != 1
            ):
                raise ValueError("Incomplete inference accounting")
            if d["cause"]:
                cause = d["cause"]
                ids = {
                    w["peaks"]["upstream_ms" if cause == "upstream" else cause]
                    for w in expected
                    if w["time"] in signals(expected).get(cause, [])
                }
                if (
                    not d["check"]
                    or len(d["event_ids"]) != 1
                    or d["event_ids"][0] not in ids
                    or d["runbook_ids"] != ["rb-" + cause]
                    or "rb-" + cause not in [h["id"] for h in record["hits"]]
                ):
                    raise ValueError("Unsupported citation")
            elif d["route"] != "human":
                raise ValueError("Missing decision")
    for arm in ("baseline", "router"):
        if summarize(records, arm) != report[arm]:
            raise ValueError("Metrics differ from predictions")


def bind(folder):
    report = json.loads((folder / "report.json").read_text())
    predictions = (folder / "predictions.jsonl").read_bytes()
    validate([json.loads(r) for r in predictions.splitlines()], report)
    report["tag"] = report["image"]
    report["image"] = verify_image(report["tag"], report["code"])
    report["predictions_sha256"] = digest(predictions)
    report["eligible"] = gate(report)
    (folder / "verified.json").write_text(json.dumps(report, indent=2))
    print(report["image"], "eligible for review:", report["eligible"])
    if not report["eligible"]:
        raise SystemExit("Release blocked")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=Path("reports/local/tune/real"))
    bind(parser.parse_args().folder)
