from types import SimpleNamespace
import pytest
from app.answer_service import assess_evidence, generate_answer
from evaluate_evidence import load_cases, evaluate


def client_returning(value):
    def create(**kwargs):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=value), finish_reason='stop')])
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def test_empty_results_abstain_without_model_call():
    assert assess_evidence(None, 'What is the evidence?', []) == 'INSUFFICIENT'
    assert generate_answer(None, 'Question?', [])['status'] == 'insufficient_evidence'


@pytest.mark.parametrize('decision', ['SUFFICIENT','INSUFFICIENT'])
def test_valid_decision_is_parsed(decision):
    assert assess_evidence(client_returning(decision.lower()), 'Question?', [{'text':'A passage'}]) == decision


def test_invalid_model_response_fails_closed():
    with pytest.raises(ValueError):
        assess_evidence(client_returning('maybe'), 'Question?', [{'text':'A passage'}])


def test_generator_can_abstain_after_sufficiency_check():
    result = {'chunk_id':'id','filename':'notes.md','heading':'Heading','text':'Passage','score':.8}
    answer = generate_answer(client_returning('{\"status\":\"insufficient_evidence\",\"answer\":\"Not enough evidence.\"}'), 'Question?', [result])
    assert answer['status'] == 'insufficient_evidence'
    assert answer['citation_warning'] is None
    assert answer['sources'][0]['filename'] == 'notes.md'


def test_evaluation_cases_and_report_count_errors_and_mistakes():
    cases = load_cases()
    assert any(c['expected']=='INSUFFICIENT' and c['passages'] for c in cases)
    assert any(c['expected']=='SUFFICIENT' and len(c['passages']) > 1 for c in cases)
    report = evaluate(cases, client_returning('SUFFICIENT'))
    assert report['total'] == len(cases)
    assert report['missed_abstention'] > 0
    assert report['errors'] == 0
    report = evaluate(cases, client_returning('unexpected'))
    assert report['errors'] == sum(bool(c['passages']) for c in cases)


@pytest.mark.parametrize('status,text', [('answered','Redis uses memory [S1].'), ('clarification_needed','What is your workload?'), ('insufficient_evidence','The passages do not say.')])
def test_structured_answer_status_is_preserved(status, text):
    import json
    result = {'chunk_id':'id','filename':'notes.md','heading':'Heading','text':'Passage','score':.8}
    response=generate_answer(client_returning(json.dumps({'status':status,'answer':text})), 'Question?', [result])
    assert response['status'] == status
    assert response['answer'] == text
    if status != 'answered':
        assert response['citation_warning'] is None


@pytest.mark.parametrize('payload', ['Could you clarify?', '{"status":"unknown","answer":"Text"}', '{"status":"answered","answer":""}', 'not json'])
def test_unstructured_or_invalid_answer_fails_closed(payload):
    result = {'chunk_id':'id','filename':'notes.md','heading':'Heading','text':'Passage','score':.8}
    with pytest.raises(ValueError):
        generate_answer(client_returning(payload), 'Question?', [result])


@pytest.mark.parametrize('alias,expected', [('answer','answered'), ('clarification','clarification_needed'), ('insufficient','insufficient_evidence')])
def test_supported_status_aliases_are_normalized(alias, expected):
    import json
    result={'chunk_id':'id','filename':'notes.md','heading':'Heading','text':'Passage','score':.8}
    output=generate_answer(client_returning(json.dumps({'status':alias,'answer':'Example'})), 'Question?', [result])
    assert output['status'] == expected
