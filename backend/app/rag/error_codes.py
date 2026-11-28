"""Deterministic extraction of exact error identifiers (used for keyword search and analysis)."""

from __future__ import annotations

import re

_ERRNO = (
    "ENOSPC|ECONNREFUSED|ECONNRESET|ETIMEDOUT|EACCES|EPERM|ENOENT|EMFILE|ENFILE|ENOMEM|EADDRINUSE|"
    "EHOSTUNREACH|ENETUNREACH|EPIPE|EDQUOT|EROFS|EAGAIN|EIO|ENOTCONN|ECONNABORTED"
)
_K8S = "CrashLoopBackOff|ImagePullBackOff|ErrImagePull|OOMKilled|Evicted|CreateContainerConfigError"

_PATTERNS: list[tuple[re.Pattern[str], str | None]] = [
    (re.compile(r"\b(ORA|TNS|PLS|SP2|IMP|EXP|RMAN|ORA_)-?(\d{4,5})\b", re.I), "prefixed"),
    (re.compile(r"\bSQLSTATE\[?\s*([0-9A-Z]{5})\]?", re.I), "sqlstate"),
    (re.compile(r"\bERROR\s+(\d{4})\s+\((?:\w{5})\)"), "mysql"),
    (re.compile(r"\bHTTP/\d(?:\.\d)?\"?\s+([45]\d\d)\b"), "http"),
    (re.compile(r"\b(?:status(?:[ _]?code)?|HTTP)\s*[=:]?\s*([45]\d\d)\b", re.I), "http"),
    (re.compile(r"\b([45]\d\d)\s+(?:Bad Gateway|Gateway Time-?out|Service Unavailable|Internal Server Error|"
                r"Not Found|Forbidden|Unauthorized|Too Many Requests|Request Timeout)\b", re.I), "http"),
    (re.compile(rf"\b({_ERRNO})\b"), None),
    (re.compile(rf"\b({_K8S})\b"), None),
    (re.compile(r"\bexit(?:ed)?(?: with)?(?: code| status)?\s*[=:]?\s*(1[2-4]\d|255)\b", re.I), "exit"),
    (re.compile(r"\b(Out of memory: Kill(?:ed)? process|oom-kill(?:er)?|invoked oom-killer)", re.I), "oom"),
    (re.compile(r"\b((?:[a-z][a-z0-9_]*\.)+[A-Z][A-Za-z0-9]*(?:Exception|Error))\b"), None),
    (re.compile(r"\b(No space left on device|Too many open files|Connection refused|upstream timed out|"
                r"no live upstreams|too many clients|Cannot allocate memory)\b", re.I), "phrase"),
]


def extract_error_codes(text: str, limit: int = 30) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    if not text:
        return found
    for pattern, kind in _PATTERNS:
        for match in pattern.finditer(text):
            if kind == "prefixed":
                code = f"{match.group(1).upper().rstrip('_')}-{match.group(2)}"
            elif kind == "sqlstate":
                code = f"SQLSTATE {match.group(1).upper()}"
            elif kind == "mysql":
                code = f"MySQL {match.group(1)}"
            elif kind == "http":
                code = f"HTTP {match.group(1)}"
            elif kind == "exit":
                code = f"exit code {match.group(1)}"
            elif kind == "oom":
                code = "OOM-killer"
            elif kind == "phrase":
                code = match.group(1).lower()
            else:
                code = match.group(1)
            key = code.upper()
            if key not in seen:
                seen.add(key)
                found.append(code)
                if len(found) >= limit:
                    return found
    return found
