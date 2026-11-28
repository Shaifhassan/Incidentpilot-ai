from __future__ import annotations

import uuid

import pytest

from app.config import Settings
from app.rag.deduplication import deduplicate, jaccard, shingles
from app.rag.documents import DocumentParseError, extract_text, json_to_text, parse_front_matter
from app.rag.embeddings import HashingEmbedder
from app.rag.error_codes import extract_error_codes
from app.rag.fusion import reciprocal_rank_fusion
from app.rag.ingestion import DocumentMetadata, chunk_text
from app.rag.pipeline import LanceHybridRetriever, RetrievalPipeline
from app.rag.reranker import LexicalReranker
from app.rag.store import LanceChunkStore, SearchFilter, sql_literal
from tests.conftest import auth, wait_document


def test_error_code_extraction():
    text = ('ORA-12541: TNS:no listener; tns-12560; 10.0.0.1 - "GET / HTTP/1.1" 502 157; upstream timed out; '
            "write failed: No space left on device (ENOSPC); container exited with code 137 OOMKilled; "
            "java.lang.OutOfMemoryError: Java heap space; SQLSTATE[08006]; 504 Gateway Time-out")
    codes = extract_error_codes(text)
    for expected in ["ORA-12541", "TNS-12560", "HTTP 502", "HTTP 504", "ENOSPC", "OOMKilled", "exit code 137",
                     "java.lang.OutOfMemoryError", "SQLSTATE 08006", "upstream timed out", "no space left on device"]:
        assert expected in codes, expected
    assert extract_error_codes("all good") == []


def test_chunking_respects_size_and_overlap():
    emb = HashingEmbedder()
    text = " ".join(f"Sentence {i} about the Oracle listener and ORA-12541 handling." for i in range(400))
    meta = DocumentMetadata(str(uuid.uuid4()), "system", "system", "t")
    chunks = chunk_text(text, meta, chunk_size=128, chunk_overlap=16, tokenizer=emb.tokenize)
    assert len(chunks) > 10
    assert all(len(emb.tokenize(c.text)) <= 128 for c in chunks)
    first_tail = set(emb.tokenize(chunks[0].text)[-10:])
    assert first_tail & set(emb.tokenize(chunks[1].text)[:30])  # overlap present
    assert chunks[0].chunk_id == f"{meta.document_id}:0" and "ORA-12541" in chunks[0].error_codes


def test_document_parsing():
    meta, body = parse_front_matter("---\ntitle: Nginx 502\ntechnology: nginx\ntags: [a, b]\n---\n# Body\ntext")
    assert meta == {"title": "Nginx 502", "technology": "nginx", "tags": ["a", "b"]} and body.startswith("# Body")
    refs = json_to_text([{"title": "Doc A", "url": "https://x.example/a", "content": "alpha", "technology": "docker"},
                         {"title": "Doc B", "content": "beta"}])
    assert "# Doc A" in refs.text and "Source: https://x.example/a" in refs.text and refs.metadata["technology"] == "docker"
    assert '"level"' in extract_text(b'{"level": "error"}', ".json").text
    assert extract_text(b'{"a":1}\n{"b":2}\n', ".json").text.startswith('{"a"')  # JSON lines kept as text
    with pytest.raises(DocumentParseError):
        extract_text(b"hello", ".exe")
    with pytest.raises(DocumentParseError):
        extract_text(b"", ".txt")


def test_rrf_and_dedup():
    scores = reciprocal_rank_fusion([["a", "b", "c"], ["c", "a"]], k=60)
    assert max(scores, key=scores.get) == "a" and scores["c"] > scores["b"]
    a = "The listener process is not running on the database host so connections fail with ORA-12541"
    b = "The listener process is not running on the database host so connections fail with ORA-12541 today"
    assert jaccard(shingles(a), shingles(b)) > 0.8
    items = [("1", a), ("2", b), ("1", "dup key"), ("3", "completely different text about nginx 502 errors")]
    kept, removed = deduplicate(items, key=lambda x: x[0], text=lambda x: x[1], threshold=0.8)
    assert [k for k, _ in kept] == ["1", "3"] and removed == 2


def test_filter_sql_is_safe():
    uid = uuid.uuid4()
    sql = SearchFilter(user_id=uid, technology="oracle").to_sql()
    assert f"owner_key = '{uid}'" in sql and "scope = 'system'" in sql
    with pytest.raises(ValueError):
        sql_literal("x' OR '1'='1")
    assert SearchFilter(user_id=None, include_system=False).to_sql() == "false"


@pytest.fixture
def pipeline(tmp_path):
    settings = Settings(_env_file=None, embedding_backend="hash", rerank_backend="lexical", rag_min_relevance_score=0.0,
                        lancedb_path=str(tmp_path / "ldb"))
    emb = HashingEmbedder()
    return RetrievalPipeline(settings, LanceChunkStore(str(tmp_path / "ldb"), emb.dimension), emb, LexicalReranker())


def _index(p, title, text, owner="system", scope="system", tech=""):
    doc = str(uuid.uuid4())
    p.index_document(text, DocumentMetadata(doc, owner, scope, title, tech))
    return doc


