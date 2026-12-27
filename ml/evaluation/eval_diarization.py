"""Diarization error rate against hand-labelled speaker turns (RTTM files).

python -m evaluation.eval_diarization reference.rttm hypothesis.rttm
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from sales_ml.context import SpeakerSegment

COLLAR = 0.25


def read_rttm(path: Path) -> list[SpeakerSegment]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if parts and parts[0] == "SPEAKER":
            start, dur = float(parts[3]), float(parts[4])
            out.append(SpeakerSegment(start=start, end=start + dur, speaker=parts[7]))
    return out


def write_rttm(segments: list[SpeakerSegment], uri: str) -> str:
    return "".join(
        f"SPEAKER {uri} 1 {s.start:.3f} {s.end - s.start:.3f} <NA> <NA> {s.speaker} <NA> <NA>\n"
        for s in segments
    )


def score(ref: list[SpeakerSegment], hyp: list[SpeakerSegment]) -> dict[str, Any]:
    from pyannote.core import Annotation, Segment
    from pyannote.metrics.diarization import DiarizationErrorRate, JaccardErrorRate

    def ann(segs: list[SpeakerSegment]) -> Annotation:
        a = Annotation()
        for s in segs:
            a[Segment(s.start, s.end)] = s.speaker
        return a

    r, h = ann(ref), ann(hyp)
    der = DiarizationErrorRate(collar=COLLAR, skip_overlap=False)
    detail = der(r, h, detailed=True)
    total = detail["total"] or 1.0
    return {
        "der": round(detail["diarization error rate"], 4),
        "jer": round(JaccardErrorRate(collar=COLLAR)(r, h), 4),
        "missed": round(detail["missed detection"] / total, 4),
        "false_alarm": round(detail["false alarm"] / total, 4),
        "confusion": round(detail["confusion"] / total, 4),
        "speakers_ref": len(r.labels()),
        "speakers_hyp": len(h.labels()),
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("reference", type=Path)
    p.add_argument("hypothesis", type=Path)
    a = p.parse_args()
    print(json.dumps(score(read_rttm(a.reference), read_rttm(a.hypothesis)), indent=2))


if __name__ == "__main__":
    main()
