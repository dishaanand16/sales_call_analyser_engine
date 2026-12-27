"""Redact personal identifiers from transcript text before it is stored or sent to an LLM."""

from __future__ import annotations

import re

from sales_ml.context import CallContext

REPLACEMENT = "[REDACTED]"
_PATTERNS = [
    re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"),  # email
    re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE),  # PAN
    re.compile(r"\b(?:\d[ -]?){15,16}\b"),  # card-like
    re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b"),  # Aadhaar-like (12 digits)
    re.compile(r"(?<![\w])(?:\+?91[ -]?)?[6-9]\d{4}[ -]?\d{5}\b"),  # Indian mobile
    re.compile(r"(?<![\w])\+?\d{1,3}[ -]?\(?\d{2,4}\)?[ -]?\d{3,4}[ -]?\d{3,4}\b"),  # other phone
]


def redact(text: str) -> str:
    for pattern in _PATTERNS:
        text = pattern.sub(REPLACEMENT, text)
    return text


def redact_turns(ctx: CallContext) -> CallContext:
    for t in ctx.turns:
        t.text = redact(t.text)
    # Word-level text is no longer needed once turns exist and would keep the raw values.
    for w in ctx.words:
        w.text = redact(w.text)
    return ctx
