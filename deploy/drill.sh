#!/usr/bin/env bash
set -euo pipefail
k=(kubectl --context kind-sentinelops)
"${k[@]}" rollout status deployment/sentinelops --timeout=120s
pod=$("${k[@]}" get pods -l app=sentinelops -o jsonpath='{.items[0].metadata.name}')
start=$SECONDS
"${k[@]}" delete pod "$pod" --wait=false
while (( SECONDS - start < 120 )); do
  ready=$("${k[@]}" get pods -l app=sentinelops --field-selector=status.phase=Running -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[0].ready}{"\n"}{end}' | grep -v "$pod" | grep -c true || true)
  if [[ $ready == 2 ]]; then
    echo "Two ready replicas after $((SECONDS-start)) seconds"
    exit 0
  fi
  sleep 1
done
exit 1
