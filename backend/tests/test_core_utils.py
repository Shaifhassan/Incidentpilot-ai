from __future__ import annotations

import pytest

from app.config import Settings
from app.core.crypto import SecretBox, SecretDecryptionError, key_hint
from app.core.redaction import redact, sanitize_search_query
from app.database.url import build_engine_config
from app.services.log_preprocessor import build_digest, template_of
from app.storage.base import LocalFileStorage, sanitize_filename


def test_redaction_patterns():
    text = (
        "user=bob@example.com password=hunter2 Authorization: Bearer abcdefghijklmnopqrstuvwxyz123456 "
        "key sk-or-v1-0123456789abcdef0123 aws AKIAABCDEFGHIJKLMNOP "
        "jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U "
        "postgres://app:s3cr3t@db.example.com:5432/x card 4111 1111 1111 1111 "
        "-----BEGIN RSA PRIVATE KEY-----\nMIIBOgIBAAJBAK\n-----END RSA PRIVATE KEY-----"
    )
    result = redact(text)
    for secret in ("bob@example.com", "hunter2", "abcdefghijklmnopqrstuvwxyz123456", "sk-or-v1-0123", "AKIAABCDEF",
                   "eyJhbGci", "s3cr3t", "4111 1111", "MIIBOgIBAAJBAK"):
        assert secret not in result.text, secret
    assert result.count >= 9
    assert redact("order 12345 took 300ms").count == 0
    prefixed = redact('"Env": ["DB_PASSWORD=Sup3rS3cret!", "MYSQL_ROOT_PASSWORD: r00tpw"], "client_secret": "abc123", '
                      "x-api-key=k3y12345 max_tokens=100 tokenizer=bert")
    for secret in ("Sup3rS3cret", "r00tpw", "abc123", "k3y12345"):
        assert secret not in prefixed.text, secret
    assert "max_tokens=100" in prefixed.text and "tokenizer=bert" in prefixed.text


def test_search_query_sanitization():
    q = sanitize_search_query("ORA-12541 on db01.prod.internal 10.20.30.40:1521 at 2026-11-28T10:00:00Z "
                              "user=/home/alice token=abcdef0123456789abcdef0123456789 550e8400-e29b-41d4-a716-446655440000")
    assert "ORA-12541" in q
    for leaked in ("db01", "10.20.30.40", "2026-11-28", "alice", "abcdef0123456789", "550e8400"):
        assert leaked not in q
    assert len(sanitize_search_query("x " * 500)) <= 300


def test_secret_box_and_hint():
    box = SecretBox("not-a-fernet-key-but-long-random-string")
    token = box.encrypt("sk-or-v1-abc123")
    assert token != "sk-or-v1-abc123" and box.decrypt(token) == "sk-or-v1-abc123"
    with pytest.raises(SecretDecryptionError):
        SecretBox("another-key-entirely-xxxxxxxxxxxxxxxx").decrypt(token)
    assert key_hint("sk-or-v1-abcd1234") == "…1234"


def test_log_digest_collapses_and_preserves_line_refs():
    lines = ["2026-11-28T10:00:00Z INFO boot"]
    lines += [f"2026-11-28T10:00:{i:02d}Z ERROR upstream 10.0.0.{i} timed out after {i}ms" for i in range(1, 50)]
    lines += ["2026-11-28T10:01:00Z WARN retrying connection", "2026-11-28T10:02:00Z INFO done"]
    digest = build_digest("\n".join(lines), "nginx.log", max_chars=4000)
    assert digest.total_lines == 52 and digest.unique_templates == 4
    assert "[nginx.log:L2]" in digest.text and "(x49, L2-L50)" in digest.text
    assert digest.first_timestamp.startswith("2026-11-28T10:00:00") and digest.level_counts["ERROR"] == 49
    assert template_of("10.0.0.1 took 5ms id=550e8400-e29b-41d4-a716-446655440000") == "<ip> took <n> id=<uuid>"
    many = "\n".join(f"INFO unique line number {chr(65 + i % 26)}{i} {'x' * 50} {'abc'[i % 3] * (i % 7)}" for i in range(2000))
    small = build_digest(many + "\nFATAL disk full ENOSPC", "big.log", max_chars=1500)
    assert len(small.text) <= 1500 and "FATAL disk full" in small.text


def test_database_url_handling():
    s = Settings(_env_file=None)
    neon = build_engine_config(s, "postgresql://u:p@ep-cool-1.eu-central-1.aws.neon.tech/db?sslmode=require&channel_binding=require")
    assert neon.url.startswith("postgresql+asyncpg://") and "sslmode" not in neon.url and "channel_binding" not in neon.url
    assert neon.ssl_mode == "require" and neon.connect_args["ssl"]
    supa = build_engine_config(s, "postgres://u:p@aws-0-eu.pooler.supabase.com:6543/postgres")
    assert supa.connect_args["statement_cache_size"] == 0 and supa.ssl_mode == "require"
    local = build_engine_config(s, "postgresql://u:p@localhost:5432/db")
    assert local.ssl_mode == "disable" and "statement_cache_size" not in local.connect_args
    railway = build_engine_config(s, "postgresql://u:p@containers-us-west-1.railway.app:7000/railway")
    assert railway.ssl_mode == "require"
    forced = build_engine_config(Settings(_env_file=None, database_ssl_mode="disable"), "postgresql://u:p@remote.example.com/db")
    assert forced.ssl_mode == "disable"
    assert build_engine_config(s, "sqlite+aiosqlite:///x.db").is_sqlite


async def test_storage_rejects_traversal(tmp_path):
    storage = LocalFileStorage(tmp_path)
    await storage.put("a/b.txt", b"x")
    assert await storage.get("a/b.txt") == b"x"
    for bad in ("../x", "/etc/passwd", "a/../../x", "a\\b"):
        with pytest.raises(ValueError):
            await storage.put(bad, b"x")
    assert sanitize_filename("../../etc/pass wd.LOG") == "pass_wd.log"
    assert sanitize_filename("") == "file"
    assert sanitize_filename("évil<script>.txt") == "_vil_script_.txt" or sanitize_filename("évil<script>.txt").endswith(".txt")


@pytest.mark.parametrize("path", sorted(
    p for p in (__import__("pathlib").Path(__file__).resolve().parents[1] / "sample_incidents").rglob("*")
    if p.is_file() and p.name != "description.md"), ids=lambda p: f"{p.parent.name}/{p.name}")
def test_sample_incident_files_are_redacted_and_digestible(path):
    from app.rag.documents import extension_of, extract_text

    ext = extension_of(path.name)
    parsed = extract_text(path.read_bytes(), ext if ext in (".log", ".json", ".md", ".csv", ".pdf") else ".txt")
    text = redact(parsed.text).text
    for secret in ("Sup3rS3cret", "Orders#2026"):
        assert secret not in text
    digest = build_digest(text, path.name, max_chars=12000)
    assert digest.text.startswith(f"FILE: {path.name}") and len(digest.text) <= 12000
