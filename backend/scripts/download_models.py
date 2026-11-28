"""Download and warm the local embedding and rerank models into HF_HOME (CPU only).

Run once per persistent /data volume (or at image build with --build-arg PRELOAD_MODELS=1):
  uv run python scripts/download_models.py
  docker compose run --rm api python scripts/download_models.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.rag.embeddings import SentenceTransformerEmbedder  # noqa: E402
from app.rag.reranker import CrossEncoderReranker  # noqa: E402


def main() -> None:
    settings = get_settings()
    settings.apply_process_environment()
    started = time.perf_counter()
    embedder = SentenceTransformerEmbedder(settings)
    vector = embedder.embed_query("ORA-12541 TNS:no listener")
    print(f"embedding model {settings.embedding_model}: dim={len(vector)}")
    reranker = CrossEncoderReranker(settings)
    score = reranker.score("ORA-12541 no listener", ["ORA-12541: TNS:no listener. The listener is not running."])[0]
    print(f"rerank model {settings.rerank_model}: sample relevance={score:.3f}")
    print(f"models ready in {settings.hf_home} ({time.perf_counter() - started:.1f}s)")


if __name__ == "__main__":
    main()
