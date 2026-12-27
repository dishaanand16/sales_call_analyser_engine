"""Run the stages in order. Each stage's output is saved, so any stage can be re-run alone."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from sales_ml.asr.transcriber import transcribe
from sales_ml.audio.normalize import normalize
from sales_ml.context import CallContext, StageRecord
from sales_ml.diarization.align import align
from sales_ml.diarization.diarizer import diarize
from sales_ml.diarization.roles import map_roles
from sales_ml.llm import client as llm
from sales_ml.llm.grounding import ground
from sales_ml.nlp import pii, sentiment
from sales_ml.nlp.features import measure
from sales_ml.report.builder import build
from sales_ml.scoring import lead_rubric, performance

ProgressFn = Callable[[str, float], None]


def _roles(ctx: CallContext) -> CallContext:
    align(ctx)
    map_roles(ctx, ctx.salesperson_name)
    return pii.redact_turns(ctx)


def _llm(ctx: CallContext) -> CallContext:
    raw, name = llm.assess(ctx.turns)
    ctx.extraction, rate = ground(raw, ctx.turns)
    ctx.extraction["grounding_rate"] = rate
    ctx.versions["llm"] = name
    return ctx


def _scoring(ctx: CallContext) -> CallContext:
    assert ctx.extraction is not None  # noqa: S101
    ctx.lead = lead_rubric.score(ctx.extraction["lead"], ctx.features, ctx.sentiment)
    ctx.performance = performance.score(ctx.extraction.get("performance"))
    ctx.report = build(ctx, ctx.extraction.get("grounding_rate", 1.0))
    return ctx


# Stage names match processing_jobs.stage in the database.
STAGES: list[tuple[str, Callable[[CallContext], CallContext]]] = [
    ("normalize", normalize),
    ("asr", transcribe),
    ("diarization", diarize),
    ("roles", _roles),
    ("features", measure),
    ("sentiment", sentiment.analyse),
    ("llm", _llm),
    ("scoring", _scoring),
]
STAGE_NAMES = [name for name, _ in STAGES]


def run(
    ctx: CallContext, from_stage: str | None = None, progress: ProgressFn | None = None
) -> CallContext:
    start = STAGE_NAMES.index(from_stage) if from_stage else 0
    state = Path(ctx.work_dir) / "context.json"
    if start:
        if not state.exists():
            raise FileNotFoundError(f"No saved state to resume from '{from_stage}'")
        ctx = CallContext.load(state)
        ctx.stages = [s for s in ctx.stages if s.stage in STAGE_NAMES[:start]]
    for i, (name, stage) in enumerate(STAGES[start:], start):
        if progress:
            progress(name, i / len(STAGES))
        t0 = time.perf_counter()
        ctx = stage(ctx)
        ctx.stages.append(StageRecord(stage=name, seconds=round(time.perf_counter() - t0, 2)))
        ctx.save(state)
    if progress:
        progress("done", 1.0)
    return ctx


def new_context(audio: Path, work_dir: Path, salesperson_name: str | None = None) -> CallContext:
    return CallContext(
        audio_path=str(audio), work_dir=str(work_dir), salesperson_name=salesperson_name
    )
