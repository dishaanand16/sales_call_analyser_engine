import pytest
from sales_ml.nlp.pii import redact


@pytest.mark.parametrize(
    "text",
    [
        "call me on 9876543210",
        "my number is +91 98765 43210",
        "email priya.n@example.co.in please",
        "PAN is ABCDE1234F",
        "aadhaar 1234 5678 9012",
        "card 4111 1111 1111 1111",
    ],
)
def test_identifiers_are_redacted(text: str) -> None:
    out = redact(text)
    assert "[REDACTED]" in out
    assert not any(ch.isdigit() for ch in out.replace("[REDACTED]", "")) or "PAN" in text


def test_ordinary_numbers_survive() -> None:
    text = "We have 40 trucks and need it before April 2027, around 5 lakh."
    assert redact(text) == text
