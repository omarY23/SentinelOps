# Candidate review and rollback

## Evaluation

Use a clean checkout and `make setup up`. Ensure both Ollama tags and Qdrant are available. Run `make evaluate`. A full paired replay can take tens of minutes. The shell wrapper builds an image tagged with the Git revision and runs the host evaluator against that checkout. The verifier compares Python source files and dependency metadata in the image with Git, then binds the Docker image ID to the report. The timing is for the host Python environment. It does not measure HTTP or Kubernetes overhead.

Inspect `reports/local/tune/real/`. The raw predictions, report and verified report are local. MLflow tracks versions, metrics and artifacts in `mlruns/`. The verified report adds the content digest and prediction checksum. Keep both when reviewing. A missing model yields a skipped evaluation and a nonzero exit. Failed checks block eligibility. A prior report is never approval for a different revision or image.

The gate checks a frozen 200-episode tuning replay, validates citations against regenerated data, requires complete metrics and model identifiers, and rejects critical recall below 95% or a diagnosis drop exceeding two percentage points. A missing gauge with a deliberate abstention counts as incorrect. It is allowed when no diagnosis is asserted. An unsupported assertion or missing retrieval blocks release. Retried model calls block verification because the service cannot count tokens for failed attempts. Tests include deliberately degraded candidates.

The 85% absolute accuracy, 90% retrieval and 30% token reduction goals are reported separately. Review all failures, false alerts and the traffic-shift result before promotion. Distribution drift triggers reevaluation. Consider retraining only after labeled degradation and human review. The [frozen holdout](../reports/benchmark.md) was evaluated on 2026-12-21. Future comparisons on these cases are regression tests. Reserve new unseen cases for independent evaluation of future policies. This separate run cannot grant approval.

## GitOps

No image is automatically promoted or published. The [Argo CD application](../deploy/argo.yaml) deliberately references an absent `approved.yaml` until a reviewed image exists. Do not install the application before approval.

1. Review the verified report, source revision, exact model digests and image ID. Ensure the reviewed image is available in the target kind node. For offline use, tag that exact local ID with a unique, never-reused release tag. Verify the tag still resolves to the same image ID before `kind load docker-image`. A registry digest is distinct from a Docker config ID.
2. After human approval, commit `deploy/chart/approved.yaml` with the reviewed `image` reference and `pullPolicy: Never` for preloaded images. Use an immutable repository digest if using a separately approved registry. Record the report checksum in the change. Keep previous images cached.
3. In a separate local cluster with Argo CD installed, configure Git read access, the database Secret, and other service endpoints. Apply the application manifest to the local Argo CD namespace. Do not have a manual Helm release managing the same objects. Observe sync and check rollout status and smoke results.
4. To roll back, revert only the promotion commit, review the diff and push the revert. Verify Argo CD reconciles to the previous image and repeat the smoke test. For a first release without a known-good predecessor, establish a previous approved image first.

CI runs lint, pytest, chart validation and a fake-model kind smoke test. It has read-only repository permission and no deployment or registry credentials.
