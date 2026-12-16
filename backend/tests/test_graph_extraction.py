import json
from types import SimpleNamespace

import pytest

from app.graph_extraction import extract_relationships


PASSAGE = "PostgreSQL uses indexes to speed up queries."

VALID_RELATION = {
    "source_name": "PostgreSQL",
    "source_type": "technology",
    "relation_type": "USES",
    "target_name": "indexes",
    "target_type": "concept",
    "evidence": PASSAGE,
}


class FakeClient:
    def __init__(self, content):
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **kwargs: SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(content=content)
                        )
                    ]
                )
            )
        )


def response(relationships):
    return FakeClient(
        json.dumps({"relationships": relationships})
    )


def test_extracts_a_supported_candidate():
    result = extract_relationships(response([VALID_RELATION]), PASSAGE)

    assert result == [VALID_RELATION]


def test_allows_no_relationships():
    assert extract_relationships(response([]), PASSAGE) == []


def test_rejects_evidence_not_in_passage():
    invalid = {**VALID_RELATION, "evidence": "Invented evidence."}

    with pytest.raises(ValueError, match="Evidence quote"):
        extract_relationships(response([invalid]), PASSAGE)


def test_rejects_entity_not_in_passage():
    invalid = {**VALID_RELATION, "target_name": "Redis"}

    with pytest.raises(ValueError, match="Entity name"):
        extract_relationships(response([invalid]), PASSAGE)


def test_rejects_unknown_relationship_type():
    invalid = {**VALID_RELATION, "relation_type": "INVENTED"}

    with pytest.raises(ValueError, match="Unsupported relation type"):
        extract_relationships(response([invalid]), PASSAGE)


def test_rejects_malformed_json():
    with pytest.raises(ValueError, match="Invalid graph extraction"):
        extract_relationships(FakeClient("not json"), PASSAGE)