from types import SimpleNamespace

import pytest

from app.ambiguity_service import classify_question


class FakeCompletions:
    def __init__(self, content):
        self.content = content

    def create(self, **kwargs):
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=self.content)
                )
            ]
        )


def make_client(content):
    return SimpleNamespace(
        chat=SimpleNamespace(completions=FakeCompletions(content))
    )


def test_accepts_ambiguous_classification():
    assert classify_question(
        make_client("AMBIGUOUS"),
        "What should I do about the index?",
    ) == "AMBIGUOUS"


def test_accepts_clear_classification():
    assert classify_question(
        make_client("clear"),
        "Which index is the default?",
    ) == "CLEAR"


def test_rejects_unexpected_classifier_output():
    with pytest.raises(ValueError, match="unexpected response"):
        classify_question(make_client("Maybe"), "A question")


def test_rejects_blank_question():
    with pytest.raises(ValueError, match="cannot be empty"):
        classify_question(make_client("CLEAR"), " ")