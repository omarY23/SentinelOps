"""Paired replay. No final-split access without explicit CLI selection."""

import argparse
import json
import os
import re
import subprocess
import time
from collections import Counter
from pathlib import Path

import httpx
import numpy as np

from sentinel.compare import comparison
from sentinel.data import dataset, episode
from sentinel.detect import VERSION, groups, score, windows
from sentinel.investigate import LARGE, PROMPT, SMALL, investigate
from sentinel.retrieve import retrieve


def summarize(records, arm):
    n = len(records)
    critical = [x for x in records if x["label"]["critical"]]
    errors = Counter()
    for x in records:
        if x[arm]["cause"] != x["label"]["cause"]:
            errors[x["label"]["cause"]] += 1
    results = [x[arm] for x in records]
    return dict(
        n=n,
        critical=len(critical),
        critical_recall=sum(x["detected"] for x in critical) / len(critical),
        misses=sum(not x["detected"] for x in records),
        accuracy=1 - sum(errors.values()) / n,
        errors=dict(errors),
        wrong=sum(
            bool(x[arm]["cause"]) and x[arm]["cause"] != x["label"]["cause"]
            for x in records
        ),
        recall5=sum(
            x["label"]["runbook"] in [h["id"] for h in x["hits"]] for x in records
        )
        / n,
        review_rate=sum(d["route"] == "human" for d in results) / n,
        rejected=sum(d.get("reason", "").startswith("unsupported") for d in results),
        missing=sum(
            not x["hits"]
            or (
                x[arm]["cause"]
                and (not x[arm]["event_ids"] or not x[arm]["runbook_ids"])
            )
            or False
            for x in records
        ),
        failed=sum(
            d.get("reason") in ("inference unavailable", "invalid response")
            for d in results
        ),
        p50=float(np.percentile([d["elapsed"] for d in results], 50)),
        p95=float(np.percentile([d["elapsed"] for d in results], 95)),
        **{k: sum(d[k] for d in results) for k in ("calls", "tokens", "seconds")},
    )


def gate(report):
    try:
        if (
            report["split"] != "tune"
            or report["fake"]
            or not re.fullmatch(r"sha256:[a-f0-9]{64}", report["image"])
            or not re.fullmatch(r"[a-f0-9]{40}", report["code"])
            or not all(report[key] for key in ("detector", "prompt", "data"))
            or not np.isfinite(report["drift"]["false_alerts_per_hour"])
            or not np.isfinite(report["token_reduction"])
            or not report["vector"]
        ):
            return False
        if not all(
            re.fullmatch(r"[a-f0-9]{64}", report["models"][k]) for k in (SMALL, LARGE)
        ):
            return False
        for arm in ("router", "baseline"):
            m = report[arm]
            if any(
                not np.isfinite(m[k])
                for k in (
                    "critical_recall",
                    "accuracy",
                    "tokens",
                    "seconds",
                    "calls",
                    "p50",
                    "p95",
                    "review_rate",
                    "recall5",
                    "misses",
                    "wrong",
                    "rejected",
                )
            ):
                return False
            if (
                m["n"] != 200
                or m["critical"] < 30
                or m["critical_recall"] < 0.95
                or m["missing"]
                or m["failed"]
                or m["tokens"] <= 0
                or not 0 <= m["accuracy"] <= 1
                or not 0 <= m["critical_recall"] <= 1
                or not 0 < m["calls"] <= m["n"]
            ):
                return False
        return report["router"]["accuracy"] + 0.02 >= report["baseline"]["accuracy"]
    except (KeyError, TypeError, AttributeError):
        return False


def drift():
    from scipy.stats import ks_2samp

    def replay(shift):
        rows = [
            w
            for seed in range(1000, 1050)
            for w in windows(episode(seed, shift=shift)[0])
        ]
        return [w["rpm"] for w in rows], len(list(groups(score(rows)))) / 5

    reference = [
        w["rpm"] for seed in range(1100, 1120) for w in windows(episode(seed)[0])
    ]
    _, base = replay(False)
    shifted, after = replay(True)
    statistic = float(ks_2samp(reference, shifted).statistic)
    return dict(
        ks_rpm=statistic,
        false_alerts_per_hour=base,
        shifted_false_alerts_per_hour=after,
        reevaluate=statistic > 0.2,
        retraining_review=statistic > 0.2 and after > base,
    )


