from types import SimpleNamespace

import pytest

from app.grounding_dimensions import review_dimensions


class FakeCompletions:
    def __init__(self, replies):
        self.replies = iter(replies)

    def create(self, **kwargs):
        reply = next(self.replies)
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=reply)
                )
            ]
        )


def make_client(replies):
    return SimpleNamespace(
        chat=SimpleNamespace(
            completions=FakeCompletions(replies)
        )
    )


def test_returns_two_separate_verdicts():
    client = make_client(["SUPPORTED", "NEEDS_REVIEW"])

    result = review_dimensions(
        client,
        "A claim. [S1]",
        [{"label": "S1", "text": "A passage."}],
    )

    assert result == {
        "evidence_support": "SUPPORTED",
        "citation_association": "NEEDS_REVIEW",
    }


def test_rejects_empty_answer():
    with pytest.raises(ValueError, match="cannot be empty"):
        review_dimensions(make_client([]), " ", [])


def test_rejects_missing_passages():
    with pytest.raises(ValueError, match="requires returned passages"):
        review_dimensions(make_client([]), "A claim.", [])