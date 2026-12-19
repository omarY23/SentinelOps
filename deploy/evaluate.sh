#!/usr/bin/env bash
set -euo pipefail
export CODE_VERSION=$(git rev-parse HEAD)
export IMAGE_ID=sentinelops:${CODE_VERSION:0:12}
git diff --quiet HEAD -- sentinel pyproject.toml uv.lock deploy/Dockerfile || { echo "Commit candidate changes first"; exit 1; }
docker build --label "org.opencontainers.image.revision=$CODE_VERSION" -t "$IMAGE_ID" -f deploy/Dockerfile .
.venv/bin/python -m sentinel.evaluate --pending-image
.venv/bin/python -m sentinel.release
