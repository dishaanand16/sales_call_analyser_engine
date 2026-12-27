"""Lead quality score v1: a transparent rubric, not a conversion probability."""

from __future__ import annotations

from typing import Any

from sales_ml.scoring import config

LABEL = "Lead quality score (rule-based; not a conversion probability)"


def objections_strength(objections: list[dict[str, Any]]) -> int:
    if not objections:
        return 1
    resolved = sum(o["resolved"] for o in objections)
    unresolved = len(objections) - resolved
    if unresolved == 0:
        return 2
    return 1 if resolved > unresolved else 0


def engagement_strength(features: dict[str, Any]) -> int:
    cfg = config.load()["lead"]["engagement"]
    lo, hi = cfg["talk_share_band"]
    in_band = lo <= features.get("customer_talk_ratio", 0) <= hi
    asks = features.get("customer_questions", 0) >= cfg["min_questions"]
    return int(in_band) + int(asks)


def sentiment_strength(sentiment: dict[str, Any]) -> int:
    return {"improving": 2, "stable": 1, "declining": 0}.get(sentiment.get("trend", ""), 1)


def tier_for(score: int, next_step_committed: bool) -> str:
    tiers = config.load()["lead"]["tiers"]
    if score >= tiers["hot"] and next_step_committed:
        return "hot"
    if score >= tiers["warm"]:
        return "warm"
    return "cold"


def score(
    lead: dict[str, Any], features: dict[str, Any], sentiment: dict[str, Any]
) -> dict[str, Any]:
    cfg = config.load()["lead"]
    weights: dict[str, int] = cfg["weights"]
    strengths = {k: lead["signals"][k]["strength"] for k in lead["signals"]}
    strengths["objections_net"] = objections_strength(lead["objections"])
    strengths["engagement"] = engagement_strength(features)
    strengths["sentiment_trend"] = sentiment_strength(sentiment)

    max_points = sum(weights.values())
    breakdown = []
    for signal, weight in weights.items():
        points = weight * strengths[signal] / 2
        breakdown.append(
            {
                "signal": signal,
                "weight": weight,
                "strength": strengths[signal],
                "points": points,
                "scaled_points": round(points * 100 / max_points, 1),
            }
        )
    raw = sum(b["points"] for b in breakdown) * 100 / max_points
    penalty = cfg["hard_negative_penalty"] * len(lead["hard_negatives"])
    value = int(round(min(100, max(0, raw - penalty))))
    next_step = strengths["next_step"] == 2
    return {
        "score": value,
        "tier": tier_for(value, next_step),
        "score_type": "rubric_v1",
        "rubric_version": cfg["version"],
        "label": LABEL,
        "score_breakdown": breakdown,
        "hard_negative_penalty": penalty,
        "next_step_committed": next_step,
    }


def explain(result: dict[str, Any]) -> str:
    """Plain-language explanation built only from the breakdown, so it cannot contradict it."""
    names = {
        "need_pain_point": "a concrete problem",
        "budget": "budget",
        "authority": "decision authority",
        "timeline": "a timeline",
        "buying_questions": "buying questions",
        "next_step": "a committed next step",
        "objections_net": "objections resolved",
        "engagement": "customer engagement",
        "sentiment_trend": "improving sentiment",
    }
    strong = [names[b["signal"]] for b in result["score_breakdown"] if b["strength"] == 2]
    weak = [
        names[b["signal"]]
        for b in result["score_breakdown"]
        if b["strength"] == 0 and b["weight"] >= 10
    ]
    tier = result["tier"].capitalize()
    parts = [f"{tier} ({result['score']}/100)."]
    if strong:
        parts.append("Strong on " + ", ".join(strong) + ".")
    if weak:
        parts.append("Missing " + ", ".join(weak) + ".")
    if result["tier"] != "hot" and result["score"] >= config.load()["lead"]["tiers"]["hot"]:
        parts.append("Not Hot because no dated next step was agreed.")
    if result["hard_negative_penalty"]:
        parts.append("Reduced because the customer clearly declined.")
    return " ".join(parts)
