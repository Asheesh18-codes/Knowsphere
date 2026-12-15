import json
from types import SimpleNamespace

import pytest

from app.followup_experiment import prepare_followup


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


def test_returns_rewritten_question_and_classification():
    client = FakeClient(json.dumps({
        "question": "When does the Cedar ferry depart on Saturday?",
        "classification": "CLEAR",
    }))

    result = prepare_followup(
        client,
        "What about Saturday?",
        [{"role": "user", "content": "When does the Cedar ferry depart?"}],
    )

    assert result["classification"] == "CLEAR"
    assert result["question"] == "When does the Cedar ferry depart on Saturday?"


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "{}",
        '{"question": "", "classification": "CLEAR"}',
        '{"question": "What time?", "classification": "UNKNOWN"}',
    ],
)
def test_rejects_invalid_model_output(content):
    with pytest.raises(ValueError):
        prepare_followup(FakeClient(content), "What time?", [])