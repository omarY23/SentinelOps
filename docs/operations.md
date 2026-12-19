# Local operations

## 90-second walkthrough

Start the API and Streamlit first. Preload the embedding model and Ollama weights. Prepare `make demo` before presenting so cold starts do not affect the walkthrough.

| Time | Show |
|---|---|
| 0–15 s | Open the incident queue. Explain that both synthetic checkout episodes have high latency and HTTP 503s. |
| 15–35 s | Select the rule route. Inspect p95, error share and pool occupancy. Open Evidence and compare the cited event with the aggregate. |
| 35–50 s | Point out the runbook ID, score, check and zero model calls. The suggested check compares active connections to the configured limit. |
| 50–65 s | Switch to the masked episode. The pool gauge is missing. Explain why the symptoms alone do not identify a cause. |
| 65–80 s | Enter a correction after investigation. Refresh and show its trace ID in review history. |
| 80–90 s | Replay the same events. Show zero new records, then open the benchmark report and describe a failure. |

## Service topology

Compose binds ports to loopback. PostgreSQL uses 55432 on the host. The chart uses a Secret called `sentinel-db` with key `url`. The deployment script connects the demo database container to the kind network and obtains its private IP. Re-run deployment if the container IP changes. Both API pods and the CronJob use that Secret. Helm uses the `kind-sentinelops` context. Keep it separate from other clusters.

The chart defaults to Docker Desktop's `host.docker.internal` for Qdrant, Phoenix and Ollama. On native Linux, provide reachable private service addresses via Helm `env` overrides. Loopback-only host listeners cannot be assumed reachable from pods. Use a private Docker bridge or restricted forwarder. Do not expose unauthenticated services on a public interface.

- `make ci-smoke` builds a lightweight image, starts the database and runs two replays. Use a fresh demo database to avoid reusing stored diagnoses between profiles.
- `make deploy` builds the vector image, caches MiniLM at build time and installs two replicas. A database check and three HTTP checks run inside a pod.
- `make smoke` uses the in-pod API. To point Streamlit at Kubernetes, forward the Service with `kubectl --context kind-sentinelops port-forward svc/sentinelops 8000:8000` and stop any other listener on 8000.
- `make offline IMAGE=sentinelops:local` uses an existing local image and the chart pull policy Never. Prepare the cluster, kind node image, Compose services, model weights, Python environment and application image in advance. Export with `docker save` and import with `docker load` when moving machines.
- `make drill` targets one demo pod. The timer stops when two different pods are ready. This measures replica recovery, not request availability.
- `make down` stops the Helm release and Compose. Stop foreground API and UI terminals separately. To remove the disposable cluster use `kind delete cluster --name sentinelops`. Named database and vector volumes persist.

## Failure drill log

Local Windows Docker Desktop run with a Linux kind node. These measurements describe this run only.

| Exercise | Observation |
|---|---|
| PostgreSQL replay | 99 inserts, six windows processed, zero on repeat. |
| Helm smoke | Two ready replicas. 101 complete and 90 masked events. The pool case used the rule and the masked case requested review. |
| Pod deletion | The smoke deployment restored two ready replicas in 9 seconds. |
| Scheduled scoring | The CronJob completed and logged zero pending windows after replay. |
| Timeout | A simulated read timeout generated one attempt and two retries. The result requested review. An early real 3B call also timed out twice and produced an unsupported answer. The revised schema limits IDs to available evidence. |
| Offline retrieval | A full image started with Docker networking disabled returned “missing evidence: retrieval offline”, zero model calls and no hypothesis. |
| Full local image | The preloaded image rolled out. PostgreSQL connected, the three HTTP probes returned 200 and a Service replay accepted 106 events. |
| Monitoring | Prometheus reported a healthy host API scrape. Promtool validated the configuration and one alert. The Grafana search API returned the provisioned dashboard. |
| Review integrity | Tests rejected unknown citations and acceptance without a cause. A late minute bridged two investigations into one. |

## Example trace

The full image at revision `0efef2c` exported this rule-path trace to Phoenix. The trace ID was verified through the local spans API. The latest source suppresses framework request spans and groups processing under a batch span. The event and runbook citations below come from the stored diagnosis.

```json
{
  "trace_id": "5271b66068bc30186513058d1a76510d",
  "stages": ["detection", "investigate", "retrieval", "routing"],
  "route": "rule",
  "cause": "pool",
  "event_ids": ["4100-2-17"],
  "runbook_ids": ["rb-pool"],
  "top_score": 0.600804,
  "calls": 0
}
```

Generation adds one span per inference attempt. Raw logs, prompts, model output and secrets are excluded from application spans. Prometheus users can scrape `/metrics` on each API pod using the scrape annotations, load [the alert rule](../deploy/alerts.yaml) and import [the Grafana dashboard](../deploy/grafana.json) with a default Prometheus data source. The alert covers a failure ratio above 20% for five minutes. Short-lived CronJob process counters are not aggregated into API metrics.

## Optional host monitoring

With the host API listening on port 8000, run `make monitor`. Check [Prometheus targets](http://127.0.0.1:9090/targets), [alert status](http://127.0.0.1:9090/alerts) and [Grafana dashboards](http://127.0.0.1:3000/dashboards). Grafana permits local anonymous viewing. Keep these loopback bindings. For a native Linux host, the Prometheus container must reach the API over the Docker bridge. Adjust its private target if required. The dashboard needs at least two scrape samples before rates appear. An alert rule can fire locally without an external notification receiver.

## Limits

Local synthetic use only. No user authentication, tenant isolation or retention policy. The database stores raw text for authorized local review. Raw inputs must not contain actual secrets. No model can invoke a shell or select free-form remediation. Batches scan raw rows, serialize scoring under a lock and can wait on model inference. Use deferred processing for large replays. A retriever outage leaves a durable review request. Duplicate ingestion deliberately does not rerun inference. Use fresh event IDs for a new experiment. Keep a single deployment profile per database.

The local workflow was exercised from Windows PowerShell with Git Bash scripts. Linux CI, native Linux networking, a disconnected machine, dashboard rendering, alert delivery, private repository access from Argo CD and live GitOps rollback require separate verification.
