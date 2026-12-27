"""Assemble the call report: measured values, model outputs and AI assessments kept apart."""

from __future__ import annotations

from typing import Any

from sales_ml import __version__
from sales_ml.context import CallContext
from sales_ml.scoring.lead_rubric import explain

DISCLAIMER = (
    "AI-generated coaching aid. Scores can be wrong and must not be used as the sole "
    "basis for employment decisions."
)
MEASURED_AGENT = (
    "agent_talk_ratio",
    "target_band",
    "longest_monologue_s",
    "agent_wpm",
    "interruptions_by_agent",
    "long_pauses_gt3s",
    "filler_per_min",
    "filler_note",
    "agent_questions",
    "open_questions",
)


def quality(ctx: CallContext, grounded: int) -> dict[str, Any]:
    confs = [t.confidence for t in ctx.turns]
    asr = round(sum(confs) / len(confs), 3) if confs else 0.0
    problems = []
    if asr < 0.6:
        problems.append("low speech recognition confidence")
    if ctx.role_confidence < 0.7:
        problems.append("uncertain agent/customer mapping")
    if ctx.duration_s < 60:
        problems.append("very short call")
    if grounded < 3:
        problems.append("few grounded quotes")
    level = "low" if len(problems) >= 2 or asr < 0.5 else "medium" if problems else "high"
    return {
        "asr_mean_confidence": asr,
        "diarization_speakers": len(ctx.role_by_speaker),
        "role_mapping_confidence": ctx.role_confidence,
        "confidence": level,
        "confidence_reasons": problems,
        "warnings": ctx.warnings,
    }


def build(ctx: CallContext, grounding_rate: float) -> dict[str, Any]:
    assert ctx.extraction is not None and ctx.lead is not None  # noqa: S101
    assert ctx.performance is not None  # noqa: S101
    lead_x, perf_x = ctx.extraction["lead"], ctx.extraction.get("performance")
    f = ctx.features
    grounded = sum(len(s["evidence"]) for s in lead_x["signals"].values())
    q = quality(ctx, grounded)

    lead = dict(ctx.lead)
    lead["explanation"] = explain(ctx.lead)
    lead["confidence"] = q["confidence"]

    assessed_lead = {
        "buying_intent": {
            "level": lead_x["buying_intent"],
            "evidence": lead_x["buying_intent_evidence"],
        },
        "buying_signals": [
            {"type": k, **e} for k, s in lead_x["signals"].items() for e in s["evidence"]
        ],
        "objections": lead_x["objections"],
        "hard_negatives": lead_x["hard_negatives"],
        "budget": {
            "status": lead_x["budget_status"],
            "evidence": lead_x["signals"]["budget"]["evidence"],
        },
        "decision_process": {"note": lead_x["decision_process_note"]},
        "recommended_follow_up": lead_x["recommended_follow_up"],
    }
    perf = ctx.performance
    return {
        "duration_s": round(ctx.duration_s, 1),
        "versions": {
            "pipeline": __version__,
            **ctx.versions,
            "lead_rubric": ctx.lead["rubric_version"],
            "performance_rubric": perf["rubric_version"],
        },
        "quality": {**q, "grounding_rate": grounding_rate},
        "customer_analysis": {
            "lead": lead,
            "measured": {
                k: f.get(k)
                for k in ("customer_talk_ratio", "customer_questions", "customer_mean_turn_s")
            },
            "model_outputs": {"sentiment": ctx.sentiment},
            "assessed": assessed_lead,
        },
        "salesperson_analysis": {
            "overall_score": perf["overall_score"],
            "status": perf["status"],
            "overall_formula": perf.get("overall_formula") or perf.get("reason"),
            "measured": {k: f.get(k) for k in MEASURED_AGENT}
            | (
                {"interruptions_note": f["interruptions_note"]} if "interruptions_note" in f else {}
            ),
            "assessed": {
                "scores": perf_x["scores"] if perf_x else None,
                "rollups": perf["rollups"],
                "strengths": perf_x["strengths"] if perf_x else [],
                "weaknesses": perf_x["weaknesses"] if perf_x else [],
                "improvement_suggestions": perf_x["improvement_suggestions"] if perf_x else [],
            },
        },
        "human_review": {"status": "not_reviewed", "disputes": []},
        "disclaimer": DISCLAIMER,
    }
