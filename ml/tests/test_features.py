from sales_ml.nlp import features

from tests.helpers import ctx_with, seg, turn


def test_talk_ratio_and_monologue() -> None:
    turns = [
        turn(0, "agent", 0, 30, "a"),
        turn(1, "customer", 30, 50, "b"),
        turn(2, "agent", 50, 60, "c"),
    ]
    stats = features.talk_stats(turns, total_dur=80)
    assert stats["agent_talk_ratio"] == 0.667
    assert stats["customer_talk_ratio"] == 0.333
    assert stats["silence_ratio"] == 0.25
    assert stats["longest_monologue_s"] == 30


def test_talk_stats_with_no_speech() -> None:
    assert features.talk_stats([], 0)["agent_talk_ratio"] == 0.0


def test_interruptions_exclude_backchannels_and_customer_overlaps() -> None:
    roles = {"A": "agent", "C": "customer"}
    segments = [
        seg(0, 10, "C"),
        seg(4, 8, "A"),  # agent cuts in mid-turn for 4 s: interruption
        seg(12, 20, "C"),
        seg(15, 15.8, "A"),  # 'okay': backchannel, not counted
        seg(25, 30, "A"),
        seg(27, 32, "C"),  # customer interrupting: not the agent's
        seg(40, 50, "C"),
        seg(49.8, 55, "A"),  # overlap only 0.2 s: normal hand-over
    ]
    assert features.interruptions(segments, roles) == 1  # type: ignore[arg-type]


def test_long_pauses_ignore_silence_after_agent_question() -> None:
    turns = [
        turn(0, "agent", 0, 5, "What is your budget?"),
        turn(1, "customer", 10, 12, "Hmm, let me think."),
        turn(2, "agent", 17, 20, "Sure."),
    ]
    assert features.long_pauses(turns) == 1


def test_question_counting() -> None:
    assert features.questions("What do you use today? We can help. Is that okay?") == (2, 1)
    assert features.questions("Tell me about your fleet.") == (0, 0)


def test_fillers_counted_and_wpm() -> None:
    c = ctx_with(
        [
            turn(0, "agent", 0, 60, "um so basically " + "word " * 117),
            turn(1, "customer", 60, 70, "fine"),
        ]
    )
    f = features.compute(c)
    assert f["agent_wpm"] == 120
    assert f["filler_per_min"] == 2.0
    assert f["interruptions_by_agent"] is None
