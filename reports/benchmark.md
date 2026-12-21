# Benchmark

## Frozen evaluation on 200 held-out incidents

On 2026-12-21 the router and always-7B baseline each diagnosed **190 of 200** held-out synthetic incidents correctly. Routing used **20.54% fewer tokens** and reduced **p95 replay latency by 65.45%** in this run. Both strategies returned exactly the same top-ranked cause or abstention on every episode.

The [protocol](final-protocol.md) was pushed as `d16b7e8` before scoring. The evaluated code was `24b489c`. Both models matched the tuning digests. The same process completed despite a connection interruption. No episodes were dropped or rerun. The [audited JSON](final-24b489c.json) includes the raw prediction checksum, model identifiers and independent percentile calculation. MLflow run `4282b331203a4a1383bf9372388b3bc9` holds the local artifacts.

| Held-out metric | Always Qwen 2.5 7B | Frozen router | Reduction |
|---|---:|---:|---:|
| Replay p50 | 6.297 s | 1.447 s | 77.01% |
| Replay p95 | 9.079 s | 3.137 s | 65.45% |
| Inference time per incident p50 | 6.088 s | 1.420 s | 76.68% |
| Inference time per incident p95 | 9.031 s | 3.112 s | 65.54% |
| Prompt and completion tokens | 145,152 | 115,339 | 20.54% |
| Model calls | 200 | 160 | 20% |
| Critical recall | 67/67 | 67/67 | — |
| Runbook Recall@5 | 200/200 | 200/200 | — |
| Diagnosis accuracy | 95% | 95% | — |
| Human review | 10/200 | 10/200 | — |

The router used 40 exact rules, 150 small-model calls and 10 large-model calls. Both strategies abstained on all ten masked pool cases, counted as errors. Each got 40/50 pool, 50/50 upstream, 50/50 memory and 50/50 queue diagnoses right. The audit verified all accepted citations against the measured events and retrieved runbooks. No retries or failed calls were recorded. The 29,813 tokens saved fall short of the 30% savings target.

Replay time includes shared detection and retrieval, then each strategy's routing and generation. Inference time includes zero for rule bypass. Percentiles use all observations. The slowest routed episode took 140.25 seconds (seed 889), versus 57.59 seconds for the slowest baseline episode (seed 800). The reason for the long routed call is unknown. The router ran first on the same laptop. Baseline median latency increased from 3.90 seconds in its first 50 cases to 8.59 seconds in its last 50. Hardware load and execution order may have affected the speed comparison. Treat the results as single-run measurements.

Use `make benchmark REPORT=reports/final-24b489c.json` to print the aggregate comparison. Add `PREDICTIONS=reports/local/final/real/predictions.jsonl` on the original host to verify the checksum and recompute inference percentiles. This host evaluation does not authorize an image release. The tuning-only gate sets `eligible` to false for final runs.

## Real-model tuning results

Median replay latency fell **58.05%** and p95 fell **24.66%** against always using Qwen 2.5 7B. Each percentage compares the baseline and routed percentiles across the same 200 synthetic episodes. Replay latency includes detection and retrieval. The model-request component alone fell 58.82% at the median and 24.64% at p95 per incident, counting bypassed requests as zero.

Run `make benchmark` or `python -m sentinel.compare reports/tuning-0efef2c.json` in the project environment for the saved comparison. To include model-request percentiles, append `--predictions reports/local/tune/real/predictions.jsonl` to the Python command when the matching local file is available. The tool checks its checksum.

For fresh measurements run `make evaluate` with both models and Qdrant available. Open `reports/local/tune/real/comparison.md` or inspect the reduction percentages in MLflow. Use `make benchmark REPORT=reports/local/tune/real/verified.json PREDICTIONS=reports/local/tune/real/predictions.jsonl` to display the verified local run. A negative reduction means the router used more.

**Routing preserved diagnosis accuracy and saved 20.03% of tokens.** This falls short of the proposed 30% savings. Forty pool cases bypassed inference. Ten masked cases went to human review under both strategies. There were no incorrect accepted causes and no unsupported accepted citations in the replay verifier.

