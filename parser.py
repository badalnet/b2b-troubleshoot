"""Output parser for the B2B troubleshoot tool.

Each raw CLI line is tagged with a severity (ok / warning / error) using
a small set of regex rules.  The UI uses the tags to colourise the
terminal panel.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Severity = Literal["ok", "warning", "error"]


@dataclass
class ParsedLine:
    text: str
    severity: Severity


# Patterns that look like a problem.
_ERROR_PATTERNS = [
    re.compile(r"\berror\b", re.IGNORECASE),
    re.compile(r"\bfail(?:ed|ing)?\b", re.IGNORECASE),
    re.compile(r"\btime[- ]?out\b", re.IGNORECASE),
    re.compile(r"\bdown\b", re.IGNORECASE),
    re.compile(r"\bunreachable\b", re.IGNORECASE),
    re.compile(r"^\s*%\s*"),                       # Cisco-style % error
]
_WARNING_PATTERNS = [
    re.compile(r"\bwarning\b", re.IGNORECASE),
    re.compile(r"\bhigh\b", re.IGNORECASE),
    re.compile(r"\bdegraded\b", re.IGNORECASE),
    re.compile(r"\b(loss|dropped)\b", re.IGNORECASE),
    re.compile(r"\b\d+%\b"),                       # raw percentage w/ no context
]
_OK_PATTERNS = [
    re.compile(r"\bok\b", re.IGNORECASE),
    re.compile(r"\bup\b", re.IGNORECASE),
    re.compile(r"\breachable\b", re.IGNORECASE),
    re.compile(r"\bsuccess(?:ful)?\b", re.IGNORECASE),
]


def _classify(line: str) -> Severity:
    # Errors first, then warnings, then a "no signal" fallback.
    for rx in _ERROR_PATTERNS:
        if rx.search(line):
            return "error"
    for rx in _WARNING_PATTERNS:
        if rx.search(line):
            return "warning"
    for rx in _OK_PATTERNS:
        if rx.search(line):
            return "ok"
    return "ok"     # blank/comment lines are treated as benign


def parse(raw_output: str) -> list[ParsedLine]:
    """Split ``raw_output`` into lines and tag each one."""
    return [ParsedLine(text=ln, severity=_classify(ln))
            for ln in raw_output.splitlines()]


def summarize(parsed: list[ParsedLine]) -> dict:
    """Quick counts for the info panel."""
    ok = sum(1 for p in parsed if p.severity == "ok")
    warning = sum(1 for p in parsed if p.severity == "warning")
    error = sum(1 for p in parsed if p.severity == "error")
    return {"ok": ok, "warning": warning, "error": error, "total": len(parsed)}
