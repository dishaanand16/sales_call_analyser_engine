import pytest
from evaluation import agreement, eval_asr, eval_diarization, eval_extraction

from tests.helpers import seg


def test_wer_normalises_case_and_punctuation_and_reports_numbers() -> None:
    r = eval_asr.score(
        ["We have 40 trucks.", "Send the proposal"], ["we have 14 trucks", "send the proposal"]
    )
    assert r["wer"] == pytest.approx(1 / 7, abs=1e-3)
    assert r["number_wer"] == 1.0


def test_der_perfect_and_confused() -> None:
    ref = [seg(0, 5, "A"), seg(5, 10, "B")]
    assert eval_diarization.score(ref, [seg(0, 5, "x"), seg(5, 10, "y")])["der"] == 0
    assert eval_diarization.score(ref, [seg(0, 10, "x")])["confusion"] > 0.4


def test_rttm_round_trip(tmp_path) -> None:  # type: ignore[no-untyped-def]
    path = tmp_path / "a.rttm"
    path.write_text(eval_diarization.write_rttm([seg(1, 2.5, "A")], "call"), encoding="utf-8")
    assert eval_diarization.read_rttm(path) == [seg(1, 2.5, "A")]


def test_extraction_precision_recall() -> None:
    labels = [
        {"call": "1", "signals": {"budget": True}},
        {"call": "2", "signals": {"budget": False}},
    ]
    preds = [{"call": "1", "signals": {"budget": True}}, {"call": "2", "signals": {"budget": True}}]
    b = eval_extraction.score(labels, preds)["budget"]
    assert b["precision"] == 0.5 and b["recall"] == 1.0


def test_weighted_kappa() -> None:
    assert agreement.weighted_kappa([1, 2, 3], [1, 2, 3], [1, 2, 3, 4, 5]) == 1.0
    assert agreement.weighted_kappa([1, 5], [5, 1], [1, 2, 3, 4, 5]) < 0
