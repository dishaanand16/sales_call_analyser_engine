from typing import Any

import pytest
from sales_ml.scoring import config, lead_rubric, performance

FEATURES = {"customer_talk_ratio": 0.44, "customer_questions": 6}


def lead(**strengths: int) -> dict[str, Any]:
    names = ("need_pain_point", "budget", "authority", "timeline", "buying_questions", "next_step")
    return {
        "signals": {n: {"strength": strengths.get(n, 0), "evidence": []} for n in names},
        "objections": [],
        "hard_negatives": [],
    }


def test_golden_playbook_example_scores_consistently() -> None:
    x = lead(need_pain_point=2, budget=1, authority=1, timeline=2, buying_questions=2, next_step=2)
    x["objections"] = [{"resolved": False}, {"resolved": True}]
    r = lead_rubric.score(x, FEATURES, {"trend": "improving"})
    by = {b["signal"]: b["strength"] for b in r["score_breakdown"]}
    # The written rules give engagement and sentiment trend full marks here (correction 2).
    assert by["engagement"] == 2 and by["sentiment_trend"] == 2 and by["objections_net"] == 0
    assert r["score"] == 79  # 82.5 of 105 points, scaled to 100
    assert r["tier"] == "hot"


def test_maximum_is_exactly_100() -> None:
    x = lead(
        **{
            n: 2
            for n in (
                "need_pain_point",
                "budget",
                "authority",
                "timeline",
                "buying_questions",
                "next_step",
            )
        }
    )
    x["objections"] = [{"resolved": True}]
    assert lead_rubric.score(x, FEATURES, {"trend": "improving"})["score"] == 100


@pytest.mark.parametrize(
    ("score", "next_step", "tier"),
    [
        (69, True, "warm"),
        (70, True, "hot"),
        (70, False, "warm"),
        (40, False, "warm"),
        (39, True, "cold"),
    ],
)
def test_tier_boundaries(score: int, next_step: bool, tier: str) -> None:
    assert lead_rubric.tier_for(score, next_step) == tier


def test_hard_negatives_penalise_and_clip_at_zero() -> None:
    x = lead()
    x["hard_negatives"] = [{"turn": 1, "quote": "not interested"}] * 5
    r = lead_rubric.score(x, {}, {})
    assert r["score"] == 0 and r["tier"] == "cold"


def test_explanation_mentions_missing_next_step_when_held_back() -> None:
    x = lead(need_pain_point=2, budget=2, authority=2, timeline=2, buying_questions=2, next_step=1)
    x["objections"] = [{"resolved": True}]
    r = lead_rubric.score(x, FEATURES, {"trend": "improving"})
    assert r["tier"] == "warm" and r["score"] >= 70
    assert "no dated next step" in lead_rubric.explain(r)


def test_performance_scaling_uses_full_range() -> None:
    assert (
        performance.to_100(1) == 0 and performance.to_100(3) == 50 and performance.to_100(5) == 100
    )
    params = {
        k: {"score": 4, "evidence": [], "note": ""} for k in config.load()["performance"]["weights"]
    }
    r = performance.score({"scores": params})
    assert r["overall_score"] == 75 and r["rollups"]["rapport"] == 75


def test_performance_without_llm_is_not_assessed() -> None:
    r = performance.score(None)
    assert r["status"] == "not_assessed" and r["overall_score"] is None
