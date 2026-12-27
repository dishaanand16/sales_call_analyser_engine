"""Command line: python -m sales_ml.run call.wav --out report.json"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from sales_ml.pipeline import STAGE_NAMES, new_context, run


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Analyse one sales call recording")
    p.add_argument("audio", type=Path)
    p.add_argument("--out", type=Path, help="write the report JSON here")
    p.add_argument("--transcript", type=Path, help="write the speaker-labelled transcript here")
    p.add_argument("--salesperson", help="salesperson's name, helps identify the agent")
    p.add_argument("--work-dir", type=Path, help="keep intermediate files here")
    p.add_argument("--from-stage", choices=STAGE_NAMES, help="re-run from this stage")
    args = p.parse_args(argv)

    work = args.work_dir or Path(tempfile.mkdtemp(prefix="sales_ml_"))

    def progress(stage: str, frac: float) -> None:
        print(f"[{frac:4.0%}] {stage}", file=sys.stderr)

    ctx = run(new_context(args.audio, work, args.salesperson), args.from_stage, progress)
    transcript = [
        t.model_dump(include={"turn_idx", "role", "start", "end", "text", "confidence"})
        for t in ctx.turns
    ]
    if args.transcript:
        args.transcript.write_text(json.dumps(transcript, indent=2), encoding="utf-8")
    if args.out:
        args.out.write_text(json.dumps(ctx.report, indent=2), encoding="utf-8")
    else:
        for t in ctx.turns:
            print(f"{t.start:7.1f}s {t.role:>8}: {t.text}")
    for w in ctx.warnings:
        print(f"warning: {w}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
