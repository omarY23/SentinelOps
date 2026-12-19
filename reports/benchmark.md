# Benchmark

## Design

Synthetic checkout traffic uses four fault families and disjoint seed and template ranges. The 600 history episodes use templates 0–11, the 200 tuning episodes use 12–15, and the 200 reserved episodes use 16–19. The detector trains only on healthy periods. Runbooks are the sole retrieval corpus. The tuning set has 67 critical episodes. Criticality is assigned by seed, independent of severity. Ten pool incidents deliberately omit the pool gauge.

A labeled episode counts as detected once when a flagged group overlaps its active interval. The paired harness uses the first overlapping group, retrieves five runbooks once and gives both strategies identical features and evidence. The router runs first and groups masked cases last to limit model swapping. The baseline uses 7B on every detection. Timing includes shared feature extraction and retrieval plus each strategy's own routing and generation. No hosted rates or costs are estimated.

Accuracy includes misses and abstentions as failures. Rejected outputs are counted separately from accepted unsupported claims. A validator checks each claimed diagnosis against a measured peak, a retrieved runbook and a predefined check. Model outputs are constrained by schema. The same signal thresholds guide routing and validation, so these results do not measure unrestricted root-cause reasoning.

## Simulated tuning run

With the real MiniLM retriever and fake generator, both strategies detected 67 of 67 critical incidents. Each scored 190 of 200 diagnoses correctly and abstained on all ten masked pool cases. Both retrieved the correct runbook on all 200 cases. The router made 160 simulated calls compared with 200 for the baseline. Token savings cannot be inferred from this run. The fake generator receives derived symptoms and has no independent diagnostic ability.

Across five held-out healthy hours the detector raised 3.4 false alerts per hour. Doubling synthetic traffic shifted the request-rate distribution completely (KS statistic 1.0). The shifted replay produced 0.2 alerts per hour. That comparison triggers reevaluation without supporting retraining. The healthy sample is small and the threshold needs work before operational use.

## Scope

All inputs are synthetic. Request volumes are low, each episode contains at most one fault, and the masked cases belong to one category. The benchmark does not test concurrent outages, production logs or an operator's time to resolve incidents. Local CPU and GPU contention, model loading and cache order affect latency. The final split remains reserved.
