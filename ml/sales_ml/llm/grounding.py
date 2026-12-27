"""Drop any evidence quote that is not actually in the transcript."""

from __future__ import annotations

from typing import Any

from rapidfuzz import fuzz

from sales_ml.context import Turn

MIN_RATIO = 90.0


class Grounder:
    def __init__(self, turns: list[Turn]) -> None:
        self.text = {t.turn_idx: t.text.lower() for t in turns}
        self.checked = 0
        self.kept = 0

    def find(self, turn: int, quote: str) -> int | None:
        """Turn index that contains the quote (the cited turn or a neighbour), or None."""
        q = quote.strip().lower()
        if len(q) < 3:
            return None
        for idx in (turn, turn - 1, turn + 1):
            text = self.text.get(idx)
            if text and (q in text or fuzz.partial_ratio(q, text) >= MIN_RATIO):
                return idx
        return None

    def keep(self, item: dict[str, Any]) -> bool:
        self.checked += 1
        idx = self.find(int(item.get("turn", -1)), str(item.get("quote", "")))
        if idx is None:
            return False
        item["turn"] = idx
        self.kept += 1
        return True

    def filter(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [e for e in items if self.keep(e)]

    @property
    def rate(self) -> float:
        return round(self.kept / self.checked, 3) if self.checked else 1.0


def ground(assessment: dict[str, Any], turns: list[Turn]) -> tuple[dict[str, Any], float]:
    """Remove ungrounded quotes in place. Signals left without evidence drop to strength 0."""
    g = Grounder(turns)
    lead = assessment["lead"]
    for sig in lead["signals"].values():
        sig["evidence"] = g.filter(sig["evidence"])
        if not sig["evidence"]:
            sig["strength"] = 0
    lead["objections"] = g.filter(lead["objections"])
    lead["hard_negatives"] = g.filter(lead["hard_negatives"])
    lead["buying_intent_evidence"] = g.filter(lead["buying_intent_evidence"])
    if perf := assessment.get("performance"):
        for p in perf["scores"].values():
            p["evidence"] = g.filter(p["evidence"])
            if p["score"] != 3 and not p["evidence"]:
                p["note"] = (
                    p.get("note") or ""
                ).strip() + " (evidence quote not found in transcript)"
                p["ungrounded"] = True
    return assessment, g.rate
