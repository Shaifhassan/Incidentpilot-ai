"""Deterministic log/attachment preprocessing.

Turns potentially huge, repetitive logs into a bounded digest that preserves filenames, original line
numbers and timestamps, collapses repeated lines into templates with counts, and prioritises error
lines. Input text is expected to be redacted already.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from app.rag.error_codes import extract_error_codes

_TS_PATTERNS = [
    re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?"),
    re.compile(r"\d{2}/[A-Z][a-z]{2}/\d{4}:\d{2}:\d{2}:\d{2}(?: [+-]\d{4})?"),
    re.compile(r"[A-Z][a-z]{2} +\d{1,2} \d{2}:\d{2}:\d{2}"),
    re.compile(r"\[\s*\d+\.\d+\]"),  # dmesg uptime
]
_VARIABLE = [
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<uuid>"),
    (re.compile(r"\b0x[0-9a-f]+\b", re.I), "<hex>"),
    (re.compile(r"\b[0-9a-f]{12,}\b", re.I), "<hex>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "<ip>"),
    (re.compile(r"\b\d+(?:\.\d+)?(?:ms|s|kb|mb|gb|b)?\b", re.I), "<n>"),
]
_HIGH = re.compile(
    r"\b(fatal|critical|crit|emerg|alert|panic|error|err|exception|traceback|failed|failure|refused|"
    r"timed? ?out|timeout|killed|oom|out of memory|denied|unreachable|no space|segfault|abort|crash)\b", re.I
)
_MEDIUM = re.compile(r"\b(warn|warning|retry|retrying|degraded|slow|high|exceeded|throttl\w*|backoff)\b", re.I)
_LEVEL = re.compile(r"\b(FATAL|CRITICAL|ERROR|WARN(?:ING)?|INFO|DEBUG|TRACE)\b")


def _timestamp(line: str) -> str | None:
    for pattern in _TS_PATTERNS:
        m = pattern.search(line)
        if m:
            return m.group(0)
    return None


def template_of(line: str) -> str:
    t = line
    for pattern in _TS_PATTERNS:
        t = pattern.sub("<ts>", t)
    for pattern, repl in _VARIABLE:
        t = pattern.sub(repl, t)
    return re.sub(r"\s+", " ", t).strip()


@dataclass(slots=True)
class _Group:
    template: str
    first_line_no: int
    last_line_no: int
    first_text: str
    count: int = 0
    priority: int = 0


@dataclass(slots=True)
class LogDigest:
    filename: str
    total_lines: int
    unique_templates: int
    first_timestamp: str | None
    last_timestamp: str | None
    level_counts: dict[str, int]
    error_codes: list[str]
    text: str
    truncated: bool
    selected_lines: int = 0
    notes: list[str] = field(default_factory=list)

    def summary_metadata(self) -> dict[str, object]:
        return {
            "filename": self.filename,
            "total_lines": self.total_lines,
            "unique_templates": self.unique_templates,
            "first_timestamp": self.first_timestamp,
            "last_timestamp": self.last_timestamp,
            "level_counts": self.level_counts,
            "error_codes": self.error_codes[:15],
            "truncated": self.truncated,
        }


def build_digest(text: str, filename: str, max_chars: int = 12000, max_line_chars: int = 400) -> LogDigest:
    lines = text.replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    groups: dict[str, _Group] = {}
    level_counts: Counter[str] = Counter()
    first_ts = last_ts = None
    for number, raw in enumerate(lines, start=1):
        line = raw.rstrip()
        if not line.strip():
            continue
        ts = _timestamp(line)
        if ts:
            first_ts = first_ts or ts
            last_ts = ts
        level = _LEVEL.search(line)
        if level:
            level_counts[level.group(1).upper().replace("WARNING", "WARN")] += 1
        tpl = template_of(line)
        group = groups.get(tpl)
        if group is None:
            priority = 2 if _HIGH.search(line) else 1 if _MEDIUM.search(line) else 0
            group = _Group(tpl, number, number, line[:max_line_chars], priority=priority)
            groups[tpl] = group
        group.count += 1
        group.last_line_no = number

    error_codes = extract_error_codes(text[:500_000])
    header = [
        f"FILE: {filename}",
        f"lines={len(lines)} unique_patterns={len(groups)}"
        + (f" time_range={first_ts} .. {last_ts}" if first_ts else ""),
    ]
    if level_counts:
        header.append("levels: " + ", ".join(f"{k}={v}" for k, v in sorted(level_counts.items())))
    if error_codes:
        header.append("error_codes: " + ", ".join(error_codes[:20]))
    header.append("--- selected lines (original line numbers; repeated patterns collapsed) ---")

    ordered = sorted(groups.values(), key=lambda g: g.first_line_no)
    # Selection: all high-priority patterns, then medium, then the first/last ordinary lines for context.
    budget = max_chars - sum(len(h) + 1 for h in header) - 200
    chosen: set[int] = set()
    used = 0
    def _try(group: _Group) -> bool:
        nonlocal used
        rendered = _render(group, filename)
        if used + len(rendered) + 1 > budget:
            return False
        chosen.add(id(group))
        used += len(rendered) + 1
        return True

    for prio in (2, 1):
        for group in ordered:
            if group.priority == prio and id(group) not in chosen:
                _try(group)
    context = [g for g in ordered if g.priority == 0]
    for group in context[:15] + context[-15:]:
        if id(group) not in chosen:
            _try(group)

    selected = [g for g in ordered if id(g) in chosen]
    body = [_render(g, filename) for g in selected]
    truncated = len(selected) < len(groups)
    notes = []
    if truncated:
        notes.append(f"{len(groups) - len(selected)} lower-priority patterns omitted to fit the digest budget")
    digest_text = "\n".join(header + body + ([f"[note] {n}" for n in notes]))
    return LogDigest(
        filename=filename,
        total_lines=len(lines),
        unique_templates=len(groups),
        first_timestamp=first_ts,
        last_timestamp=last_ts,
        level_counts=dict(level_counts),
        error_codes=error_codes,
        text=digest_text[:max_chars],
        truncated=truncated,
        selected_lines=len(selected),
        notes=notes,
    )


def _render(group: _Group, filename: str) -> str:
    ref = f"{filename}:L{group.first_line_no}"
    if group.count > 1:
        return f"[{ref}] {group.first_text}  (x{group.count}, L{group.first_line_no}-L{group.last_line_no})"
    return f"[{ref}] {group.first_text}"
