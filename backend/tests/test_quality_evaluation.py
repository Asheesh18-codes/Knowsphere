import json
from copy import deepcopy
from pathlib import Path

import pytest

from app.quality_evaluation import audit_reviewed_answers, evaluate_citation_control, score_retrieval, summarize, validate_cases, validate_controls
from evaluate_quality import compare_baseline, has_regression

ROOT = Path(__file__).resolve().parents[2]


def test_committed_sets_are_valid_and_controls_match_annotations():
    cases = json.loads((ROOT / 'evaluation/quality_retrieval_cases.json').read_text(encoding='utf-8'))['cases']
    controls = json.loads((ROOT / 'evaluation/quality_citation_controls.json').read_text(encoding='utf-8'))['cases']
    validate_cases(cases)
    validate_controls(controls)
    assert all(case.get('expected_key_points') and case.get('expected_behavior') in {'answer', 'abstain'} for case in cases)
    assert any(case['scope'] for case in cases)
    assert any(not case['answerable'] for case in cases)
    outcomes = [evaluate_citation_control(case) for case in controls]
    assert all(outcome['passed'] for outcome in outcomes)
    assert {issue for control in controls for issue in control['expected_issues']} == {'missing_citation', 'unknown_citation', 'unsupported_citation'}


def test_ranks_all_labels_scope_and_negative_cases():
    case = {'id': 'x', 'question': 'q', 'answerable': True, 'scope': ['a.md'], 'expected_sections': [{'filename': 'a.md', 'heading': 'one'}, {'filename': 'a.md', 'heading': 'two'}]}
    results = [dict(filename='other.md', heading='no', chunk_id='1', score=.9), dict(filename='a.md', heading='two', chunk_id='2', score=.8)]
    scored = score_retrieval(case, results)
    assert scored['first_relevant_rank'] == 2
    assert scored['hit'] and not scored['all_expected_found']
    assert scored['matched_sections'] == [{'filename': 'a.md', 'heading': 'two'}]
    assert scored['scope_violations'] == ['other.md']
    negative = score_retrieval({'id': 'n', 'answerable': False, 'scope': None, 'expected_sections': []}, results)
    assert negative['hit'] is None and negative['all_expected_found'] is None
    summary = summarize([scored, negative], [{'passed': True}])
    assert summary['mrr_at_k'] == .5 and summary['negative_cases'] == 1 and summary['scope_violations'] == 1


def test_rejects_malformed_and_out_of_scope_labels():
    base = {'id': 'x', 'question': 'q', 'answerable': True, 'expected_key_points': 'answer', 'expected_behavior': 'answer', 'scope': ['a.md'], 'expected_sections': [{'filename': 'b.md', 'heading': 'heading'}]}
    with pytest.raises(ValueError, match='outside'):
        validate_cases([base])
    with pytest.raises(ValueError, match='unique'):
        validate_cases([{**base, 'scope': None}, {**base, 'scope': None}])
    with pytest.raises(ValueError, match='labelled'):
        validate_cases([{**base, 'scope': None, 'expected_sections': []}])


def sample_report():
    metadata = dict(dataset_sha256='dataset', controls_sha256='controls', reviewed_answers_sha256='answers', corpus_sha256='corpus', embedding_model='model', top_k=5)
    summary = dict(hit_at_k=1, rank1=.5, mrr_at_k=.75, all_expected_at_k=1, scope_violations=0, citation_controls_passed=7, citation_controls_total=7)
    retrieval = [dict(id='q1', answerable=True, first_relevant_rank=1, hit=True, all_expected_found=True, matched_sections=[{'filename':'a.md', 'heading':'first'}], scope_violations=[]), dict(id='q2', answerable=True, first_relevant_rank=2, hit=True, all_expected_found=True, matched_sections=[{'filename':'b.md', 'heading':'second'}], scope_violations=[]), dict(id='negative', answerable=False, first_relevant_rank=None, hit=None, all_expected_found=None, matched_sections=[], scope_violations=[])]
    audit = [dict(id='a1', unknown_labels=[], uncited_units=1, uncited_unit_fingerprints=['a'*64])]
    return {'metadata': metadata, 'summary': summary, 'retrieval': retrieval, 'historical_answer_audit': audit}


def test_baseline_comparison_requires_identical_context():
    current = sample_report()
    assert compare_baseline(current, current)['deltas']['hit_at_k'] == 0
    changed = deepcopy(current)
    changed['metadata']['corpus_sha256'] = 'different'
    assert not compare_baseline(current, changed)['comparable']


