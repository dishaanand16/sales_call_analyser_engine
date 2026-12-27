from sales_ml.llm.grounding import ground

from tests.helpers import turn

TURNS = [
    turn(0, "agent", 0, 5, "Hi, this is Rahul."),
    turn(1, "customer", 5, 9, "We need something live before the April route expansion."),
    turn(2, "customer", 9, 12, "Send me the proposal and let's do the demo Thursday at 4."),
]


def _assessment(timeline_quote: str, next_turn: int) -> dict:  # type: ignore[type-arg]
    empty = {"strength": 0, "evidence": []}
    return {
        "lead": {
            "signals": {
                "need_pain_point": dict(empty),
                "budget": dict(empty),
                "authority": dict(empty),
                "buying_questions": dict(empty),
                "timeline": {"strength": 2, "evidence": [{"turn": 1, "quote": timeline_quote}]},
                "next_step": {
                    "strength": 2,
                    "evidence": [{"turn": next_turn, "quote": "demo Thursday at 4"}],
                },
            },
            "objections": [],
            "hard_negatives": [],
            "buying_intent_evidence": [],
        },
        "performance": None,
    }


def test_invented_quote_is_dropped_and_signal_zeroed() -> None:
    out, rate = ground(_assessment("We must launch by January", 2), TURNS)
    assert out["lead"]["signals"]["timeline"] == {"strength": 0, "evidence": []}
    assert out["lead"]["signals"]["next_step"]["strength"] == 2
    assert rate == 0.5


def test_near_verbatim_quote_kept_and_neighbouring_turn_corrected() -> None:
    out, rate = ground(_assessment("we need something live before the april route", 1), TURNS)
    assert out["lead"]["signals"]["timeline"]["strength"] == 2
    assert out["lead"]["signals"]["next_step"]["evidence"][0]["turn"] == 2  # fixed off-by-one
    assert rate == 1.0
