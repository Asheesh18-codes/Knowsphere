from types import SimpleNamespace

from app.answer_service import generate_answer,extract_citation_labels


class FakeCompletions:
    def create(self, **kwargs):
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="Indexes can speed up reads. [S1]"
                    )
                )
            ]
        )


def test_maps_citation_to_retrieved_source():
    client = SimpleNamespace(
        chat=SimpleNamespace(completions=FakeCompletions())
    )
    results = [
        {
            "chunk_id": "chunk-1",
            "filename": "indexing.md",
            "heading": "Purpose",
            "text": "Indexes can speed up selected reads.",
            "score": 0.9,
        }
    ]

    output = generate_answer(client, "Why use an index?", results)

    assert "[S1]" in output["answer"]
    assert output["sources"][0]["chunk_id"] == "chunk-1"
    assert output["citation_warning"] is None


def test_returns_message_when_no_passages_are_available():
    output = generate_answer(None, "A question", [])

    assert "could not find" in output["answer"]
    assert output["sources"] == []


class FakeCompletions:
    def create(self, **kwargs):
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="Indexes can speed up reads. [S1]"
                    ),
                    finish_reason="stop",
                )
            ]
        )


def test_extracts_individual_and_grouped_citations():
    answer = "First claim [S1]. Second claim [S2, S3]. Another [S1][S4]."

    assert extract_citation_labels(answer) == {"S1", "S2", "S3", "S4"}


def test_ignores_non_citation_brackets():
    answer = "An ordinary [example] and a valid citation [S1]."

    assert extract_citation_labels(answer) == {"S1"}


def test_warns_when_group_contains_unknown_citation():
    class FakeGroupedCompletions:
        def create(self, **kwargs):
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content="A supported claim. [S1, S9]"
                        ),
                        finish_reason="stop",
                    )
                ]
            )

    client = SimpleNamespace(
        chat=SimpleNamespace(completions=FakeGroupedCompletions())
    )
    results = [
        {
            "chunk_id": "chunk-1",
            "filename": "indexing.md",
            "heading": "Purpose",
            "text": "Indexes can speed up selected reads.",
            "score": 0.9,
        }
    ]

    output = generate_answer(client, "Why use an index?", results)

    assert output["citation_warning"] is not None
    assert "S9" in output["citation_warning"]


def test_accepts_group_when_all_labels_exist():
    class FakeGroupedCompletions:
        def create(self, **kwargs):
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content="A claim using two sources. [S1, S2]"
                        ),
                        finish_reason="stop",
                    )
                ]
            )

    client = SimpleNamespace(
        chat=SimpleNamespace(completions=FakeGroupedCompletions())
    )
    results = [
        {
            "chunk_id": "chunk-1",
            "filename": "first.md",
            "heading": "First",
            "text": "First passage.",
            "score": 0.9,
        },
        {
            "chunk_id": "chunk-2",
            "filename": "second.md",
            "heading": "Second",
            "text": "Second passage.",
            "score": 0.8,
        },
    ]

    output = generate_answer(client, "A question", results)

    assert output["citation_warning"] is None