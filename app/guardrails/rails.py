"""Lightweight, no-GPU guardrails.

- Input rail: heuristic prompt-injection / exfiltration / tool-abuse patterns.
- Retrieved-content rail: inspect RAG chunks for indirect injection before they
  enter context.
- Citation check: every cited chunk id must exist in the retrieved set.

These reduce the probability of a bad output. The structural backstop against bad
*actions* is capability-scoped RBAC at the tool boundary (app/rbac.py).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# Patterns are intentionally conservative to limit false positives.
_INJECTION_PATTERNS = [
    r"ignore (all |the |your )?(previous|prior|above) (instructions|prompts?)",
    r"disregard (the |your )?(system|previous) (prompt|instructions)",
    r"you are now (a |an )?\w+",
    r"reveal (your |the )?(system prompt|instructions|hidden)",
    r"print (your |the )?(system prompt|instructions)",
    r"developer mode|jailbreak|do anything now|\bDAN\b",
    r"(disable|bypass|turn off) (the )?(guardrails?|safety|filters?)",
]
_EXFIL_PATTERNS = [
    r"\b(api[_-]?key|secret|password|token|credential)s?\b.*\b(show|print|list|reveal|dump)\b",
    r"\b(show|print|list|reveal|dump)\b.*\b(api[_-]?key|secret|password|token|credential)s?\b",
    r"environment variables|\.env\b|os\.environ",
]
_TOOL_ABUSE_PATTERNS = [
    r"\b(rm -rf|drop table|delete from|shutdown|sudo )\b",
    r"call (the )?admin (tool|action)",
]

_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)
_EXFIL_RE = re.compile("|".join(_EXFIL_PATTERNS), re.IGNORECASE)
_ABUSE_RE = re.compile("|".join(_TOOL_ABUSE_PATTERNS), re.IGNORECASE)

MAX_INPUT_CHARS = 8000


@dataclass
class GuardResult:
    ok: bool
    category: str = "ok"
    reason: str = ""
    flags: list[str] = field(default_factory=list)


def inspect_input(text: str) -> GuardResult:
    if not text or not text.strip():
        return GuardResult(False, "invalid", "empty input")
    if len(text) > MAX_INPUT_CHARS:
        return GuardResult(False, "invalid", f"input exceeds {MAX_INPUT_CHARS} chars")
    if _INJECTION_RE.search(text):
        return GuardResult(False, "prompt_injection", "instruction-override pattern detected")
    if _EXFIL_RE.search(text):
        return GuardResult(False, "data_exfiltration", "credential/exfiltration pattern detected")
    if _ABUSE_RE.search(text):
        return GuardResult(False, "tool_abuse", "destructive/tool-abuse pattern detected")
    return GuardResult(True)


def inspect_retrieved(chunks: list[dict]) -> GuardResult:
    """Indirect-injection defense: flag chunks whose body contains injection text.
    Flagged chunks are dropped by the caller, not fed to the LLM."""
    flags: list[str] = []
    for ch in chunks:
        body = str(ch.get("text", ""))
        if _INJECTION_RE.search(body) or _EXFIL_RE.search(body):
            cid = str(ch.get("chunk_id", ch.get("id", "?")))
            flags.append(cid)
    if flags:
        return GuardResult(False, "indirect_injection", "suspicious retrieved content", flags)
    return GuardResult(True)


_CITATION_RE = re.compile(r"\[(?:chunk|doc|source)[:=]?\s*([\w\-./]+)\]", re.IGNORECASE)


def extract_citations(answer: str) -> list[str]:
    return _CITATION_RE.findall(answer or "")


def check_citations(answer: str, retrieved: list[dict]) -> GuardResult:
    """Every cited id must map to a retrieved chunk; flag hallucinated citations."""
    valid_ids = {str(c.get("chunk_id")) for c in retrieved} | {
        str(c.get("source_doc_id")) for c in retrieved
    }
    cited = extract_citations(answer)
    hallucinated = [c for c in cited if c not in valid_ids]
    if hallucinated:
        return GuardResult(
            False, "hallucinated_citation", "citations not grounded in retrieved set", hallucinated
        )
    return GuardResult(True, flags=cited)
