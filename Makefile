-include .env
export
PY=.venv/bin/python
.DEFAULT_GOAL := setup
REPORT ?= reports/tuning-0efef2c.json
.PHONY: benchmark
benchmark:
	$(PY) -m sentinel.compare $(REPORT) $(if $(PREDICTIONS),--predictions $(PREDICTIONS))
K=kubectl --context kind-sentinelops
COMPOSE=docker compose -f deploy/compose.yaml
.PHONY: setup up seed train demo test deploy smoke evaluate down api ui drill offline ci-smoke monitor
setup:
	uv sync --frozen --all-extras
	test -f .env || cp .env.example .env
up:
	$(COMPOSE) up -d --wait
monitor:
	$(COMPOSE) -f deploy/monitoring.yaml --profile monitoring up -d --wait prometheus grafana
seed:
	$(PY) -m sentinel.data
train:
	$(PY) -m sentinel.detect
api:
	$(PY) -m uvicorn sentinel.api:app
ui:
	$(PY) -m streamlit run sentinel/ui.py --server.address 127.0.0.1
demo:
	$(PY) -m sentinel.demo
test:
	.venv/bin/ruff check sentinel tests --select E4,E7,E9,F,I
	.venv/bin/ruff format --check sentinel tests
	QDRANT_URL= OTEL_EXPORTER_OTLP_ENDPOINT= PROFILE=full $(PY) -m pytest -q
deploy: up
	bash deploy/kind.sh local
offline:
	bash deploy/kind.sh offline
ci-smoke:
	$(COMPOSE) up -d --wait db
	bash deploy/kind.sh smoke
	$(MAKE) smoke
smoke:
	$(K) exec deployment/sentinelops -- python -m sentinel.demo
drill:
	bash deploy/drill.sh
evaluate:
	bash deploy/evaluate.sh
down:
	-helm uninstall sentinelops --kube-context kind-sentinelops
	$(COMPOSE) -f deploy/monitoring.yaml --profile monitoring down
