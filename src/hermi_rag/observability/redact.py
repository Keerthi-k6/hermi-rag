"""Remove secrets from anything that is logged, traced or exported."""

from __future__ import annotations

import re
from typing import Any

MASK = "[REDACTED]"
MAX_TEXT = 2000

_SECRET_KEY = re.compile(
    r"(api[_-]?key|secret|password|passwd|authorization|credential|access[_-]?token)", re.I
)
_SECRET_VALUES = [
    re.compile(r"\b(sk|pk|rk)[-_][A-Za-z0-9_-]{12,}"),
    re.compile(r"\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}", re.I),
    re.compile(r"\b(AKIA|ASIA)[A-Z0-9]{16}\b"),
    re.compile(r"\b(gh[pousr]|github_pat|glpat|hf|xox[a-z])[-_][A-Za-z0-9_-]{10,}"),
    re.compile(r"\bAIza[A-Za-z0-9_-]{20,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
    re.compile(r"(?<=://)[^/\s:@]*:[^/\s@]+(?=@)"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S),
]
# Names may be prefixed (OPENAI_API_KEY) or quoted, as in JSON. Quoted values may hold spaces.
_ASSIGNMENT = re.compile(
    r"(api[_-]?key|access[_-]?key|secret|password|passwd|token)([\"']?\s*[=:]\s*)"
    r"(\"[^\"]*\"|'[^']*'|[^\s,;}]+)",
    re.I,
)


def redact(value: Any) -> Any:
    if isinstance(value, str):
        for pattern in _SECRET_VALUES:
            value = pattern.sub(MASK, value)
        value = _ASSIGNMENT.sub(rf"\1\2{MASK}", value)
        return value if len(value) <= MAX_TEXT else value[:MAX_TEXT] + "..."
    if isinstance(value, dict):
        return {k: MASK if _SECRET_KEY.search(str(k)) else redact(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [redact(v) for v in value]
    return value
