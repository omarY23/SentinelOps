"""Compare a paired routing replay with its always-large control."""

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np


def reductions(report):
    """Return percentages. Negative values mean the router used more."""
    b, r = report["baseline"], report["router"]
    n = b["n"]
    if report["fake"] or n <= 0 or n != r["n"]:
        raise ValueError("A real paired replay of equal size is required")
    if b["calls"] != n or any(
        m["failed"] or m["misses"] or m["missing"] or m["calls"] > n for m in (b, r)
    ):
        raise ValueError(
            "Incomplete inference or evidence. Check the replay before reporting savings"
        )
    if r["calls"] and not r["tokens"]:
        raise ValueError("Missing router token counts")
    result = {}
    for key in ("p50", "p95", "tokens", "calls"):
        if not (
            math.isfinite(b[key])
            and math.isfinite(r[key])
            and b[key] > 0
            and r[key] >= 0
        ):
            raise ValueError(f"Invalid {key} measurement")
        result[key + "_reduction_pct"] = 100 * (b[key] - r[key]) / b[key]
    result.update(
        tokens_saved=b["tokens"] - r["tokens"],
        accuracy_change_pp=100 * (r["accuracy"] - b["accuracy"]),
    )
    return result


def comparison(report, records=None):
    stats = reductions(report)
    b, r = report["baseline"], report["router"]
    n = b["n"]
    lines = [
        f"## Routing benchmark across {n} {'tuning' if report['split'] == 'tune' else report['split']} episodes",
        "",
        "| Metric | Always 7B | Router | Reduction |",
        "|---|---:|---:|---:|",
    ]
    for key, label, fmt in [
        ("p50", "Median replay latency (s)", ".3f"),
        ("p95", "p95 replay latency (s)", ".3f"),
        ("tokens", "Total tokens", ","),
        ("calls", "Model calls", ","),
    ]:
        lines.append(
            f"| {label} | {b[key]:{fmt}} | {r[key]:{fmt}} | {stats[key + '_reduction_pct']:.2f}% |"
        )
    lines.append(
        f"| Tokens per incident | {b['tokens'] / n:.2f} | {r['tokens'] / n:.2f} | {stats['tokens_reduction_pct']:.2f}% |"
    )
    if records is not None:
        if len(records) != n or len({row["label"]["seed"] for row in records}) != n:
            raise ValueError("Incomplete or duplicated episode pairs")
        for arm in ("baseline", "router"):
            decisions = [row[arm] for row in records]
            if any(
                d["calls"] not in (0, 1)
                or (d["calls"] and (d["tokens"] <= 0 or d["seconds"] <= 0))
                or (
                    not d["calls"]
                    and (d.get("route") != "rule" or d["tokens"] or d["seconds"])
                )
                or not math.isfinite(d["seconds"])
                or d["seconds"] < 0
                for d in decisions
            ):
                raise ValueError(
                    "Retries or missing measurements prevent reliable savings estimates"
                )
            for key in ("tokens", "calls"):
                if sum(d[key] for d in decisions) != report[arm][key]:
                    raise ValueError(f"{key} differ from the report")
        for q in (50, 95):
            base, routed = [
                float(np.percentile([row[arm]["seconds"] for row in records], q))
                for arm in ("baseline", "router")
            ]
            if base > 0:
                pct = 100 * (base - routed) / base
                stats[f"inference_p{q}_reduction_pct"] = pct
                lines.append(
                    f"| p{q} inference time per incident (s) | {base:.3f} | {routed:.3f} | {pct:.2f}% |"
                )
    lines.extend(
        [
            "",
            f"Net tokens saved {stats['tokens_saved']:,}. Diagnosis accuracy was {b['accuracy']:.2%} for always 7B and {r['accuracy']:.2%} for routing.",
            "",
            "Replay latency includes detection, retrieval, routing and generation. Inference time measures the model request and counts skipped calls as zero. Each reduction compares the two strategy aggregates. Negative values indicate an increase.",
        ]
    )
    return stats, "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument(
        "--predictions",
        type=Path,
        help="Optional matching JSONL from a verified replay",
    )
    args = parser.parse_args()
    report = json.loads(args.report.read_text())
    rows = None
    if args.predictions:
        raw = args.predictions.read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(raw).hexdigest() != report.get("predictions_sha256"):
            parser.error("Prediction checksum differs from the verified report")
        rows = [json.loads(line) for line in raw.splitlines()]
    try:
        print(comparison(report, rows)[1])
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
