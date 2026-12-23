# SentinelOps AI

SentinelOps detects synthetic checkout outages, finds relevant runbooks and suggests a cause with supporting evidence. Engineers review uncertain cases. Remediation stays manual.

[Walkthrough and drill log](docs/operations.md) · [Benchmark](reports/benchmark.md) · [Release procedure](docs/release.md)

[![On 200 held-out synthetic incidents, SentinelOps reduced median latency by 77.01%, p95 latency by 65.45% and tokens by 20.54% versus always using Qwen 2.5 7B. Both achieved 95% diagnosis accuracy.](docs/benchmark.svg)](reports/benchmark.md)

One [local replay](reports/benchmark.md) with a frozen routing policy. The 7B baseline slowed during the run, so latency gains may vary.

## Dashboards

The first three views show a local synthetic replay. MLflow compares the [held-out results](reports/benchmark.md). Click any screenshot to enlarge.

| Streamlit · Incident review | Grafana · Live inference metrics |
|---|---|
| [![Checkout queue, latency timeline and suggested diagnosis](docs/screenshots/streamlit.png)](docs/screenshots/streamlit.png) | [![Route volume, p95 generation time, token use and failures](docs/screenshots/grafana.png)](docs/screenshots/grafana.png) |
| **Phoenix · Investigation trace** | **MLflow · Router vs. always 7B** |
| [![Detection, retrieval, routing and generation spans for a small-model investigation](docs/screenshots/phoenix.png)](docs/screenshots/phoenix.png) | [![Held-out accuracy, recall, model calls, latency and tokens](docs/screenshots/mlflow.png)](docs/screenshots/mlflow.png) |

## CI and local deployment

```mermaid
flowchart LR
  A[GitHub Actions] --> B["Lint, pytest and Helm checks"]
  B --> C[Docker build]
  C --> D[Helm deploy to kind]
  D --> E[API smoke test]
```

In the [recovery drill](docs/operations.md#failure-drill-log), Kubernetes restored **2 ready API replicas in 9 seconds** after one pod was deleted.

## Laptop setup

Use Linux or WSL2 with Docker Compose v2, Make, Git, uv, Python 3.12 and host Ollama. The lock supports Python 3.11–3.13. For kind, install kubectl, kind 0.30 and Helm 3.18. Budget roughly 16 GB of RAM for the full stack and additional disk for images and model caches. The installed model weights were about 1.9 GB and 4.7 GB. Runtime memory also depends on context size and GPU offload.

```sh
make setup
ollama pull qwen2.5:3b
ollama pull qwen2.5:7b
make up
make seed train
make test
make api
```

With the API running, use another terminal.

```sh
make demo
make ui
```

Open [the queue](http://127.0.0.1:8501), [API docs](http://127.0.0.1:8000/docs) and [Phoenix](http://127.0.0.1:6006). The first vector request downloads a fixed MiniLM revision. Model inference stays local. Change host addresses in the generated `.env` if WSL cannot reach the host via loopback. Keep the demo on trusted local networks. It has no authentication and uses sample database credentials. No paid endpoints, registry uploads or cloud resources are configured.

For limited hardware, skip the 7B pull and set `PROFILE=small` in `.env`. Ambiguous cases go to review. Paired evaluations require both tags. For a minimal test installation use `uv sync --frozen` and `make test`. With no environment variables the API uses SQLite and TF-IDF. Set `FAKE_MODEL=1` for deterministic offline generation. A configured Qdrant outage always surfaces as missing evidence.

## How it works

```mermaid
flowchart LR
  A[Seeded JSON events] --> B[FastAPI]
  B --> C[(PostgreSQL)]
  C --> D[Minute features]
  J[CronJob] --> D
  D --> E[Isolation Forest and SLO thresholds]
  E --> F[Grouped incidents]
  F --> G[MiniLM and Qdrant]
  G --> H{Route}
  H --> I[Pool rule]
  H --> K[Ollama 3B or 7B]
  I --> L[Validate citations]
  K --> L
  L --> C
  C --> M[Streamlit review]
  M --> B
  E -.-> N[Phoenix]
  H -.-> O[Prometheus]
```

- **Generate** writes JSONL and separate label files under `data/`. Labels include onset, end, criticality and expected runbook. Twenty fault templates combine four causes with five severity profiles. Healthy seeds are separate. The benchmark regenerates inputs by seed.
- **Detect** groups UTC minutes by service. The detector trains on 120 healthy minutes. A 5% error share or 400 ms p95 also flags a minute. Consecutive flags merge. Late events update the affected window and regroup timelines.
- **Retrieve** searches six curated runbooks and records five source IDs and scores. No incidents or labels are indexed. Changing the corpus requires a new collection version.
- **Investigate** uses a pool signature, a small model for other single signals and a large model for ambiguous cases. Only aggregates and selected IDs reach the model. Accepted results need a matching peak event, runbook, check and unique measured signal. Human review handles unsupported responses, failed dependencies and exhausted retries.
- **Review** stores feedback against the diagnosis trace separately from immutable request events. Logs and model output are untrusted. Only predefined diagnostic text can become a recommendation.

## API

| Method | Path | Behavior |
|---|---|---|
| POST | `/events` | Array of 1–5000 requests. IDs are idempotent. Add `?process=false` for scheduled scoring. |
| GET | `/incidents` | Active investigation queue |
| GET | `/incidents/{id}` | Timeline, source events, routing, evidence and reviews |
| POST | `/incidents/{id}/reviews` | Send `{"decision":"accept"}` or `{"decision":"correct","correction":"..."}` |
| GET | `/live`, `/ready`, `/metrics` | Process, database and Prometheus endpoints |

## Commands

| Target | Purpose |
|---|---|
| `make setup` | Install the locked environment and initialize a local configuration |
| `make up` | Start PostgreSQL, Qdrant and Phoenix |
| `make monitor` | Load the local Prometheus rules and Grafana dashboard for the host API |
| `make seed train` | Generate data and fit a trusted local detector artifact |
| `make api`, `make ui` | Start each foreground service in its own terminal |
| `make demo` | Replay complete and masked pool incidents twice |
| `make test` | Lint, format check and pytest |
| `make deploy` | Build and load the full image and install Helm in kind |
| `make smoke` | Exercise ingestion and investigation inside an API pod |
| `make drill` | Replace one demo pod and time recovery |
| `make evaluate` | Build a versioned candidate, run paired local inference and verify the report |
| `make benchmark REPORT=reports/final-24b489c.json` | Reproduce the chart values from the held-out report |
| `make down` | Uninstall the demo Helm release and stop Compose, preserving volumes and cluster |

See [operations](docs/operations.md) for limitations, networking and cleanup. The local demo scans stored events on each batch and serializes scoring across replicas. Use small synthetic datasets. It is not designed for production ingestion.
