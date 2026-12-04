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


def test_unknown_citation_is_flagged_without_citation_model_call():
    class CountingCompletions:
        def __init__(self):
            self.calls = 0

        def create(self, **kwargs):
            self.calls += 1
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="SUPPORTED")
                    )
                ]
            )

    completions = CountingCompletions()
    client = SimpleNamespace(
        chat=SimpleNamespace(completions=completions)
    )

    result = review_dimensions(
        client,
        "B-tree is the default choice. [S9]",
        [{"label": "S1", "text": "B-tree is the default choice."}],
    )

    assert result["evidence_support"] == "SUPPORTED"
    assert result["citation_association"] == "NEEDS_REVIEW"
    assert completions.calls == 1


def test_unknown_label_in_group_is_flagged():
    client = make_client(["SUPPORTED"])

    result = review_dimensions(
        client,
        "A claim. [S1, S9]",
        [{"label": "S1", "text": "A supporting passage."}],
    )

    assert result["citation_association"] == "NEEDS_REVIEW"


def test_known_alternate_brackets_reach_citation_review():
    client = make_client(["SUPPORTED", "SUPPORTED"])

    result = review_dimensions(
        client,
        "A claim. 【S1】",
        [{"label": "S1", "text": "A supporting passage."}],
    )

    assert result["citation_association"] == "SUPPORTED"