| Metric | Router | Always 7B |
|---|---:|---:|
| Critical episodes detected | 67/67 | 67/67 |
| Missed episodes | 0 | 0 |
| Top-ranked accuracy | 95% | 95% |
| Runbook Recall@5 | 100% | 100% |
| Human review | 5% | 5% |
| Rejected or unsupported responses | 10 | 10 |
| Model calls | 160 | 200 |
| Prompt and completion tokens | 115,005 | 143,815 |
| Tokens per episode | 575.0 | 719.1 |
| Median latency | 1.68 s | 4.01 s |
| p95 latency | 3.77 s | 5.00 s |
| Recorded inference time | 342.10 s | 6,308.89 s |

Two baseline observations, seeds 776 and 781, measured 5,117.30 and 396.23 seconds. Both exceeded the configured HTTP inactivity timeout without registering a retry. The cause was not established. The next largest value was 8.39 seconds. The table retains both outliers. **Do not infer a total runtime speedup from this run.** Repeat on a dedicated, continuously awake host before drawing performance conclusions.

Each category contained 50 episodes. Both strategies got 40 pool, 50 upstream, 50 memory and 50 queue diagnoses right. All ten errors were abstentions on masked pool episodes. Neither method recovered the hidden cause. A useful next experiment would vary missing gauges across every family and include competing signals.

The [verified report](tuning-0efef2c.json) binds the host replay to candidate `0efef2c`, its local Docker image ID, exact Ollama model digests and normalized prediction checksum. The source and lock matched the container. MLflow run `581ac5288f4d41ac920ac34b7599428a` stored the raw predictions and pre-verification report locally. Source and citation verification subsequently made the candidate eligible for review. No promotion was performed. Later UI, API telemetry, validation and operations changes are outside that image. No result here grants approval for HEAD.

## Design

Synthetic checkout traffic uses four fault families and disjoint seed and template ranges. The 600 history episodes use templates 0–11, the 200 tuning episodes use 12–15, and the 200 reserved episodes use 16–19. The detector trains only on healthy periods. Runbooks are the sole retrieval corpus. The tuning set has 67 critical episodes. Criticality is assigned by seed, independent of severity. Ten pool incidents deliberately omit the pool gauge.

A labeled episode counts as detected once when a flagged group overlaps its active interval. The paired harness uses the first overlapping group, retrieves five runbooks once and gives both strategies identical features and evidence. The router runs first and groups masked cases last to limit model swapping. The baseline uses 7B on every detection. Timing includes shared feature extraction and retrieval plus each strategy's own routing and generation. No hosted rates or costs are estimated.

Accuracy includes misses and abstentions as failures. Rejected outputs are counted separately from accepted unsupported claims. A validator checks each claimed diagnosis against a measured peak, a retrieved runbook and a predefined check. Model outputs are constrained by schema. The same signal thresholds guide routing and validation, so these results do not measure unrestricted root-cause reasoning.

## Simulated tuning run

With the real MiniLM retriever and fake generator, both strategies detected 67 of 67 critical incidents. Each scored 190 of 200 diagnoses correctly and abstained on all ten masked pool cases. Both retrieved the correct runbook on all 200 cases. The router made 160 simulated calls compared with 200 for the baseline. Token savings cannot be inferred from this run. The fake generator receives derived symptoms and has no independent diagnostic ability.

Across five held-out healthy hours the detector raised 3.4 false alerts per hour. Doubling synthetic traffic shifted the request-rate distribution completely (KS statistic 1.0). The shifted replay produced 0.2 alerts per hour. That comparison triggers reevaluation without supporting retraining. The healthy sample is small and the threshold needs work before operational use.

## Scope

All inputs are synthetic. Request volumes are low, each episode contains at most one fault, and the masked cases belong to one category. The benchmark does not test concurrent outages, production logs or an operator's time to resolve incidents. Local CPU and GPU contention, model loading and cache order affect latency. The final split is now consumed. Seeds and template IDs were disjoint, but all splits share the same generator and fault families.
