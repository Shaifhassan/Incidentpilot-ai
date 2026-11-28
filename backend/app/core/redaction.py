"""Deterministic redaction of credentials and personal data, plus external-query sanitization.

Redaction is applied to attachment text before it reaches any LLM, to event metadata, to logs and
to research queries sent to external search providers. It is pattern based and intentionally
conservative: it prefers over-redacting secrets to leaking them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

REDACTED = "[REDACTED]"

# (name, pattern, replacement). Order matters: specific patterns first.
_SECRET_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "private_key",
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
        "[REDACTED_PRIVATE_KEY]",
    ),
    ("openrouter_key", re.compile(r"\bsk-or-[A-Za-z0-9_\-]{10,}"), "[REDACTED_API_KEY]"),
    ("openai_style_key", re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"), "[REDACTED_API_KEY]"),
    ("tavily_key", re.compile(r"\btvly-[A-Za-z0-9_\-]{10,}"), "[REDACTED_API_KEY]"),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}"), "[REDACTED_TOKEN]"),
    ("slack_token", re.compile(r"\bxox[abposr]-[A-Za-z0-9\-]{10,}"), "[REDACTED_TOKEN]"),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"), "[REDACTED_API_KEY]"),
    (
        "jwt",
        re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"),
        "[REDACTED_JWT]",
    ),
    ("bearer", re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=\-]{12,}"), r"\1 [REDACTED]"),
    (
        "url_credentials",
        re.compile(r"(?i)\b([a-z][a-z0-9+.\-]*://)([^\s:/@]+):([^\s@/]+)@"),
        r"\1\2:[REDACTED]@",
    ),
    (
        "key_value_secret",
        re.compile(
            # Allows prefixed names such as DB_PASSWORD, MYSQL_ROOT_PASSWORD, x-api-key, "client_secret".
            r"(?i)\b([\w.\-]*?(?:password|passwd|pwd|secret|api[_-]?key|apikey|access[_-]?token|auth[_-]?token|"
            r"client[_-]?secret|private[_-]?key|token)[\"']?\s*[:=]\s*)([\"']?)([^\s\"',;&]{3,})"
        ),
        r"\1\2[REDACTED]",
    ),
    ("sshpass", re.compile(r"(?i)\b(sshpass\s+-p)\s*(\S+)"), r"\1 [REDACTED]"),
    ("cli_quoted_password", re.compile(r"(\s-p)(['\"])([^'\"\n]{3,})\2"), r"\1\2[REDACTED]\2"),
    (
        "cli_attached_password",
        re.compile(r"(?i)\b((?:mysql|mysqldump|mysqladmin|mariadb|sshpass)\b[^\n]*?\s-p)([^\s'\"\-][^\s'\"]{2,})"),
        r"\1[REDACTED]",
    ),
    (
        "oracle_connect_password",
        re.compile(r"(?i)\b([a-z0-9_$#]+)/([^\s@/]{3,})@(?=[\w.\-]+(?::\d+)?[/:])"),
        r"\1/[REDACTED]@",
    ),
    ("email", re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    ("credit_card", re.compile(r"\b(?:\d[ -]?){13,16}\b(?=\D|$)"), "[REDACTED_NUMBER]"),
]

_credit_card = _SECRET_PATTERNS[-1][1]


@dataclass(slots=True)
class RedactionResult:
    text: str
    count: int


def _luhn_ok(number: str) -> bool:
    digits = [int(c) for c in number if c.isdigit()]
    if not 13 <= len(digits) <= 16:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def redact(text: str) -> RedactionResult:
    """Redact secrets and personal data. Returns the redacted text and number of replacements."""
    if not text:
        return RedactionResult(text or "", 0)
    count = 0
    for name, pattern, replacement in _SECRET_PATTERNS:
        if name == "credit_card":

            def _cc(match: re.Match[str], replacement: str = replacement) -> str:
                nonlocal count
                if _luhn_ok(match.group(0)):
                    count += 1
                    return replacement
                return match.group(0)

            text = pattern.sub(_cc, text)
            continue
        text, n = pattern.subn(replacement, text)
        count += n
    return RedactionResult(text, count)


def redact_text(text: str) -> str:
    return redact(text).text


# ---------------------------------------------------------------------------
# External research query sanitization
# ---------------------------------------------------------------------------
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b")
_IPV6 = re.compile(r"\b(?:[0-9a-fA-F]{1,4}:){3,7}[0-9a-fA-F]{1,4}\b")
_UUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_LONG_HEX = re.compile(r"\b[0-9a-fA-F]{16,}\b")
_LONG_TOKEN = re.compile(r"\b[A-Za-z0-9_\-+/=]{32,}\b")
_INTERNAL_HOST = re.compile(
    r"\b[a-z0-9\-]+(?:\.[a-z0-9\-]+)*\.(?:internal|local|lan|corp|intra|intranet|private|home|localdomain)\b",
    re.I,
)
_HOME_PATH = re.compile(r"(?:/home/|/Users/|C:\\Users\\)[^\s/\\]+", re.I)
_TIMESTAMP = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:[.,]\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?\b")
_WHITESPACE = re.compile(r"\s+")

MAX_EXTERNAL_QUERY_CHARS = 300


def sanitize_search_query(query: str, max_chars: int = MAX_EXTERNAL_QUERY_CHARS) -> str:
    """Produce a query that is safe to send to an external search provider.

    Removes credentials, emails, IP addresses, UUIDs, long hex tokens, internal hostnames, user home
    paths and timestamps while keeping technology names and error codes.
    """
    text = redact_text(query)
    for pattern in (_TIMESTAMP, _UUID, _IPV6, _IPV4, _LONG_HEX, _LONG_TOKEN, _INTERNAL_HOST, _HOME_PATH):
        text = pattern.sub(" ", text)
    text = re.sub(r"\[REDACTED[A-Z_]*\]", " ", text)
    text = _WHITESPACE.sub(" ", text).strip(" -:;,")
    if len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0]
    return text
