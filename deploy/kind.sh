#!/usr/bin/env bash
set -euo pipefail
name=sentinelops
ctx=kind-$name
kind get clusters | grep -qx "$name" || kind create cluster --name "$name" --wait 120s
k=(kubectl --context "$ctx")
mode=${1:-local}
args=()
image=sentinelops:$mode
if [[ $mode == smoke ]]; then
  args=(-f deploy/smoke.yaml)
  docker build --build-arg EXTRAS= -t "$image" -f deploy/Dockerfile .
elif [[ $mode == local ]]; then
  docker build -t "$image" -f deploy/Dockerfile .
elif [[ $mode == offline ]]; then
  image=${IMAGE:-sentinelops:local}
else
  exit 2
fi
kind load docker-image "$image" --name "$name"
# Use Docker networking so the database does not need a public host binding.
db=$(docker compose -f deploy/compose.yaml ps -q db)
docker network inspect kind --format '{{range .Containers}}{{println .Name}}{{end}}' | grep -qx sentinelops-db-1 || docker network connect kind "$db"
ip=$(docker inspect -f '{{.NetworkSettings.Networks.kind.IPAddress}}' "$db")
"${k[@]}" create secret generic sentinel-db --from-literal=url="postgresql+psycopg://postgres:${POSTGRES_PASSWORD:-sentinel}@$ip/sentinel" --dry-run=client -o yaml | "${k[@]}" apply -f -
helm upgrade --install sentinelops deploy/chart --kube-context "$ctx" "${args[@]}" --set-string image="$image" --wait --timeout 4m
"${k[@]}" exec deployment/sentinelops -- python -c "from sentinel.storage import engine; engine.connect().close()"
if [[ $mode != smoke ]]; then
  "${k[@]}" exec deployment/sentinelops -- python -c "import os,httpx; [print(k,httpx.get(os.environ[k]+path).raise_for_status().status_code) for k,path in [('QDRANT_URL','/collections'),('OLLAMA_URL','/api/tags'),('OTEL_EXPORTER_OTLP_ENDPOINT','/')]]"
fi
