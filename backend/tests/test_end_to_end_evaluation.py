import json
from pathlib import Path

import pytest

from evaluate_end_to_end import make_summary, score, validate_dataset


def dataset():
    return json.loads((Path(__file__).resolve().parents[2] / 'evaluation' / 'end_to_end_cases.json').read_text(encoding='utf-8'))


def test_cases_cover_required_categories_and_have_valid_labels():
    data=validate_dataset(dataset())
    assert len(data['cases']) == 34
    assert {c['category'] for c in data['cases']} == {'answerable', 'unanswerable', 'ambiguous', 'follow_up', 'multi_document'}


def test_duplicate_case_id_is_rejected():
    data=dataset()
    data['cases'][1]['id']=data['cases'][0]['id']
    with pytest.raises(ValueError, match='unique'):
        validate_dataset(data)


def test_scoring_checks_citations_and_scope_without_claiming_entailment():
    case=dataset()['cases'][0]
    source={'label':'S1','filename':case['expected_sections'][0]['filename'],'heading':case['expected_sections'][0]['heading']}
    result=score(case, {'status':'answered','answer':'A fact [S2].','sources':[source]}, [source['filename']])
    assert result['status_match'] and result['all_expected_found']
    assert result['unknown_labels']==['S2']
    result=score(case, {'status':'answered','answer':'An unsupported statement.','sources':[source]}, [])
    assert result['missing_citation'] and result['scope_violations']==[source['filename']]


def test_failed_requests_are_errors_not_successful_abstentions():
    summary=make_summary([{'category':'unanswerable','outcome':'error'}, {'category':'unanswerable','outcome':'completed','score':{'status_match':True,'all_expected_found':None,'unknown_labels':[],'missing_citation':False,'citation_warning':None}}])
    assert summary['unanswerable']['errors']==1
    assert summary['unanswerable']['completed']==1
    assert summary['unanswerable']['status_matches']==1
