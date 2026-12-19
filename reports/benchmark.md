# Benchmark

## Real-model tuning results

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

All inputs are synthetic. Request volumes are low, each episode contains at most one fault, and the masked cases belong to one category. The benchmark does not test concurrent outages, production logs or an operator's time to resolve incidents. Local CPU and GPU contention, model loading and cache order affect latency. The final split remains reserved.