def run(split, models, fake):
    records = []
    for events, label in dataset(split):
        start = time.perf_counter()
        detected = next(
            (
                group
                for group in groups(score(list(windows(events))))
                if any(label["start"] <= w["time"] < label["end"] for w in group)
            ),
            [],
        )
        hits = retrieve(detected) if detected else []
        shared = time.perf_counter() - start
        records.append(
            dict(
                label=label,
                detected=bool(detected),
                hits=hits,
                windows=detected,
                shared=shared,
            )
        )
    # Keep one model resident at a time on single-GPU laptops.
    for arm in ("router", "baseline"):
        for i, row in enumerate(
            sorted(records, key=lambda r: r["label"]["seed"] % 20 == 0)
        ):
            if i % 20 == 0:
                print(arm, i, flush=True)
            detected, hits, shared = row["windows"], row["hits"], row["shared"]
            t = time.perf_counter()
            d = (
                investigate(detected, baseline=arm == "baseline", hits=hits)
                if detected
                else dict(cause=None, route="miss", calls=0, tokens=0, seconds=0)
            )
            row[arm] = dict(**d, elapsed=shared + time.perf_counter() - t)
    report = dict(
        split=split,
        models=models,
        fake=fake,
        vector=bool(os.getenv("QDRANT_URL")),
        image=os.getenv("IMAGE_ID", "unbound"),
        detector=VERSION,
        prompt=PROMPT,
        data="synthetic-v1",
        code=os.getenv("CODE_VERSION")
        or subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        drift=drift(),
        **{arm: summarize(records, arm) for arm in ("router", "baseline")},
    )
    tokens = report["baseline"]["tokens"]
    report["token_reduction"] = (
        1 - report["router"]["tokens"] / tokens if tokens else None
    )
    report["eligible"] = gate(report)
    out = Path("reports/local") / split / ("fake" if fake else "real")
    out.mkdir(parents=True, exist_ok=True)
    if not fake:
        try:
            report["efficiency"], markdown = comparison(report, records)
        except ValueError as exc:
            report["eligible"] = False
            markdown = f"Comparison unavailable. {exc}\n"
        (out / "comparison.md").write_text(markdown, encoding="utf-8")
        print(markdown)
    (out / "predictions.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in records)
    )
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    if not fake:
        import mlflow

        os.environ["MLFLOW_ALLOW_FILE_STORE"] = "true"
        mlflow.set_tracking_uri(Path("mlruns").resolve().as_uri())
        with mlflow.start_run():
            mlflow.log_params(
                {
                    k: report[k]
                    for k in (
                        "split",
                        "image",
                        "models",
                        "detector",
                        "prompt",
                        "data",
                        "code",
                    )
                }
            )
            for arm in ("router", "baseline"):
                mlflow.log_metrics(
                    {arm + "_" + k: v for k, v in report[arm].items() if k != "errors"}
                )
            if "efficiency" in report:
                mlflow.log_metrics(report["efficiency"])
            for name in ("predictions.jsonl", "report.json", "comparison.md"):
                mlflow.log_artifact(str(out / name))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["tune", "final"], default="tune")
    parser.add_argument("--fake", action="store_true")
    parser.add_argument(
        "--pending-image",
        action="store_true",
        help="Defer digest verification to sentinel.release",
    )
    args = parser.parse_args()
    models = {}
    os.environ["FAKE_MODEL"] = "1" if args.fake else "0"
    if not args.fake:
        try:
            tags = (
                httpx.get(
                    os.getenv("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/tags"
                )
                .raise_for_status()
                .json()["models"]
            )
            models = {
                m["name"]: m["digest"] for m in tags if m["name"] in (SMALL, LARGE)
            }
        except httpx.HTTPError:
            pass
        if len(models) != 2 or os.getenv("PROFILE") == "small":
            raise SystemExit("SKIPPED: both Ollama models required")
    report = run(args.split, models, args.fake)
    if (
        not args.pending_image
        and not args.fake
        and args.split == "tune"
        and not report["eligible"]
    ):
        raise SystemExit("Release blocked")
