import json
from types import SimpleNamespace

from app.answer_service import generate_answer
from evaluate_end_to_end import api_failure, instrument_stage


RESULT = {'chunk_id':'id', 'filename':'guide.md', 'heading':'Section', 'text':'A supported fact.', 'score':.9}


def client_with(*outcomes):
    responses = iter(outcomes)
    calls = []
    def create(**kwargs):
        calls.append(kwargs)
        value = next(responses)
        if isinstance(value, Exception):
            raise value
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=value))])
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))), calls


def payload(answer, status='answered'):
    return json.dumps({'status':status, 'answer':answer})


def test_missing_citation_gets_one_regeneration_using_original_passages():
    client, calls = client_with(payload('A supported fact.'), payload('A supported fact [S1].'))
    result = generate_answer(client, 'Question?', [RESULT])
    assert result['answer'] == 'A supported fact [S1].'
    assert result['citation_warning'] is None
    assert len(calls) == 2
    assert 'A supported fact.' in calls[1]['messages'][1]['content']


def test_partial_citations_request_regeneration():
    client, calls = client_with(payload('First claim.\n\nSecond claim [S1].'), payload('First claim [S1].\n\nSecond claim [S1].'))
    result = generate_answer(client, 'Question?', [RESULT])
    assert len(calls) == 2
    assert result['citation_warning'] is None


def test_invalid_retry_does_not_invent_citation_or_hide_warning():
    client, calls = client_with(payload('A supported fact.'), payload('A claim [S9].'))
    result = generate_answer(client, 'Question?', [RESULT])
    assert len(calls) == 2
    assert result['answer'] == 'A supported fact.'
    assert result['citation_warning']


def test_bad_retry_is_safe_and_preserves_original():
    client, _ = client_with(payload('A fact.'), 'not JSON')
    result = generate_answer(client, 'Question?', [RESULT])
    assert result['answer'] == 'A fact.'
    assert result['citation_warning']


def test_valid_answer_does_not_retry():
    client, calls = client_with(payload('A fact [S1].'))
    assert generate_answer(client, 'Question?', [RESULT])['citation_warning'] is None
    assert len(calls) == 1


def test_failure_diagnostics_keep_type_and_stage_without_sensitive_details():
    failures=[]
    def fail():
        raise ValueError('private provider content')
    try:
        instrument_stage(fail, 'assess_evidence', failures)()
    except ValueError:
        pass
    response = SimpleNamespace(status_code=502)
    assert api_failure(response,failures) == {'http_status':502,'stages':[{'stage':'assess_evidence','exception_type':'ValueError'}]}
    assert 'private' not in str(failures)


def test_evidence_assessment_retries_invalid_output_without_guessing():
    from app.answer_service import assess_evidence
    client, calls = client_with('invalid', 'SUFFICIENT')
    assert assess_evidence(client, 'Question?', [{'text':'A passage'}]) == 'SUFFICIENT'
    assert len(calls) == 2
    assert calls[1]['max_completion_tokens'] > calls[0]['max_completion_tokens']


def test_evidence_assessment_still_fails_closed_after_invalid_retry():
    from app.answer_service import assess_evidence
    import pytest
    client, calls = client_with('invalid', 'also invalid')
    with pytest.raises(ValueError):
        assess_evidence(client, 'Question?', [{'text':'A passage'}])
    assert len(calls) == 2


def test_regenerated_answer_accepts_same_status_aliases_as_initial_answer():
    client, calls = client_with(payload('Stream'), payload('Stream [S1]', 'answer'))
    result = generate_answer(client, 'Question?', [RESULT])
    assert len(calls) == 2
    assert result['answer'] == 'Stream [S1]'
    assert result['citation_warning'] is None
