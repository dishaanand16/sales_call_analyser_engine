"""Customer sentiment per utterance (a model output, not a judgement), and its trend."""

from __future__ import annotations

import os
from collections.abc import Callable
from functools import lru_cache
from typing import Any

from sales_ml.context import CallContext

MODEL = "cardiffnlp/twitter-roberta-base-sentiment-latest"
Classifier = Callable[[list[str]], list[dict[str, Any]]]


@lru_cache(maxsize=1)
def _pipeline() -> Classifier:
    from transformers import pipeline

    clf = pipeline("sentiment-analysis", model=MODEL, top_k=None, device=-1)

    def run(texts: list[str]) -> list[dict[str, Any]]:
        out = []
        for scores in clf(texts, truncation=True, batch_size=16):
            probs = {s["label"].lower(): float(s["score"]) for s in scores}
            label = max(probs, key=lambda k: probs[k])
            out.append({"label": label, "score": probs[label], "probs": probs})
        return out

    return run


def trend(first_neg: float, last_neg: float, first_pos: float, last_pos: float) -> str:
    delta = (last_pos - last_neg) - (first_pos - first_neg)
    if delta > 0.1:
        return "improving"
    if delta < -0.1:
        return "declining"
    return "stable"


def analyse(ctx: CallContext, classifier: Classifier | None = None) -> CallContext:
    if os.environ.get("SENTIMENT_DISABLED") == "1" and classifier is None:
        ctx.sentiment = {"status": "disabled"}
        return ctx
    clf = classifier or _pipeline()
    cust = [t for t in ctx.turns if t.role == "customer" and len(t.text.split()) >= 2]
    if not cust:
        ctx.sentiment = {"status": "no_customer_speech"}
        return ctx
    results = clf([t.text for t in cust])
    for t, r in zip(cust, results, strict=True):
        t.sentiment, t.sentiment_score = r["label"], round(r["score"], 3)

    def mean(items: list[dict[str, Any]], key: str) -> float:
        return sum(r["probs"].get(key, 0.0) for r in items) / len(items) if items else 0.0

    third = max(1, len(results) // 3)
    first, last = results[:third], results[-third:]
    ctx.sentiment = {
        "positive": round(mean(results, "positive"), 2),
        "neutral": round(mean(results, "neutral"), 2),
        "negative": round(mean(results, "negative"), 2),
        "first_third_neg": round(mean(first, "negative"), 2),
        "last_third_neg": round(mean(last, "negative"), 2),
        "trend": trend(
            mean(first, "negative"),
            mean(last, "negative"),
            mean(first, "positive"),
            mean(last, "positive"),
        ),
        "utterances": len(results),
    }
    if classifier is None:
        ctx.versions["sentiment"] = MODEL
    return ctx
