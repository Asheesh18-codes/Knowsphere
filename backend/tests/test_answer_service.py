from types import SimpleNamespace

from app.answer_service import generate_answer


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