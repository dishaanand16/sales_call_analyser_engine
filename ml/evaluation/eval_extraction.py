"""Per-signal precision, recall and F1 of the extractor against human labels.

Labels (JSON lines): {"call": "id", "signals": {"budget": true, "next_step": false, ...}}
Predictions: same shape, a signal counts as present when strength >= 1.
"""

from __future__ import annotations

from typing import Any

from sales_ml.llm.schemas import SIGNALS


def score(labels: list[dict[str, Any]], preds: list[dict[str, Any]]) -> dict[str, Any]:
    by_call = {p["call"]: p["signals"] for p in preds}
    out: dict[str, Any] = {}
    for sig in SIGNALS:
        tp = fp = fn = 0
        for row in labels:
            truth, guess = (
                bool(row["signals"].get(sig)),
                bool(by_call.get(row["call"], {}).get(sig)),
            )
            tp += truth and guess
            fp += guess and not truth
            fn += truth and not guess
        precision = tp / (tp + fp) if tp + fp else None
        recall = tp / (tp + fn) if tp + fn else None
        f1 = 2 * precision * recall / (precision + recall) if precision and recall else None
        out[sig] = {"precision": precision, "recall": recall, "f1": f1, "support": tp + fn}
    return out