def test_per_question_regression_is_not_masked_by_equal_aggregates():
    baseline = sample_report()
    current = deepcopy(baseline)
    current['retrieval'][0]['first_relevant_rank'] = 2
    current['retrieval'][1]['first_relevant_rank'] = 1
    comparison = compare_baseline(current, baseline)
    assert comparison['deltas']['mrr_at_k'] == 0
    assert any(x['id'] == 'q1' and x['type'] == 'retrieval_rank' for x in comparison['regressions'])
    assert any(x['id'] == 'q2' and x['type'] == 'retrieval_rank' for x in comparison['improvements'])
    assert has_regression({**current, 'baseline_comparison': comparison})


def test_citation_regression_cannot_hide_behind_equal_counts():
    baseline = sample_report()
    current = deepcopy(baseline)
    current['historical_answer_audit'][0]['uncited_unit_fingerprints'] = ['b'*64]
    current['historical_answer_audit'][0]['unknown_labels'] = ['S9']
    comparison = compare_baseline(current, baseline)
    assert {x['type'] for x in comparison['regressions']} == {'uncited_unit', 'unknown_citation'}
    assert any(x['type'] == 'uncited_unit' for x in comparison['improvements'])
    assert has_regression({**current, 'baseline_comparison': comparison})


def test_comparison_detects_missing_sections_scope_leaks_and_improvements():
    baseline = sample_report()
    current = deepcopy(baseline)
    current['retrieval'][0].update(first_relevant_rank=None, hit=False, all_expected_found=False, matched_sections=[])
    current['retrieval'][2]['scope_violations'] = ['outside.md']
    result = compare_baseline(current, baseline)
    assert {x['type'] for x in result['regressions']} == {'retrieval_rank', 'all_expected_found', 'matched_section', 'scope_violation'}
    improvement = compare_baseline(baseline, current)
    assert not improvement['regressions'] and len(improvement['improvements']) == 4
    assert not has_regression({**baseline, 'baseline_comparison': improvement})


def test_partial_coverage_change_is_not_hidden_by_equal_counts():
    baseline = sample_report()
    baseline['retrieval'][0]['all_expected_found'] = False
    current = deepcopy(baseline)
    current['retrieval'][0]['matched_sections'] = [{'filename':'a.md', 'heading':'other'}]
    result = compare_baseline(current, baseline)
    assert result['regressions'][0]['type'] == 'matched_section'
    assert result['improvements'][0]['type'] == 'matched_section'
    assert has_regression({**current, 'baseline_comparison': result})


def test_incomplete_old_baselines_and_missing_cases_fail_closed():
    current = sample_report()
    old = deepcopy(current)
    del old['historical_answer_audit'][0]['uncited_unit_fingerprints']
    assert not compare_baseline(current, old)['comparable']
    old = deepcopy(current)
    old['retrieval'].pop()
    assert not compare_baseline(current, old)['comparable']
    old = deepcopy(current)
    old['retrieval'].append(deepcopy(old['retrieval'][0]))
    assert not compare_baseline(current, old)['comparable']
    assert has_regression({**current, 'baseline_comparison': {'comparable': False}})


def test_historical_human_labels_are_separate_from_structural_checks():
    cases = [
        {'case_id': 'h1', 'answer': 'An unsupported claim. [S1]', 'sources': [{'label': 'S1'}], 'expected': 'NEEDS_REVIEW'},
        {'case_id': 'h2', 'answer': 'A claim. [S9]', 'sources': [{'label': 'S1'}], 'expected': 'SUPPORTED'},
        {'case_id': 'h3', 'answer': 'Insufficient information.', 'sources': [], 'expected': 'ABSTENTION'},
    ]
    out = audit_reviewed_answers(cases)
    assert out[0]['historical_human_label'] == 'NEEDS_REVIEW' and not out[0]['unknown_labels']
    assert out[1]['historical_human_label'] == 'SUPPORTED' and out[1]['unknown_labels'] == ['S9']
    assert out[2]['uncited_units'] == 0
    with pytest.raises(ValueError, match='unique'):
        audit_reviewed_answers([cases[0], cases[0]])


def test_rejects_invalid_citation_control_annotations():
    case = {'id': 'c', 'answer': 'Claim [S1]', 'passages': ['Evidence'], 'supported_labels': ['S2'], 'expected_issues': []}
    with pytest.raises(ValueError, match='supporting labels'):
        validate_controls([case])
    with pytest.raises(ValueError, match='must not be empty'):
        validate_controls([])
