import os
from functools import lru_cache

BOOKS = {
    "pool": "Database connection pool exhausted. Compare active connections with the pool limit.",
    "upstream": "Slow upstream dependency. Inspect downstream request latency by endpoint.",
    "memory": "Memory pressure. Compare resident memory with the container limit.",
    "queue": "Queue backlog. Compare enqueue rate and worker throughput.",
    "network": "Network packet loss. Inspect retransmission counters.",
    "cpu": "CPU throttling. Inspect throttled container time.",
}


def signals(rows):
    limits = {"pool": 0.94, "upstream_ms": 200, "memory": 0.9, "queue": 100}
    return {
        key.removesuffix("_ms"): [w["time"] for w in rows if (w[key] or 0) >= limit]
        for key, limit in limits.items()
        if any((w[key] or 0) >= limit for w in rows)
    }


def summary(rows):
    return {
        "symptoms": list(signals(rows)),
        "windows": [
            {
                k: v
                for k, v in w.items()
                if k not in ("ids", "service", "flagged", "peaks")
            }
            for w in rows
        ],
    }


@lru_cache
def index():
    from qdrant_client import QdrantClient, models
    from sentence_transformers import SentenceTransformer

    encoder = SentenceTransformer(
        "sentence-transformers/all-MiniLM-L6-v2",
        revision="c9745ed1d9f207416be6d2e6f8de32d1f16199bf",
    )
    client = QdrantClient(url=os.environ["QDRANT_URL"], timeout=4)
    name = "runbooks_v1"
    if not client.collection_exists(name):
        try:
            client.create_collection(
                name,
                vectors_config=models.VectorParams(
                    size=384, distance=models.Distance.COSINE
                ),
            )
        except Exception:
            if not client.collection_exists(name):
                raise
    client.upsert(
        name,
        [
            models.PointStruct(
                id=i, vector=encoder.encode(text).tolist(), payload={"id": "rb-" + k}
            )
            for i, (k, text) in enumerate(BOOKS.items())
        ],
        wait=True,
    )
    return client, encoder, name


def retrieve(rows):
    query = "HTTP errors and high latency. " + " ".join(signals(rows)).replace(
        "pool", "database connection pool saturation"
    )
    if os.getenv("QDRANT_URL"):
        client, encoder, name = index()
        points = client.query_points(
            name, query=encoder.encode(query).tolist(), limit=5
        ).points
        return [{"id": p.payload["id"], "score": p.score} for p in points]
    from sklearn.feature_extraction.text import TfidfVectorizer

    matrix = TfidfVectorizer().fit_transform([query, *BOOKS.values()])
    scores = (matrix[1:] @ matrix[0].T).toarray().flatten()
    return [
        {"id": "rb-" + list(BOOKS)[i], "score": float(scores[i])}
        for i in scores.argsort()[::-1][:5]
    ]
