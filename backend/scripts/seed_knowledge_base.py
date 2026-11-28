"""Seed the shared (system) knowledge base from knowledge_base/ (curated references + synthetic postmortems).

Idempotent: unchanged files (same content hash) are skipped; changed files are re-created and re-indexed;
system documents whose source file disappeared are removed (``--prune``).

Usage (requires DATABASE_URL and a migrated database):
  uv run python scripts/seed_knowledge_base.py [--path knowledge_base] [--prune] [--force]
  docker compose run --rm api python scripts/seed_knowledge_base.py
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.container import Container  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.models import KnowledgeDocument  # noqa: E402
from app.models.enums import DocumentScope, IndexingStatus  # noqa: E402
from app.rag.documents import SUPPORTED_EXTENSIONS, extension_of  # noqa: E402


async def seed(path: Path, prune: bool, force: bool) -> int:
    settings = get_settings()
    settings.apply_process_environment()
    configure_logging(settings.log_level, "console")
    container = Container(settings, tavily=None)
    files = sorted(p for p in path.rglob("*") if p.is_file() and extension_of(p.name) in SUPPORTED_EXTENSIONS)
    created = skipped = failed = removed = 0
    try:
        async with container.db.session() as session:
            existing = {
                d.original_filename: d
                for d in (await session.scalars(
                    select(KnowledgeDocument).where(KnowledgeDocument.scope == DocumentScope.system.value)
                )).all()
            }
        seen: set[str] = set()
        for file in files:
            rel = file.relative_to(path).as_posix()
            seen.add(rel)
            data = file.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            current = existing.get(rel)
            if current and current.content_hash == digest and current.status == IndexingStatus.indexed.value and not force:
                skipped += 1
                continue
            async with container.db.session() as session:
                if current is not None:
                    await container.retrieval.adelete_document(str(current.id))
                    doc = await session.get(KnowledgeDocument, current.id)
                    if doc is not None:
                        await session.delete(doc)
                        await session.flush()
                doc = await container.knowledge.create_document(
                    session, data=data, filename=rel, ext=extension_of(rel), owner_id=None,
                    scope=DocumentScope.system, title=None, start_job=False,
                )
                doc_id = doc.id
            await container.knowledge.index(doc_id)
            async with container.db.session() as session:
                doc = await session.get(KnowledgeDocument, doc_id)
                status = doc.status if doc else "missing"
                chunks = doc.chunk_count if doc else 0
            if status == IndexingStatus.indexed.value:
                created += 1
                print(f"indexed  {rel}  ({chunks} chunks)")
            else:
                failed += 1
                print(f"FAILED   {rel}: {doc.status_message if doc else ''}")
        if prune:
            for rel, doc in existing.items():
                if rel not in seen:
                    await container.retrieval.adelete_document(str(doc.id))
                    async with container.db.session() as session:
                        row = await session.get(KnowledgeDocument, doc.id)
                        if row is not None:
                            await session.delete(row)
                    removed += 1
                    print(f"removed  {rel}")
            # Vectors whose document row no longer exists (e.g. the database was reset but /data was kept).
            async with container.db.session() as session:
                known = {str(i) for i in (await session.scalars(select(KnowledgeDocument.id))).all()}
            orphans = await asyncio.to_thread(container.retrieval.store.document_ids)
            for doc_id in sorted(orphans - known):
                await container.retrieval.adelete_document(doc_id)
                removed += 1
                print(f"removed  orphaned vectors for document {doc_id}")
        print(f"seed complete: {created} indexed, {skipped} unchanged, {failed} failed, {removed} removed")
        return 1 if failed else 0
    finally:
        await container.shutdown()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", default=str(ROOT / "knowledge_base"))
    parser.add_argument("--prune", action="store_true", help="remove system docs whose file no longer exists")
    parser.add_argument("--force", action="store_true", help="re-index even unchanged files")
    args = parser.parse_args()
    sys.exit(asyncio.run(seed(Path(args.path), args.prune, args.force)))


if __name__ == "__main__":
    main()
