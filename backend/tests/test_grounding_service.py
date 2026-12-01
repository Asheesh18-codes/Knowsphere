from types import SimpleNamespace

import pytest

from app.grounding_service import review_grounding


class FakeCompletions:
    def __init__(self, verdict):
        self.verdict = verdict
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=self.verdict)
                )
            ]
        )


def make_client(verdict):
    completions = FakeCompletions(verdict)
    client = SimpleNamespace(
        chat=SimpleNamespace(completions=completions)
    )
    return client, completions


def test_returns_supported_verdict():
    client, completions = make_client("SUPPORTED")
    sources = [{"label": "S1", "text": "B-tree is the default choice."}]

    result = review_grounding(
        client,
        "B-tree is the default choice. [S1]",
        sources,
    )

    assert result == "SUPPORTED"
    assert "B-tree is the default choice." in (
        completions.calls[0]["messages"][1]["content"]
    )


def test_unknown_citation_needs_review_without_calling_model():
    client, completions = make_client("SUPPORTED")
    sources = [{"label": "S1", "text": "A passage."}]

    result = review_grounding(client, "A claim. [S9]", sources)

    assert result == "NEEDS_REVIEW"
    assert completions.calls == []


def test_rejects_unexpected_verdict():
    client, _ = make_client("Maybe")
    sources = [{"label": "S1", "text": "A passage."}]

    with pytest.raises(ValueError, match="unexpected response"):
        review_grounding(client, "A claim. [S1]", sources)


def test_rejects_empty_answer():
    client, _ = make_client("SUPPORTED")

    with pytest.raises(ValueError, match="cannot be empty"):
        review_grounding(client, " ", [])