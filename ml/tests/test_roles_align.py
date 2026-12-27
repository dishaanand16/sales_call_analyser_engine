from sales_ml.context import CallContext, Word
from sales_ml.diarization.align import build_turns
from sales_ml.diarization.diarizer import _exclusive
from sales_ml.diarization.roles import map_roles

from tests.helpers import seg


def test_words_follow_the_segment_they_overlap_most() -> None:
    words = [
        Word(start=0.0, end=0.4, text="Hi"),
        Word(start=0.5, end=0.9, text="there"),
        Word(start=1.2, end=1.6, text="Hello"),
    ]
    turns = build_turns(words, [seg(0, 1.0, "A"), seg(1.1, 2.0, "B")])
    assert [(t.speaker, t.text) for t in turns] == [("A", "Hi there"), ("B", "Hello")]
    assert all(a.start <= b.start for a, b in zip(turns, turns[1:], strict=False))


def test_exclusive_segments_never_overlap() -> None:
    out = _exclusive([seg(0, 10, "A"), seg(4, 6, "B"), seg(9, 12, "B")])
    assert all(a.end <= b.start for a, b in zip(out, out[1:], strict=False))
    assert [s.speaker for s in out] == ["A", "B", "A", "B"]


def _ctx(texts: list[tuple[str, str]]) -> CallContext:
    words, t = [], 0.0
    for spk, text in texts:
        words.append(Word(start=t, end=t + 1, text=text, speaker=spk))
        t += 2
    c = CallContext(audio_path="x", work_dir=".")
    c.turns = build_turns(words, [])
    return c


def test_agent_found_from_introduction_even_when_customer_speaks_first() -> None:
    c = map_roles(
        _ctx(
            [
                ("S1", "Hello?"),
                ("S0", "Hi, this is Rahul from TrackWise."),
                ("S1", "How much does it cost?"),
            ]
        ),
        "Rahul Mehta",
    )
    assert c.role_by_speaker == {"S1": "customer", "S0": "agent"}
    assert c.role_confidence > 0.9


def test_no_cues_falls_back_to_first_speaker_with_warning() -> None:
    c = map_roles(_ctx([("S0", "Hello."), ("S1", "Hi.")]))
    assert c.role_by_speaker["S0"] == "agent"
    assert c.role_confidence == 0.5
    assert c.warnings
