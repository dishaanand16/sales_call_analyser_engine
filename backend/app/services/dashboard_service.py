"""Every number the dashboards show, computed in SQL from current analyses."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import Select, and_, case, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    Call,
    CallAnalysis,
    CallStatus,
    LeadTier,
    SalespersonProfile,
    User,
    UserRole,
)
from app.services.call_service import summary

ROLLUPS = {
    "communication": CallAnalysis.communication_score,
    "rapport": CallAnalysis.rapport_score,
    "enthusiasm": CallAnalysis.enthusiasm_score,
    "listening": CallAnalysis.listening_score,
    "objection_handling": CallAnalysis.objection_score,
}
LABELS = {
    "communication": "communication",
    "rapport": "rapport",
    "enthusiasm": "enthusiasm",
    "listening": "active listening",
    "objection_handling": "objection handling",
}
TIPS = {
    "objections": "On pushback, acknowledge, ask what is behind it, answer, then confirm the "
    "customer is satisfied before moving on",
    "next_step": "End every call by proposing a specific next step with a date and time",
    "talk_ratio": "Ask an open question and let the customer finish before responding",
    "communication": "Explain the product in one or two plain sentences before details",
    "rapport": "Refer back to something the customer said earlier in the call",
    "enthusiasm": "Tie your energy to the customer's goal, not to the product's features",
    "listening": "Summarise the customer's problem back to them before proposing a solution",
    "objection_handling": "Connect price to the cost of the problem the customer described",
}
WHEN = func.coalesce(Call.call_started_at, Call.created_at)
Granularity = Literal["week", "month"]


def default_range(start: date | None, end: date | None) -> tuple[date, date]:
    end = end or datetime.now(UTC).date()
    return start or end - timedelta(days=30), end


def _analysed(start: date, end: date) -> Select[Any]:
    return (
        select(Call.salesperson_id)
        .join(CallAnalysis, and_(CallAnalysis.call_id == Call.id, CallAnalysis.is_current))
        .where(Call.status == CallStatus.completed, func.date(WHEN).between(start, end))
    )


def _avg(col: Any) -> Any:
    return func.round(func.avg(col)).label(col.key if hasattr(col, "key") else None)


def _share(cond: Any) -> Any:
    return func.avg(case((cond, 1.0), else_=0.0))


def _tiers(db: Session, base: Select[Any]) -> dict[str, int]:
    rows = db.execute(
        base.with_only_columns(CallAnalysis.lead_tier, func.count()).group_by(
            CallAnalysis.lead_tier
        )
    ).all()
    out = {t.value: 0 for t in LeadTier}
    out.update({tier.value: n for tier, n in rows if tier})
    return out


def _trend(
    db: Session, base: Select[Any], granularity: Granularity = "week"
) -> list[dict[str, Any]]:
    period = func.date_trunc(granularity, WHEN).label("period")
    cols = [
        period,
        func.count().label("calls"),
        _avg(CallAnalysis.overall_score),
        _avg(CallAnalysis.lead_score),
        _share(CallAnalysis.lead_tier == LeadTier.hot).label("hot_share"),
        *[_avg(c).label(k) for k, c in ROLLUPS.items()],
    ]
    rows = db.execute(base.with_only_columns(*cols).group_by(period).order_by(period)).mappings()
    out = []
    for r in rows:
        p: datetime = r["period"]
        label = (
            f"{p.isocalendar().year}-W{p.isocalendar().week:02d}"
            if granularity == "week"
            else p.strftime("%Y-%m")
        )
        out.append(
            {
                "period": label,
                "calls": r["calls"],
                "overall": _num(r["overall_score"]),
                "lead_score": _num(r["lead_score"]),
                "hot_share": round(float(r["hot_share"]), 2),
                **{k: _num(r[k]) for k in ROLLUPS},
            }
        )
    return out


def _num(v: Any) -> float | None:
    return None if v is None else float(v)


def _insights(stats: dict[str, Any]) -> tuple[list[str], list[str], list[str]]:
    """Strengths, gaps and recommendations from aggregate numbers only."""
    strengths, gaps, tips = [], [], []
    n = stats["calls"]
    if not n:
        return [], [], []
    unresolved = stats["unresolved_share"]
    if unresolved >= 0.3:
        gaps.append(f"Objections left unresolved in {unresolved:.0%} of calls")
        tips.append(TIPS["objections"])
    no_step = 1 - stats["next_step_share"]
    if no_step >= 0.5:
        gaps.append(f"No dated next step agreed in {no_step:.0%} of calls")
        tips.append(TIPS["next_step"])
    elif stats["next_step_share"] >= 0.6:
        strengths.append(f"Books a dated next step in {stats['next_step_share']:.0%} of calls")
    talk = stats["talk_ratio"]
    if talk is not None and talk > 0.65:
        gaps.append(f"Talks {talk:.0%} of the time on average (target 40-60%)")
        tips.append(TIPS["talk_ratio"])
    elif talk is not None and 0.4 <= talk <= 0.6:
        strengths.append("Balanced talk time with customers")
    scored = {k: v for k, v in stats["rollups"].items() if v is not None}
    if scored:
        best, worst = max(scored, key=scored.__getitem__), min(scored, key=scored.__getitem__)
        if scored[best] >= 70:
            strengths.append(f"Consistently strong {LABELS[best]} (average {scored[best]:.0f})")
        if scored[worst] < 55:
            gaps.append(f"Lowest-rated area: {LABELS[worst]} (average {scored[worst]:.0f})")
            tips.append(TIPS[worst])
    return strengths[:3], gaps[:3], list(dict.fromkeys(tips))[:3]


def _person_stats(db: Session, base: Select[Any]) -> dict[str, Any]:
    r = (
        db.execute(
            base.with_only_columns(
                func.count().label("calls"),
                func.avg(Call.duration_s).label("dur"),
                func.avg(CallAnalysis.overall_score).label("overall"),
                func.avg(CallAnalysis.agent_talk_ratio).label("talk"),
                func.avg(CallAnalysis.agent_wpm).label("wpm"),
                func.avg(CallAnalysis.filler_per_min).label("fillers"),
                func.avg(CallAnalysis.interruptions_by_agent).label("interruptions"),
                _share(CallAnalysis.unresolved_objections > 0).label("unresolved"),
                _share(CallAnalysis.next_step_committed.is_(True)).label("next_step"),
                *[func.avg(c).label(k) for k, c in ROLLUPS.items()],
            )
        )
        .mappings()
        .one()
    )
    return {
        "calls": r["calls"],
        "avg_duration_s": _round(r["dur"]),
        "avg_overall_score": _round(r["overall"]),
        "talk_ratio": _round(r["talk"], 2),
        "unresolved_share": float(r["unresolved"] or 0),
        "next_step_share": float(r["next_step"] or 0),
        "rollups": {k: _round(r[k]) for k in ROLLUPS},
        "measured": {
            "agent_talk_ratio": _round(r["talk"], 2),
            "agent_wpm": _round(r["wpm"]),
            "filler_per_min": _round(r["fillers"], 1),
            "interruptions_per_call": _round(r["interruptions"], 1),
        },
    }


def _round(v: Any, digits: int = 0) -> float | None:
    if v is None:
        return None
    return round(float(v), digits) if digits else float(round(float(v)))


def personal(db: Session, user: User, start: date | None, end: date | None) -> dict[str, Any]:
    start, end = default_range(start, end)
    base = _analysed(start, end).where(Call.salesperson_id == user.id)
    uploaded = (
        db.scalar(
            select(func.count())
            .select_from(Call)
            .where(
                Call.salesperson_id == user.id,
                Call.status != CallStatus.deleted,
                func.date(WHEN).between(start, end),
            )
        )
        or 0
    )
    stats = _person_stats(db, base)
    strengths, gaps, tips = _insights(stats)
    recent = (
        db.scalars(
            select(Call)
            .where(Call.salesperson_id == user.id, Call.status != CallStatus.deleted)
            .order_by(WHEN.desc())
            .limit(10)
        )
        .unique()
        .all()
    )
    n = stats["calls"]
    return {
        "salesperson": {"id": str(user.id), "name": user.full_name},
        "range": {"from": start.isoformat(), "to": end.isoformat()},
        "totals": {
            "calls_uploaded": uploaded,
            "calls_analysed": n,
            "avg_duration_s": stats["avg_duration_s"],
            "avg_overall_score": stats["avg_overall_score"],
        },
        "lead_distribution": _tiers(db, base),
        "trend": _trend(db, base),
        "parameter_averages": stats["rollups"],
        "measured_averages": stats["measured"],
        "top_strengths": strengths,
        "top_gaps": gaps,
        "recommendations": tips,
        "recent_calls": [summary(c).model_dump(mode="json") for c in recent],
        "sample_size_note": f"Based on {n} analysed call{'s' if n != 1 else ''}",
    }


def admin(db: Session, start: date | None, end: date | None, team: str | None) -> dict[str, Any]:
    start, end = default_range(start, end)
    minimum = get_settings().min_calls_for_ranking
    base = _analysed(start, end).join(User, User.id == Call.salesperson_id)
    people = (
        select(func.count())
        .select_from(User)
        .where(User.role == UserRole.salesperson, User.is_active)
    )
    if team:
        base = base.join(
            SalespersonProfile, SalespersonProfile.user_id == Call.salesperson_id
        ).where(SalespersonProfile.team == team)
        people = people.join(SalespersonProfile, SalespersonProfile.user_id == User.id).where(
            SalespersonProfile.team == team
        )
    org = db.execute(
        base.with_only_columns(func.count(), func.avg(CallAnalysis.overall_score))
    ).one()
    # Rankings ignore low-confidence analyses.
    ranked = base.where(CallAnalysis.lead_confidence != "low")
    rows = (
        db.execute(
            ranked.with_only_columns(
                User.id,
                User.full_name,
                func.count().label("calls"),
                func.avg(CallAnalysis.overall_score).label("overall"),
                _share(CallAnalysis.lead_tier == LeadTier.hot).label("hot_share"),
                *[func.avg(c).label(k) for k, c in ROLLUPS.items()],
            ).group_by(User.id, User.full_name)
        )
        .mappings()
        .all()
    )
    eligible, insufficient = [], []
    for r in rows:
        entry = {
            "id": str(r["id"]),
            "name": r["full_name"],
            "calls": r["calls"],
            "avg_overall": _round(r["overall"]),
            "hot_share": round(float(r["hot_share"]), 2),
        }
        if r["calls"] < minimum:
            insufficient.append(entry | {"status": "insufficient_data"})
            continue
        scored = {k: float(r[k]) for k in ROLLUPS if r[k] is not None}
        entry["main_gap"] = min(scored, key=scored.__getitem__) if scored else None
        eligible.append(entry)
    with_scores = [e for e in eligible if e["avg_overall"] is not None]
    leaderboard = sorted(with_scores, key=lambda e: -e["avg_overall"])
    needs = sorted(
        (e for e in with_scores if e["avg_overall"] < 60), key=lambda e: e["avg_overall"]
    )
    return {
        "range": {"from": start.isoformat(), "to": end.isoformat()},
        "org_totals": {
            "salespeople": db.scalar(people) or 0,
            "calls_analysed": org[0],
            "avg_overall_score": _round(org[1]),
        },
        "lead_distribution": _tiers(db, base),
        "leaderboard": leaderboard[:10],
        "needs_support": needs[:10],
        "insufficient_data": insufficient,
        "ranking_rule": f"Ranked only with at least {minimum} analysed calls in the period; "
        "low-confidence analyses excluded",
        "trend": _trend(db, base),
    }


def compare(
    db: Session, ids: list[uuid.UUID], start: date | None, end: date | None
) -> dict[str, Any]:
    start, end = default_range(start, end)
    minimum = get_settings().min_calls_for_ranking
    people = []
    for uid in ids:
        user = db.get(User, uid)
        if user is None or user.role != UserRole.salesperson:
            continue
        stats = _person_stats(db, _analysed(start, end).where(Call.salesperson_id == uid))
        people.append(
            {
                "id": str(uid),
                "name": user.full_name,
                "calls": stats["calls"],
                "overall": stats["avg_overall_score"],
                **stats["rollups"],
                "next_step_share": round(stats["next_step_share"], 2),
                "sufficient_sample": stats["calls"] >= minimum,
            }
        )
    return {
        "range": {"from": start.isoformat(), "to": end.isoformat()},
        "people": people,
        "metrics": ["overall", *ROLLUPS, "next_step_share"],
    }


def history(
    db: Session,
    salesperson_id: uuid.UUID | None,
    granularity: Granularity,
    start: date | None,
    end: date | None,
) -> dict[str, Any]:
    end = end or datetime.now(UTC).date()
    start = start or end - timedelta(days=180)
    base = _analysed(start, end)
    if salesperson_id:
        base = base.where(Call.salesperson_id == salesperson_id)
    return {"granularity": granularity, "series": _trend(db, base, granularity)}
