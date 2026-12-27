"""Word error rate of the transcriber against human transcripts.

Manifest (JSON lines): {"audio": "path.wav", "reference": "exact words spoken"}
    python -m evaluation.eval_asr manifest.jsonl --out eval/asr.json
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

NUMBER = re.compile(r"\d")


def normalise(text: str) -> str:
    text = text.lower().replace("-", " ")
    text = re.sub(r"[^\w\s']", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def score(refs: list[str], hyps: list[str]) -> dict[str, Any]:
    import jiwer

    r, h = [normalise(x) for x in refs], [normalise(x) for x in hyps]
    out = jiwer.process_words(r, h)
    # Numbers matter most (prices, quantities, dates): report their error separately.
    num_r = [" ".join(w for w in x.split() if NUMBER.search(w)) for x in r]
    num_h = [" ".join(w for w in x.split() if NUMBER.search(w)) for x in h]
    pairs = [(a, b) for a, b in zip(num_r, num_h, strict=True) if a]
    return {
        "utterances": len(refs),
        "wer": round(out.wer, 4),
        "cer": round(jiwer.cer(r, h), 4),
        "number_wer": round(jiwer.wer([a for a, _ in pairs], [b for _, b in pairs]), 4)
        if pairs
        else None,
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("manifest", type=Path)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    from sales_ml.asr.transcriber import info, transcribe_file

    rows = [
        json.loads(line) for line in a.manifest.read_text(encoding="utf-8").splitlines() if line
    ]
    hyps = [" ".join(w.text for w in transcribe_file(r["audio"], "en", "", None)) for r in rows]
    result = score([r["reference"] for r in rows], hyps) | {"model": info()}
    print(json.dumps(result, indent=2))
    if a.out:
        a.out.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
