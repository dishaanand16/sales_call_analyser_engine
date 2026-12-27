"""LLM providers behind one interface.

LLM_PROVIDER selects one:
- none (default): keyword rules on this machine. Lead signals only, no performance scores.
- anthropic: Claude via the Anthropic API. Redacted transcripts leave this machine.
- ollama: a local model served by Ollama. Nothing leaves this machine.
"""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from pydantic import ValidationError

from sales_ml.context import Turn
from sales_ml.llm.schemas import SIGNALS, CallAssessment

PROMPT = (Path(__file__).parent / "prompts" / "extraction.md").read_text(encoding="utf-8")
PROMPT_VERSION = re.search(r"prompt version: (\S+)", PROMPT).group(1)  # type: ignore[union-attr]
CHUNK_CHARS = 60_000  # ~30 minutes of talk


class LLMError(RuntimeError):
    pass


def format_transcript(turns: list[Turn]) -> str:
    return "\n".join(f"[turn {t.turn_idx}] {t.role.upper()}: {t.text}" for t in turns)


class Provider(Protocol):
    name: str

    def assess(self, transcript: str) -> dict[str, Any]: ...


class AnthropicProvider:
    def __init__(self) -> None:
        import anthropic

        self.model = os.environ.get("LLM_MODEL", "claude-opus-5-5")
        self.name = f"anthropic {self.model}"
        self.client = anthropic.Anthropic()

    def assess(self, transcript: str) -> dict[str, Any]:
        import anthropic

        try:
            response = self.client.beta.messages.parse(
                model=self.model,
                max_tokens=16000,
                system=PROMPT,
                messages=[
                    {"role": "user", "content": f"<transcript>\n{transcript}\n</transcript>"}
                ],
                output_format=CallAssessment,
                # If a safety classifier declines, the API retries on a fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.APIConnectionError as exc:
            raise LLMError(f"Could not reach the Anthropic API: {exc}") from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(f"Anthropic API error {exc.status_code}: {exc.message}") from exc
        if response.stop_reason == "refusal":
            raise LLMError("The model declined to assess this call")
        if response.parsed_output is None:
            raise LLMError(f"No structured output (stop reason: {response.stop_reason})")
        return response.parsed_output.model_dump()


class OllamaProvider:
    def __init__(self) -> None:
        self.model = os.environ.get("LLM_MODEL", "qwen2.5:7b-instruct")
        self.url = os.environ.get("OLLAMA_URL", "http://localhost:11434")
        self.name = f"ollama {self.model}"

    def assess(self, transcript: str) -> dict[str, Any]:
        import httpx

        body = {
            "model": self.model,
            "stream": False,
            "format": CallAssessment.model_json_schema(),
            "options": {"temperature": 0},
            "messages": [
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": transcript},
            ],
        }
        last: Exception | None = None
        for _ in range(2):  # one retry on invalid output
            try:
                r = httpx.post(f"{self.url}/api/chat", json=body, timeout=900)
                r.raise_for_status()
                return CallAssessment.model_validate_json(
                    r.json()["message"]["content"]
                ).model_dump()
            except ValidationError as exc:
                last = exc
            except httpx.HTTPError as exc:
                raise LLMError(f"Ollama request failed: {exc}") from exc
        raise LLMError(f"Ollama returned invalid output twice: {last}")


_RULES: dict[str, list[tuple[str, int]]] = {
    "need_pain_point": [
        (
            r"\b(problem|issue|struggl\w*|pain|frustrat\w*|losing|miss(es|ing)|"
            r"too (slow|expensive|manual))\b",
            2,
        )
    ],
    "budget": [
        (r"\b(some budget|justify|limited budget|not sure about (the )?budget)\b", 1),
        (r"\b(budget|set aside|lakh|crore|allocated)\b", 2),
        (r"\b(afford|spend)\b", 1),
    ],
    "authority": [
        (r"\b(i (sign|approve|decide)|sign off|final say|decision maker)\b", 2),
        (r"\b(my (boss|manager|team)|finance|check with)\b", 1),
    ],
    "timeline": [
        (
            r"\b(by|before|within|next) (\w+ )?(week|month|quarter|march|april|may|june|"
            r"july|august|september|october|november|december|january|february|year)\b",
            2,
        ),
        (r"\b(soon|urgent|asap|this year)\b", 1),
    ],
    "next_step": [
        (
            r"\b(demo|meeting|call|talk)\b.*\b(monday|tuesday|wednesday|thursday|friday|"
            r"tomorrow|next week|at \d)",
            2,
        ),
        (r"\b(send (me )?(the )?(proposal|quote|details|deck)|follow up)\b", 1),
    ],
}
_BUYING_Q = re.compile(
    r"\b(price|pricing|cost|onboard\w*|install\w*|contract|trial|"
    r"implementation|how long)\b",
    re.I,
)
_OBJECTION = re.compile(
    r"\b(too expensive|higher than|cheaper|not sure|concern\w*|"
    r"competitor|already (use|have))\b",
    re.I,
)
_HARD_NEG = re.compile(r"\b(not interested|already bought|don'?t call|no need)\b", re.I)


def _sentence(text: str, match: re.Match[str]) -> str:
    """The sentence of the turn that contains the match, as an exact quote."""
    start = max(text.rfind(c, 0, match.start()) for c in ".?!") + 1
    ends = [i for c in ".?!" if (i := text.find(c, match.end())) != -1]
    return text[start : (min(ends) + 1) if ends else len(text)].strip()


class RulesProvider:
    """Offline keyword rules. Used when no LLM is configured, and as a sanity check."""

    name = "rules-v1"

    def assess_turns(self, turns: list[Turn]) -> dict[str, Any]:
        cust = [t for t in turns if t.role == "customer"]
        signals: dict[str, Any] = {}
        for sig in SIGNALS:
            best, ev = 0, []
            if sig == "buying_questions":
                qs = [t for t in cust if "?" in t.text and _BUYING_Q.search(t.text)]
                best = min(2, len(qs))
                ev = [
                    {"turn": t.turn_idx, "quote": _sentence(t.text, m)}
                    for t in qs[:3]
                    if (m := _BUYING_Q.search(t.text))
                ]
            else:
                pool = turns if sig == "next_step" else cust
                for t in pool:
                    for pattern, strength in _RULES[sig]:
                        if m := re.search(pattern, t.text, re.I):
                            best = max(best, strength)
                            ev.append({"turn": t.turn_idx, "quote": _sentence(t.text, m)})
                            break
            signals[sig] = {"strength": best, "evidence": ev[:3]}
        objections = [
            {
                "type": "price"
                if re.search(r"expensive|price|cheaper|higher", t.text, re.I)
                else "other",
                "turn": t.turn_idx,
                "quote": _sentence(t.text, m),
                "resolved": False,
            }
            for t in cust
            if (m := _OBJECTION.search(t.text))
        ]
        negatives = [
            {"turn": t.turn_idx, "quote": _sentence(t.text, m)}
            for t in cust
            if (m := _HARD_NEG.search(t.text))
        ]
        total = sum(s["strength"] for s in signals.values())
        return {
            "lead": {
                "signals": signals,
                "objections": objections,
                "hard_negatives": negatives,
                "buying_intent": "high" if total >= 8 else "medium" if total >= 4 else "low",
                "buying_intent_evidence": [],
                "budget_status": {0: "unknown", 1: "partial", 2: "confirmed"}[
                    signals["budget"]["strength"]
                ],
                "decision_process_note": "Not assessed (keyword rules only)",
                "recommended_follow_up": [],
            },
            "performance": None,
        }

    def assess(self, transcript: str) -> dict[str, Any]:  # pragma: no cover - turns API used
        raise NotImplementedError


@lru_cache(maxsize=1)
def get_provider() -> Provider | RulesProvider:
    name = os.environ.get("LLM_PROVIDER", "none").lower()
    if name == "anthropic":
        return AnthropicProvider()
    if name == "ollama":
        return OllamaProvider()
    if name in ("none", "rules", ""):
        return RulesProvider()
    raise LLMError(f"Unknown LLM_PROVIDER '{name}' (use none, anthropic or ollama)")


def chunk_turns(turns: list[Turn], max_chars: int = CHUNK_CHARS) -> list[list[Turn]]:
    """Split long calls by turns with ~10% overlap."""
    chunks: list[list[Turn]] = [[]]
    size = 0
    for t in turns:
        if size + len(t.text) > max_chars and chunks[-1]:
            overlap = chunks[-1][-max(1, len(chunks[-1]) // 10) :]
            chunks.append(list(overlap))
            size = sum(len(x.text) for x in overlap)
        chunks[-1].append(t)
        size += len(t.text)
    return chunks


def merge(parts: list[dict[str, Any]]) -> dict[str, Any]:
    """Combine per-chunk assessments: strongest signal wins, lists are joined."""
    if len(parts) == 1:
        return parts[0]
    base = parts[0]
    for p in parts[1:]:
        lead, other = base["lead"], p["lead"]
        for sig, val in other["signals"].items():
            cur = lead["signals"][sig]
            cur["evidence"] += val["evidence"]
            cur["strength"] = max(cur["strength"], val["strength"])
        for key in (
            "objections",
            "hard_negatives",
            "buying_intent_evidence",
            "recommended_follow_up",
        ):
            lead[key] += other[key]
        order = ["low", "medium", "high"]
        lead["buying_intent"] = max(lead["buying_intent"], other["buying_intent"], key=order.index)
        if base.get("performance") and p.get("performance"):
            bs, ps = base["performance"]["scores"], p["performance"]["scores"]
            for k in bs:
                bs[k]["score"] = round((bs[k]["score"] + ps[k]["score"]) / 2)
                bs[k]["evidence"] += ps[k]["evidence"]
            for key in ("strengths", "weaknesses", "improvement_suggestions"):
                base["performance"][key] = list(
                    dict.fromkeys(base["performance"][key] + p["performance"][key])
                )[:4]
    return base


def assess(turns: list[Turn]) -> tuple[dict[str, Any], str]:
    provider = get_provider()
    if isinstance(provider, RulesProvider):
        return provider.assess_turns(turns), provider.name
    parts = [provider.assess(format_transcript(chunk)) for chunk in chunk_turns(turns)]
    return merge(parts), f"{provider.name} ({PROMPT_VERSION})"
