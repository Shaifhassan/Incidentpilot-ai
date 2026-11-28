"""LanceDB chunk store: vector search, native full-text (BM25) search and exact error-code lookup.

Every query is pre-filtered by ownership (``scope = 'system' OR owner_key = '<user uuid>'``) so private
vectors never leak across users. Filter values are validated/escaped before being placed in SQL
predicates.
"""

from __future__ import annotations

import logging
import re
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow as pa

logger = logging.getLogger("incidentpilot.vectorstore")

_FTS_CLEAN = re.compile(r"[^A-Za-z0-9_.\- ]+")
_SAFE_VALUE = re.compile(r"^[A-Za-z0-9 _.+\-/#()]{1,100}$")
_SAFE_CODE = re.compile(r"^[A-Za-z0-9 _.\-]{2,60}$")


def sql_literal(value: str) -> str:
    if not _SAFE_VALUE.match(value):
        raise ValueError("Unsupported characters in filter value")
    return "'" + value.replace("'", "''") + "'"


@dataclass(slots=True)
class SearchFilter:
    user_id: uuid.UUID | None
    include_system: bool = True
    include_private: bool = True
    technology: str | None = None
    category: str | None = None
    document_ids: list[str] | None = None

    def to_sql(self) -> str:
        access: list[str] = []
        if self.include_system:
            access.append("scope = 'system'")
        if self.include_private and self.user_id is not None:
            access.append(f"(scope = 'private' AND owner_key = '{uuid.UUID(str(self.user_id))}')")
        if not access:
            return "false"
        clauses = ["(" + " OR ".join(access) + ")"]
        if self.technology:
            clauses.append(f"lower(technology) = lower({sql_literal(self.technology)})")
        if self.category:
            clauses.append(f"lower(category) = lower({sql_literal(self.category)})")
        if self.document_ids:
            ids = ", ".join(f"'{uuid.UUID(d)}'" for d in self.document_ids)
            clauses.append(f"document_id IN ({ids})")
        return " AND ".join(clauses)


class LanceChunkStore:
    def __init__(self, path: str, dimension: int, table_prefix: str = "kb_chunks") -> None:
        import lancedb

        Path(path).mkdir(parents=True, exist_ok=True)
        self.path = path
        self.dimension = dimension
        self.table_name = f"{table_prefix}_{dimension}"
        self._db = lancedb.connect(path)
        self._lock = threading.RLock()
        self._fts_dirty = True
        self._table = self._open_or_create()

    def _schema(self) -> pa.Schema:
        return pa.schema(
            [
                pa.field("chunk_id", pa.string()),
                pa.field("document_id", pa.string()),
                pa.field("owner_key", pa.string()),
                pa.field("scope", pa.string()),
                pa.field("title", pa.string()),
                pa.field("technology", pa.string()),
                pa.field("category", pa.string()),
                pa.field("source_url", pa.string()),
                pa.field("product_version", pa.string()),
                pa.field("error_codes", pa.string()),
                pa.field("chunk_index", pa.int32()),
                pa.field("text", pa.string()),
                pa.field("vector", pa.list_(pa.float32(), self.dimension)),
            ]
        )

    def _open_or_create(self):
        names = self._db.table_names() if hasattr(self._db, "table_names") else self._db.list_tables()
        if self.table_name in list(names):
            return self._db.open_table(self.table_name)
        return self._db.create_table(self.table_name, schema=self._schema())

    # ------------------------------------------------------------------ writes
    def replace_document(self, document_id: str, rows: list[dict[str, Any]]) -> None:
        doc = str(uuid.UUID(document_id))
        with self._lock:
            self._table.delete(f"document_id = '{doc}'")
            if rows:
                self._table.add(rows)
            self._fts_dirty = True
            self._ensure_fts()

    def delete_document(self, document_id: str) -> None:
        doc = str(uuid.UUID(document_id))
        with self._lock:
            self._table.delete(f"document_id = '{doc}'")
            self._fts_dirty = True

    def _ensure_fts(self) -> None:
        if not self._fts_dirty:
            return
        if self._table.count_rows() == 0:
            return
        self._table.create_fts_index("text", replace=True)
        self._fts_dirty = False

    # ----------------------------------------------------------------- queries
    def vector_search(self, vector: list[float], k: int, where: str) -> list[dict[str, Any]]:
        with self._lock:
            if self._table.count_rows() == 0:
                return []
            return (
                self._table.search(vector, vector_column_name="vector")
                .metric("cosine")
                .where(where, prefilter=True)
                .limit(k)
                .to_list()
            )

    def fts_search(self, query: str, k: int, where: str) -> list[dict[str, Any]]:
        cleaned = _FTS_CLEAN.sub(" ", query).strip()
        if not cleaned:
            return []
        with self._lock:
            if self._table.count_rows() == 0:
                return []
            self._ensure_fts()
            try:
                return self._table.search(cleaned, query_type="fts").where(where, prefilter=True).limit(k).to_list()
            except Exception:  # pragma: no cover - defensive: FTS parser errors on odd input
                logger.warning("fts_search_failed", exc_info=True)
                return []

    def code_search(self, codes: list[str], k: int, where: str) -> list[dict[str, Any]]:
        safe = [c.upper() for c in codes if _SAFE_CODE.match(c)]
        if not safe:
            return []
        likes = " OR ".join(f"error_codes LIKE '%|{c.replace(chr(39), '')}|%'" for c in safe)
        with self._lock:
            if self._table.count_rows() == 0:
                return []
            rows = self._table.search().where(f"({where}) AND ({likes})").limit(max(k * 5, 50)).to_list()
        for row in rows:
            row["_code_hits"] = sum(1 for c in safe if f"|{c}|" in row.get("error_codes", ""))
        rows.sort(key=lambda r: (-r["_code_hits"], r.get("chunk_index", 0)))
        return rows[:k]

    def count(self, where: str | None = None) -> int:
        with self._lock:
            return int(self._table.count_rows(where) if where else self._table.count_rows())

    def get_document_chunks(self, document_id: str, limit: int = 500) -> list[dict[str, Any]]:
        doc = str(uuid.UUID(document_id))
        with self._lock:
            rows = self._table.search().where(f"document_id = '{doc}'").limit(limit).to_list()
        rows.sort(key=lambda r: r.get("chunk_index", 0))
        return rows

    def document_ids(self, where: str | None = None, limit: int = 1_000_000) -> set[str]:
        """Distinct document ids present in the vector table (used to prune orphaned vectors)."""
        with self._lock:
            if self._table.count_rows() == 0:
                return set()
            query = self._table.search().select(["document_id"]).limit(limit)
            if where:
                query = query.where(where)
            return {row["document_id"] for row in query.to_list()}

    def healthcheck(self) -> None:
        with self._lock:
            self._table.count_rows()


def encode_codes(codes: list[str]) -> str:
    """Store codes as ``|CODE1|CODE2|`` so LIKE '%|CODE|%' matches whole codes only."""
    return "|" + "|".join(c.upper() for c in codes) + "|" if codes else ""
