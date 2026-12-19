FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
ARG EXTRAS="--extra vector"
RUN uv sync --frozen --no-dev $EXTRAS && useradd --uid 10001 --create-home sentinel
COPY sentinel sentinel/
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
USER 10001
RUN if [ -n "$EXTRAS" ]; then python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2',revision='c9745ed1d9f207416be6d2e6f8de32d1f16199bf')"; fi
ENV HF_HUB_OFFLINE=1
CMD ["uvicorn","sentinel.api:app","--host","0.0.0.0"]
