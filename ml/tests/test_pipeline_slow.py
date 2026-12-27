"""End-to-end on a synthetic two-channel call. Needs the speech models: run with -m slow."""

import json
import os
import shutil
from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[2] / "data" / "demo" / "call_fleet.wav"


@pytest.mark.slow
@pytest.mark.skipif(not DEMO.exists(), reason="run infra/scripts/make_demo_call.py first")
@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_demo_call_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "none")
    os.environ.pop("HF_TOKEN", None)
    from sales_ml.pipeline import new_context, run

    ctx = run(new_context(DEMO, tmp_path, "Rahul Mehta"))
    assert ctx.channels == 2
    assert {t.role for t in ctx.turns} == {"agent", "customer"}
    assert all(a.start <= b.start for a, b in zip(ctx.turns, ctx.turns[1:], strict=False))
    assert ctx.turns[0].role == "agent"
    assert ctx.report and ctx.report["customer_analysis"]["lead"]["tier"] in {"hot", "warm"}
    json.dumps(ctx.report)

    # Re-scoring alone must not re-transcribe.
    again = run(new_context(DEMO, tmp_path), from_stage="scoring")
    assert [s.stage for s in again.stages][-1] == "scoring"
    assert again.report == ctx.report
