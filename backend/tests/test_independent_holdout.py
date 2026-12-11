from pathlib import Path

from evaluate_independent_holdout import HOLDOUT, corpus_hash, load_dataset


def test_frozen_cases_cover_required_behaviours_and_expected_sections_exist():
    data=load_dataset()
    cases=data['cases']
    assert {c['category'] for c in cases}=={'answerable','unanswerable','ambiguous','follow_up','multi_document'}
    for case in cases:
        for section in case['expected_sections']:
            document=(HOLDOUT/'documents'/section['filename']).read_text(encoding='utf-8')
            assert '\n## '+section['heading']+'\n' in document
        if case['category']=='multi_document':
            assert len({s['filename'] for s in case['expected_sections']})>=2


def test_corpus_fingerprint_is_stable_and_sensitive_to_all_documents():
    names=load_dataset()['allowed_filenames']
    assert corpus_hash(names)==corpus_hash(list(reversed(names)))
    assert corpus_hash(names)!=corpus_hash(names[:-1])


def test_inconsistent_labels_are_rejected():
    import copy
    import pytest
    from evaluate_independent_holdout import validate_dataset
    data=load_dataset()
    mutations=[
        lambda d: d['cases'][0].update(expected_status='insufficient_evidence'),
        lambda d: d['cases'][0].update(expected_sections=[]),
        lambda d: d['cases'][0].update(category='unknown'),
        lambda d: d['cases'][0].update(id=''),
        lambda d: d['cases'][0]['expected_sections'].append(d['cases'][0]['expected_sections'][0]),
        lambda d: next(c for c in d['cases'] if c['category']=='unanswerable').update(expected_sections=d['cases'][0]['expected_sections']),
        lambda d: next(c for c in d['cases'] if c['category']=='follow_up').update(setup_question='  '),
        lambda d: next(c for c in d['cases'] if c['category']=='multi_document').update(expected_sections=d['cases'][0]['expected_sections']),
    ]
    for mutate in mutations:
        changed=copy.deepcopy(data)
        mutate(changed)
        with pytest.raises(ValueError):
            validate_dataset(changed)


def test_exit_code_fails_errors_missing_cases_and_status_mismatch():
    from evaluate_independent_holdout import evaluation_exit_code
    def case(ident, **changes):
        row={'id':ident,'outcome':'completed','score':{'status_match':True,'scope_violations':[]}}
        row.update(changes)
        return row
    expected=['a','b']
    assert evaluation_exit_code({'cases':[case('a'),case('b')]},expected)==0
    assert evaluation_exit_code({'cases':[case('a')]},expected)==1
    assert evaluation_exit_code({'cases':[case('a'),case('a')]},expected)==1
    assert evaluation_exit_code({'cases':[case('a'),case('b',outcome='error')]},expected)==1
    assert evaluation_exit_code({'cases':[case('a'),case('b',score={'status_match':False,'scope_violations':[]})]},expected)==1
    assert evaluation_exit_code({'cases':[case('a'),case('b',score={'status_match':True,'scope_violations':['other.md']})]},expected)==1


def test_saved_run_passes_operational_checks():
    import json
    from evaluate_independent_holdout import evaluation_exit_code
    data=load_dataset()
    report=json.loads((HOLDOUT/'results.json').read_text(encoding='utf-8'))
    assert evaluation_exit_code(report,[case['id'] for case in data['cases']])==0
