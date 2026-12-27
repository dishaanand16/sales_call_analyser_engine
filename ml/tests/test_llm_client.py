from sales_ml.llm.client import RulesProvider, chunk_turns, format_transcript, merge

from tests.helpers import turn

TURNS = [
    turn(0, "agent", 0, 5, "Hi, this is Rahul from TrackWise."),
    turn(1, "customer", 5, 9, "Our biggest problem is fuel going missing."),
    turn(2, "customer", 9, 12, "We have some budget, but I'd need to justify it."),
    turn(3, "customer", 12, 15, "How long does installation take?"),
    turn(4, "customer", 15, 19, "Send me the proposal and let's do the demo on Thursday at 4."),
]


def test_rules_find_signals_with_sentence_quotes() -> None:
    out = RulesProvider().assess_turns(TURNS)
    s = out["lead"]["signals"]
    assert s["need_pain_point"]["strength"] == 2
    assert s["budget"]["strength"] == 1  # 'some budget ... justify' is partial
    assert s["next_step"]["strength"] == 2
    assert s["buying_questions"]["evidence"][0]["quote"] == "How long does installation take?"
    assert out["performance"] is None


def test_transcript_format_has_turn_numbers_and_roles() -> None:
    assert format_transcript(TURNS[:1]) == "[turn 0] AGENT: Hi, this is Rahul from TrackWise."


def test_long_calls_chunk_with_overlap() -> None:
    many = [turn(i, "customer", i, i + 1, "x" * 100) for i in range(100)]
    chunks = chunk_turns(many, max_chars=2000)
    assert len(chunks) > 1
    assert chunks[1][0].turn_idx < chunks[0][-1].turn_idx + 1  # overlap
    assert {t.turn_idx for c in chunks for t in c} == set(range(100))


def test_merge_keeps_strongest_signal() -> None:
    a = RulesProvider().assess_turns(TURNS[:2])
    b = RulesProvider().assess_turns(TURNS)
    merged = merge([a, b])
    assert merged["lead"]["signals"]["next_step"]["strength"] == 2
