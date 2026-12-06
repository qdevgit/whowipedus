import pytest

pytest.importorskip("anthropic")

from anthropic.types.beta import BetaFallbackBlock, BetaTextBlock

from whowipedus.analyzers.claude import reply_text


def text(value: str) -> BetaTextBlock:
    return BetaTextBlock(type="text", text=value, citations=None)


def test_joins_text_blocks() -> None:
    assert reply_text([text("one"), text("two")]) == "one\n\ntwo"


def test_drops_partial_text_of_a_model_that_declined() -> None:
    fallback = BetaFallbackBlock.model_construct(type="fallback")

    assert reply_text([text("partial"), fallback, text("full answer")]) == "full answer"
