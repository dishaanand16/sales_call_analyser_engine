"""Salesperson performance: AI-assessed 1-5 parameters, rolled up and weighted."""

from __future__ import annotations

from typing import Any

from sales_ml.scoring import config


def to_100(score: float) -> int:
    return int(round((score - 1) / 4 * 100))


def score(performance: dict[str, Any] | None) -> dict[str, Any]:
    cfg = config.load()["performance"]
    if not performance:
        return {
            "status": "not_assessed",
            "overall_score": None,
            "rollups": {},
            "rubric_version": cfg["version"],
            "reason": "No LLM configured; only measured metrics are available",
        }
    scores = {k: v["score"] for k, v in performance["scores"].items()}
    weights: dict[str, float] = cfg["weights"]
    total_w = sum(weights[k] for k in scores)
    overall = sum(to_100(scores[k]) * weights[k] for k in scores) / total_w
    rollups = {
        name: to_100(sum(scores[p] for p in params) / len(params))
        for name, params in cfg["rollups"].items()
    }
    return {
        "status": "assessed",
        "overall_score": int(round(overall)),
        "overall_formula": "weighted mean of parameter scores, each mapped 1-5 to 0-100 as "
        f"(score - 1) / 4 * 100; weights from config {cfg['version']}",
        "rollups": rollups,
        "rubric_version": cfg["version"],
    }
