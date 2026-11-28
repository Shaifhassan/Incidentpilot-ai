"""File type validation and text extraction shared by attachments and knowledge-base ingestion."""

from __future__ import annotations

import io
import json
import re
from dataclasses import dataclass, field
from typing import Any

SUPPORTED_EXTENSIONS: dict[str, str] = {
    ".log": "text/plain",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".json": "application/json",
    ".csv": "text/csv",
    ".pdf": "application/pdf",
}

ACCEPTED_CLIENT_MIME_TYPES = {
    "text/plain", "text/markdown", "text/x-markdown", "application/json", "text/csv", "application/csv",
    "application/pdf", "application/octet-stream", "text/x-log", "application/vnd.ms-excel", "",
}


class DocumentParseError(Exception):
    pass


@dataclass(slots=True)
class ParsedDocument:
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)
    page_count: int | None = None


def extension_of(filename: str) -> str:
    dot = filename.rfind(".")
    return filename[dot:].lower() if dot != -1 else ""


def decode_text(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError as exc:
            raise DocumentParseError("Invalid UTF-16 text") from exc
    if data.count(b"\x00") > max(8, len(data) // 1000):
        raise DocumentParseError("File appears to be binary, not text")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def validate_content(data: bytes, ext: str) -> None:
    if ext not in SUPPORTED_EXTENSIONS:
        raise DocumentParseError(f"Unsupported file type '{ext or 'none'}'")
    if not data:
        raise DocumentParseError("File is empty")
    if ext == ".pdf":
        if not data.lstrip()[:5] == b"%PDF-":
            raise DocumentParseError("File content is not a PDF")
    else:
        decode_text(data[:65536])


_FRONT_MATTER = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)


def parse_front_matter(text: str) -> tuple[dict[str, Any], str]:
    """Minimal YAML-like front matter parser (``key: value`` and ``key: [a, b]``)."""
    match = _FRONT_MATTER.match(text)
    if not match:
        return {}, text
    meta: dict[str, Any] = {}
    for line in match.group(1).splitlines():
        if ":" not in line or line.strip().startswith("#"):
            continue
        key, value = line.split(":", 1)
        value = value.strip().strip('"').strip("'")
        if value.startswith("[") and value.endswith("]"):
            meta[key.strip()] = [v.strip().strip('"').strip("'") for v in value[1:-1].split(",") if v.strip()]
        else:
            meta[key.strip()] = value
    return meta, text[match.end():]


def _pdf_text(data: bytes) -> ParsedDocument:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise DocumentParseError("Encrypted PDFs are not supported")
        pages = []
        for number, page in enumerate(reader.pages, start=1):
            pages.append(f"[page {number}]\n{(page.extract_text() or '').strip()}")
    except DocumentParseError:
        raise
    except Exception as exc:  # pypdf raises many error types for malformed files
        raise DocumentParseError("PDF could not be parsed") from exc
    text = "\n\n".join(pages)
    if not text.replace("[page", "").strip():
        raise DocumentParseError("PDF contains no extractable text (scanned PDFs are not supported)")
    return ParsedDocument(text=text, page_count=len(pages))


def json_to_text(obj: Any) -> ParsedDocument:
    """Convert JSON into indexable text.

    Supports a "references" format - an object or list of objects with ``content``/``text`` and
    optional ``title``, ``url``/``source_url``, ``technology``, ``category`` - and falls back to
    pretty-printed JSON for anything else (e.g. structured logs).
    """
    items = obj if isinstance(obj, list) else (obj.get("references") if isinstance(obj, dict) else None)
    if isinstance(obj, dict) and items is None and any(k in obj for k in ("content", "text")):
        items = [obj]
    if isinstance(items, list) and items and all(isinstance(i, dict) and ("content" in i or "text" in i) for i in items):
        parts = []
        meta: dict[str, Any] = {}
        for item in items:
            title = item.get("title") or ""
            url = item.get("url") or item.get("source_url") or ""
            body = str(item.get("content") or item.get("text") or "")
            header = "\n".join(x for x in (f"# {title}" if title else "", f"Source: {url}" if url else "") if x)
            parts.append(f"{header}\n{body}".strip())
            for key in ("technology", "category", "product_version"):
                if item.get(key) and key not in meta:
                    meta[key] = item[key]
            if url and "source_url" not in meta and len(items) == 1:
                meta["source_url"] = url
            if title and "title" not in meta and len(items) == 1:
                meta["title"] = title
        return ParsedDocument(text="\n\n".join(parts), metadata=meta)
    return ParsedDocument(text=json.dumps(obj, indent=2, ensure_ascii=False))


def extract_text(data: bytes, ext: str) -> ParsedDocument:
    validate_content(data, ext)
    if ext == ".pdf":
        return _pdf_text(data)
    text = decode_text(data)
    if ext == ".json":
        try:
            return json_to_text(json.loads(text))
        except json.JSONDecodeError:
            # JSON-lines logs are common; keep them as text.
            return ParsedDocument(text=text)
    if ext == ".md":
        meta, body = parse_front_matter(text)
        return ParsedDocument(text=body, metadata=meta)
    return ParsedDocument(text=text)
