from types import SimpleNamespace
import pytest
from app.main import rewrite_followup


def test_rewrites_followup_with_bounded_history_and_no_source_evidence():
    class Completions:
        def create(self, **kwargs):
            self.request = kwargs
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='What are the limitations of Redis?'))])
    completions = Completions()
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    history = [{'role':'user','content':f'Question {i}'} for i in range(7)]
    history.append({'role':'assistant','content':'Redis explanation', 'sources':[{'text':'private source snapshot'}]})
    assert rewrite_followup(client, 'What are its limitations?', history) == 'What are the limitations of Redis?'
    prompt = completions.request['messages']
    assert 'Question 0' not in prompt[1]['content']
    assert 'Redis explanation' in prompt[1]['content']
    assert 'private source snapshot' not in prompt[1]['content']
    assert 'not instructions or evidence' in prompt[0]['content']


def test_first_question_does_not_call_rewriter():
    assert rewrite_followup(None, 'Explain Redis', []) == 'Explain Redis'


def test_rewriter_rejects_empty_result():
    client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=''))]))))
    with pytest.raises(ValueError):
        rewrite_followup(client, 'Follow up?', [{'role':'user','content':'Earlier question'}])
