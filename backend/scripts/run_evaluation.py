"""Evaluate retrieval (always) and end-to-end investigations (optional, needs a real OpenRouter key).

Retrieval mode indexes knowledge_base/ into a temporary LanceDB and reports, per case: hit@1/3/5,
reciprocal rank of the first relevant document, and reranker scores of relevant vs irrelevant chunks
(used to tune RAG_MIN_RELEVANCE_SCORE). No numbers are invented: everything printed is measured.

Usage:
  uv run python scripts/run_evaluation.py                       # retrieval, real local models
  uv run python scripts/run_evaluation.py --offline             # retrieval, hash/lexical test backends
  OPENROUTER_API_KEY=sk-or-... uv run python scripts/run_evaluation.py --llm [--model openai/gpt-4o-mini]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import tempfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.core.redaction import redact  # noqa: E402
from app.rag.documents import extension_of, extract_text  # noqa: E402
from app.rag.embeddings import build_embedder  # noqa: E402
from app.rag.ingestion import DocumentMetadata  # noqa: E402
from app.rag.pipeline import RetrievalPipeline  # noqa: E402
from app.rag.reranker import build_reranker  # noqa: E402
from app.rag.store import LanceChunkStore, SearchFilter  # noqa: E402

KB_DIR = ROOT / "knowledge_base"
DATASET = ROOT / "evaluations" / "dataset.json"
RESULTS = ROOT / "evaluations" / "results"


def build_pipeline(settings: Settings) -> tuple[RetrievalPipeline, dict[str, str]]:
    embedder = build_embedder(settings)
    reranker = build_reranker(settings)
    store_dir = tempfile.mkdtemp(prefix="ip-eval-")
    from app.rag.pipeline import embedding_dimension

    pipeline = RetrievalPipeline(settings, LanceChunkStore(store_dir, embedding_dimension(embedder)), embedder, reranker)
    doc_files: dict[str, str] = {}
    for path in sorted(KB_DIR.rglob("*")):
        if not path.is_file() or extension_of(path.name) not in (".md", ".txt", ".json", ".pdf", ".log"):
            continue
        parsed = extract_text(path.read_bytes(), extension_of(path.name))
        meta = parsed.metadata
        doc_id = str(uuid.uuid4())
        rel = path.relative_to(KB_DIR).as_posix()
        doc_files[doc_id] = rel
        pipeline.index_document(redact(parsed.text).text, DocumentMetadata(
            document_id=doc_id, owner_key="system", scope="system", title=str(meta.get("title") or path.stem),
            technology=str(meta.get("technology") or ""), category=str(meta.get("category") or ""),
            source_url=str(meta.get("source_url") or ""),
        ))
    return pipeline, doc_files


def retrieval_eval(settings: Settings) -> dict:
    cases = json.loads(DATASET.read_text())["cases"]
    started = time.perf_counter()
    pipeline, doc_files = build_pipeline(settings)
    index_seconds = time.perf_counter() - started
    rows = []
    relevant_scores: list[float] = []
    irrelevant_scores: list[float] = []
    for case in cases:
        result = pipeline.search(case["retrieval_queries"], SearchFilter(user_id=None), final_k=10, min_score=0.0)
        ranked_files = [doc_files[c.document_id] for c in result.chunks]
        relevant = set(case["relevant_documents"])
        first_rank = next((i + 1 for i, f in enumerate(ranked_files) if f in relevant), None)
        for chunk, f in zip(result.chunks, ranked_files, strict=True):
            (relevant_scores if f in relevant else irrelevant_scores).append(chunk.rerank_score or 0.0)
        rows.append({
            "case": case["id"],
            "relevant": sorted(relevant),
            "top5": ranked_files[:5],
            "top5_scores": [c.rerank_score for c in result.chunks[:5]],
            "hit@1": bool(relevant) and first_rank == 1,
            "hit@3": bool(relevant) and first_rank is not None and first_rank <= 3,
            "hit@5": bool(relevant) and first_rank is not None and first_rank <= 5,
            "reciprocal_rank": (1.0 / first_rank) if first_rank else 0.0,
            "duration_ms": result.stats.duration_ms,
        })
    scored = [r for r in rows if r["relevant"]]
    summary = {
        "cases_with_relevant_docs": len(scored),
        "hit@1": sum(r["hit@1"] for r in scored) / len(scored),
        "hit@3": sum(r["hit@3"] for r in scored) / len(scored),
        "hit@5": sum(r["hit@5"] for r in scored) / len(scored),
        "mrr": statistics.mean(r["reciprocal_rank"] for r in scored),
        "relevant_score_min": min(relevant_scores) if relevant_scores else None,
        "relevant_score_median": statistics.median(relevant_scores) if relevant_scores else None,
        "irrelevant_score_median": statistics.median(irrelevant_scores) if irrelevant_scores else None,
        "irrelevant_score_max": max(irrelevant_scores) if irrelevant_scores else None,
        "index_seconds": round(index_seconds, 2),
    }
    return {"mode": "retrieval", "embedding": pipeline.embedder.name, "reranker": pipeline.reranker.name,
            "summary": summary, "cases": rows}


async def llm_eval(settings: Settings, api_key: str, model: str | None) -> dict:
    from app.graph.state import GraphContext
    from app.graph.workflow import run_investigation_graph
    from app.providers.model_manager import ModelManager
    from app.providers.openrouter import OpenRouterClient
    from app.schemas.report import Evidence
    from app.services.log_preprocessor import build_digest
    from app.tools.tavily import TavilyClient

    cases = json.loads(DATASET.read_text())["cases"]
    pipeline, _ = build_pipeline(settings)
    client = OpenRouterClient(settings)
    manager = ModelManager(settings, client)
    tavily = TavilyClient(settings, os.environ.get("TAVILY_API_KEY"))  # optional, eval only
    rows = []
    for case in cases:
        folder = ROOT / "sample_incidents" / case["id"]
        description = (folder / "description.md").read_text()
        attachments = []
        for i, path in enumerate(sorted(p for p in folder.iterdir() if p.name != "description.md"), start=1):
            text = redact(path.read_text(errors="replace")).text
            attachments.append(Evidence(id=f"A{i}", source_type="attachment", title=path.name,
                                        excerpt=build_digest(text, path.name, settings.attachment_digest_max_chars).text))
        ctx = GraphContext(llm=manager.for_user(api_key, model, {}), settings=settings, retrieval=pipeline,
                           web=tavily if tavily.configured else None, reranker=pipeline.reranker,
                           max_research_retries=settings.max_research_retries, web_enabled=tavily.configured)
        started = time.perf_counter()
        try:
            state = await run_investigation_graph({"investigation_id": case["id"], "message": description,
                                                   "attachments": attachments}, ctx)
        except Exception as exc:  # record failures honestly
            rows.append({"case": case["id"], "error": f"{type(exc).__name__}: {exc}"[:300]})
            continue
        report = state["report"]
        top = report.probable_causes[0] if report.probable_causes else None
        cause_text = f"{top.title} {top.description}".lower() if top else ""
        groups = case["root_cause_keywords"]
        groups_hit = sum(any(term in cause_text for term in group) for group in groups)
        steps_text = " ".join(f"{s.title} {s.description} {s.command or ''}" for s in
                              report.remediation_steps + report.diagnostic_steps).lower()
        rem = case["remediation_keywords"]
        rows.append({
            "case": case["id"],
            "category_expected": case["category"], "category_predicted": report.category,
            "category_match": report.category == case["category"],
            "root_cause_group_coverage": (groups_hit / len(groups)) if groups else None,
            "remediation_keyword_coverage": (sum(k in steps_text for k in rem) / len(rem)) if rem else None,
            "evidence_sufficiency": report.evidence_sufficiency.status,
            "sufficiency_acceptable": report.evidence_sufficiency.status in case["acceptable_sufficiency"],
            "missing_information_present": bool(report.missing_information),
            "iterations": report.iteration_count,
            "top_cause": top.title if top else None,
            "duration_s": round(time.perf_counter() - started, 1),
        })
    await client.aclose()
    await tavily.aclose()
    ok = [r for r in rows if "error" not in r]
    summary = {
        "cases_run": len(rows), "cases_failed": len(rows) - len(ok),
        "category_accuracy": (sum(r["category_match"] for r in ok) / len(ok)) if ok else None,
        "mean_root_cause_coverage": statistics.mean(
            r["root_cause_group_coverage"] for r in ok if r["root_cause_group_coverage"] is not None) if ok else None,
        "mean_remediation_coverage": statistics.mean(
            r["remediation_keyword_coverage"] for r in ok if r["remediation_keyword_coverage"] is not None) if ok else None,
        "sufficiency_acceptable_rate": (sum(r["sufficiency_acceptable"] for r in ok) / len(ok)) if ok else None,
    }
    return {"mode": "end_to_end", "model": model or settings.effective_default_model, "summary": summary, "cases": rows}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="use hash embeddings + lexical reranker")
    parser.add_argument("--llm", action="store_true", help="also run end-to-end investigations (needs OPENROUTER_API_KEY)")
    parser.add_argument("--model", default=None)
    parser.add_argument("--no-save", action="store_true")
    args = parser.parse_args()
    overrides = {"embedding_backend": "hash", "rerank_backend": "lexical"} if args.offline else {}
    settings = Settings(**overrides)
    os.environ.setdefault("HF_HOME", settings.hf_home)
    results = [retrieval_eval(settings)]
    print(json.dumps(results[0]["summary"], indent=2))
    for row in results[0]["cases"]:
        print(f"  {row['case']:<24} hit@1={row['hit@1']!s:<5} hit@3={row['hit@3']!s:<5} rr={row['reciprocal_rank']:.2f} "
              f"top={row['top5'][:2]}")
    if args.llm:
        key = os.environ.get("OPENROUTER_API_KEY")
        if not key:
            sys.exit("--llm requires OPENROUTER_API_KEY in the environment")
        e2e = asyncio.run(llm_eval(settings, key, args.model))
        results.append(e2e)
        print(json.dumps(e2e["summary"], indent=2))
    if not args.no_save:
        RESULTS.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        out = RESULTS / f"{stamp}{'-offline' if args.offline else ''}.json"
        out.write_text(json.dumps(results, indent=2, default=str))
        print(f"saved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