def test_hybrid_search_keyword_vector_codes_and_isolation(pipeline):
    alice, bob = uuid.uuid4(), uuid.uuid4()
    oracle = _index(pipeline, "Oracle listener", "ORA-12541 TNS:no listener means the listener is down. Run lsnrctl start.",
                    tech="oracle")
    _index(pipeline, "Nginx gateway", "502 Bad Gateway: nginx could not reach upstream; check proxy_pass.", tech="nginx")
    secret = _index(pipeline, "Bob runbook", "Bob private ORA-12541 notes", owner=str(bob), scope="private")

    result = pipeline.search(["ORA-12541"], SearchFilter(user_id=alice))
    assert result.chunks[0].document_id == oracle
    assert set(result.chunks[0].matched_by) >= {"keyword", "error_code"}
    assert all(c.document_id != secret for c in result.chunks)  # vector isolation
    assert result.stats.code_hits >= 1 and result.stats.keyword_hits >= 1

    bob_result = pipeline.search(["ORA-12541"], SearchFilter(user_id=bob))
    assert secret in [c.document_id for c in bob_result.chunks]
    only_private = pipeline.search(["ORA-12541"], SearchFilter(user_id=bob, include_system=False))
    assert {c.document_id for c in only_private.chunks} == {secret}

    vector = pipeline.search(["nginx upstream proxy gateway"], SearchFilter(user_id=alice))
    assert vector.chunks[0].title == "Nginx gateway" and "vector" in vector.chunks[0].matched_by

    tech = pipeline.search(["listener"], SearchFilter(user_id=alice, technology="nginx"))
    assert all(c.technology == "nginx" for c in tech.chunks)

    strict = pipeline.search(["kubernetes etcd quorum"], SearchFilter(user_id=alice), min_score=0.9)
    assert strict.chunks == [] and strict.stats.below_threshold >= 1

    nodes = LanceHybridRetriever(pipeline, alice).retrieve("ORA-12541")
    assert nodes and nodes[0].node.metadata["document_id"] == oracle

    pipeline.store.delete_document(oracle)
    assert all(c.document_id != oracle for c in pipeline.search(["ORA-12541"], SearchFilter(user_id=alice)).chunks)


async def test_kb_routes_lifecycle(client):
    md = b"---\ntitle: Disk full runbook\ntechnology: linux\ncategory: disk_capacity\n---\n" + (
        b"When writes fail with ENOSPC (No space left on device), check df -h and df -i for inode exhaustion. "
        b"Clean /var/log and rotated journals. ") * 20
    files = {"file": ("disk.md", md, "text/markdown")}
    resp = await client.post("/api/v1/knowledge-base/documents", files=files,
                             data={"source_url": "https://docs.example.com/disk"}, headers=auth())
    assert resp.status_code == 202, resp.text
    doc = resp.json()
    assert doc["scope"] == "private" and doc["status"] in ("pending", "indexing", "indexed")
    done = await wait_document(client, doc["id"])
    assert done["status"] == "indexed" and done["chunk_count"] >= 1
    assert done["title"] == "Disk full runbook"  # front matter replaces the filename-derived default title
    assert done["technology"] == "linux" and "ENOSPC" in done["error_codes"]
    assert done["chunks"] and done["chunks"][0]["chunk_index"] == 0

    search = await client.post("/api/v1/knowledge-base/search", json={"query": "ENOSPC no space left"},
                               headers=auth())
    hits = search.json()["hits"]
    assert hits and hits[0]["document_id"] == doc["id"] and hits[0]["rerank_score"] is not None
    assert search.json()["stats"]["returned"] == len(hits)

    other = await client.post("/api/v1/knowledge-base/search", json={"query": "ENOSPC no space left"},
                              headers=auth("user-b"))
    assert other.json()["hits"] == []  # private to user-a
    assert (await client.get(f"/api/v1/knowledge-base/documents/{doc['id']}", headers=auth("user-b"))).status_code == 404

    listing = (await client.get("/api/v1/knowledge-base/documents", params={"scope": "private"}, headers=auth())).json()
    assert listing["total"] == 1
    stats = (await client.get("/api/v1/knowledge-base/stats", headers=auth())).json()
    assert stats["documents_total"] == 1 and stats["chunks_accessible"] == done["chunk_count"]

    reindex = await client.post(f"/api/v1/knowledge-base/documents/{doc['id']}/reindex", headers=auth())
    assert reindex.status_code == 202
    assert (await wait_document(client, doc["id"]))["status"] == "indexed"

    assert (await client.delete(f"/api/v1/knowledge-base/documents/{doc['id']}", headers=auth())).status_code == 204
    after = await client.post("/api/v1/knowledge-base/search", json={"query": "ENOSPC"}, headers=auth())
    assert after.json()["hits"] == []


async def test_system_documents_are_shared_and_read_only(client, container):
    async with container.db.session() as session:
        from app.models.enums import DocumentScope

        doc = await container.knowledge.create_document(
            session, data=b"ORA-12514 listener does not know of service", filename="ora.txt", ext=".txt",
            owner_id=None, scope=DocumentScope.system, title="Oracle ORA-12514", technology="oracle",
            start_job=False)
        doc_id = doc.id
    await container.knowledge.index(doc_id)
    for sub in ("user-a", "user-b"):
        hits = (await client.post("/api/v1/knowledge-base/search", json={"query": "ORA-12514"}, headers=auth(sub))).json()
        assert hits["hits"][0]["scope"] == "system"
    assert (await client.delete(f"/api/v1/knowledge-base/documents/{doc_id}", headers=auth())).status_code == 403
    assert (await client.post(f"/api/v1/knowledge-base/documents/{doc_id}/reindex", headers=auth())).status_code == 403


async def test_kb_upload_rejects_bad_files(client):
    resp = await client.post("/api/v1/knowledge-base/documents", files={"file": ("x.docx", b"PK..", "application/zip")},
                             headers=auth())
    assert resp.status_code == 415
    resp = await client.post("/api/v1/knowledge-base/documents", files={"file": ("x.txt", b"hello", "text/plain")},
                             data={"source_url": "javascript:alert(1)"}, headers=auth())
    assert resp.status_code == 422
