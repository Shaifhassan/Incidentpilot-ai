"""The structured LLM interface agents depend on.

Agents only see :class:`StructuredLLM`, so each agent can be unit-tested with a scripted fake and the
production implementation (OpenRouter via LangChain) lives in ``app.providers.model_manager``.
"""

from __future__ import annotations

import json
import re
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from app.models.enums import AgentName

T = TypeVar("T", bound=BaseModel)


class StructuredLLM(Protocol):
    async def generate(self, agent: AgentName, system: str, user: str, schema: type[T]) -> T:
        """Return an instance of ``schema`` produced by the model configured for ``agent``."""
        ...


class StructuredOutputError(Exception):
    pass


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def extract_json_object(text: str) -> Any:
    """Extract the first JSON object from model text (handles code fences and leading prose)."""
    if not text:
        raise StructuredOutputError("empty model response")
    candidates = [m.group(1) for m in _FENCE.finditer(text)] + [text]
    for candidate in candidates:
        candidate = candidate.strip()
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass
        start = candidate.find("{")
        while start != -1:
            depth = 0
            in_str = False
            esc = False
            for i in range(start, len(candidate)):
                ch = candidate[i]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_str = False
                    continue
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        try:
                            return json.loads(candidate[start : i + 1])
                        except json.JSONDecodeError:
                            break
            start = candidate.find("{", start + 1)
    raise StructuredOutputError("no JSON object found in model response")


def parse_into(schema: type[T], payload: Any) -> T:
    if isinstance(payload, schema):
        return payload
    if isinstance(payload, str):
        payload = extract_json_object(payload)
    try:
        return schema.model_validate(payload)
    except ValidationError as exc:
        raise StructuredOutputError(f"model output failed validation: {exc.error_count()} errors") from exc


def schema_instructions(schema: type[BaseModel]) -> str:
    return (
        "Respond with ONLY one JSON object (no prose, no code fences) that validates against this JSON "
        f"Schema:\n{json.dumps(schema.model_json_schema(), separators=(',', ':'))}"
    )
