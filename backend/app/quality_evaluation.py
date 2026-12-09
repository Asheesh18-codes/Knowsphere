"""Deterministic metrics and labelled citation controls for quality evaluation."""
import hashlib
import json
from types import SimpleNamespace

from app.answer_service import extract_citation_labels, generate_answer, normalize_citations
from app.citation_placement import find_uncited_units


def validate_cases(cases):
    ids = set()
    if not isinstance(cases, list) or not cases:
        raise ValueError('The evaluation set must contain cases.')
    for case in cases:
        case_id = case.get('id')
        if not isinstance(case_id, str) or not case_id.strip() or case_id in ids:
            raise ValueError('Case IDs must be non-empty and unique.')
        ids.add(case_id)
        if not isinstance(case.get('question'), str) or not case['question'].strip():
            raise ValueError(f'{case_id}: question is missing.')
        if not isinstance(case.get('answerable'), bool):
            raise ValueError(f'{case_id}: answerable must be a boolean.')
        if not isinstance(case.get('expected_key_points'), str) or not case['expected_key_points'].strip():
            raise ValueError(f'{case_id}: expected key points are missing.')
        if case.get('expected_behavior') != ('answer' if case['answerable'] else 'abstain'):
            raise ValueError(f'{case_id}: expected behavior must match answerability.')
        expected = case.get('expected_sections')
        if not isinstance(expected, list) or any(not isinstance(s, dict) or not s.get('filename') or not s.get('heading') for s in expected):
            raise ValueError(f'{case_id}: invalid expected sections.')
        if bool(expected) != case['answerable']:
            raise ValueError(f'{case_id}: answerable cases need labelled sections; negative cases must not have them.')
        scope = case.get('scope')
        if scope is not None and (not isinstance(scope, list) or not scope or any(not isinstance(x, str) or not x for x in scope) or len(set(scope)) != len(scope)):
            raise ValueError(f'{case_id}: scope must be a non-empty list of unique filenames.')
        if scope and any(item['filename'] not in scope for item in expected):
            raise ValueError(f'{case_id}: expected evidence lies outside its scope.')
    return cases


def score_retrieval(case, results):
    expected = {(s['filename'], s['heading']) for s in case['expected_sections']}
    returned = [(r['filename'], r['heading']) for r in results]
    scope = case.get('scope')
    leaks = sorted({r['filename'] for r in results if scope is not None and r['filename'] not in scope})
    ranks = [i for i, item in enumerate(returned, 1) if item in expected]
    found = expected.intersection(returned)
    return {
        'id': case['id'], 'answerable': case['answerable'], 'scope': scope,
        'hit': bool(ranks) if case['answerable'] else None,
        'first_relevant_rank': min(ranks) if ranks else None,
        'all_expected_found': expected.issubset(found) if case['answerable'] else None,
        'matched_sections': [{'filename': filename, 'heading': heading} for filename, heading in sorted(found)],
        'scope_violations': leaks,
        'results': [{'filename': r['filename'], 'heading': r['heading'], 'chunk_id': r['chunk_id'], 'score': round(float(r['score']), 6)} for r in results],
    }


def validate_controls(cases):
    if not isinstance(cases, list) or not cases:
        raise ValueError('Citation controls must not be empty.')
    seen = set()
    allowed = {'missing_citation', 'unknown_citation', 'unsupported_citation'}
    for case in cases:
        identifier = case.get('id')
        passages = case.get('passages')
        labels = case.get('supported_labels')
        issues = case.get('expected_issues')
        if not isinstance(identifier, str) or not identifier or identifier in seen:
            raise ValueError('Citation control IDs must be non-empty and unique.')
        seen.add(identifier)
        if not isinstance(case.get('answer'), str) or not case['answer'].strip():
            raise ValueError(f'{identifier}: answer is missing.')
        if not isinstance(passages, list) or any(not isinstance(p, str) or not p.strip() for p in passages):
            raise ValueError(f'{identifier}: invalid passages.')
        if not isinstance(labels, list) or any(label not in {f'S{i}' for i in range(1, len(passages) + 1)} for label in labels):
            raise ValueError(f'{identifier}: supporting labels must refer to supplied passages.')
        if not isinstance(issues, list) or any(issue not in allowed for issue in issues):
            raise ValueError(f'{identifier}: invalid expected issues.')
        if not passages and case.get('expected_abstention') is not True:
            raise ValueError(f'{identifier}: empty passage controls must expect abstention.')
        if passages and case.get('expected_abstention', False):
            raise ValueError(f'{identifier}: abstention control must have no passages.')
    return cases


def evaluate_citation_control(case):
    """Compare a single labelled claim with its human-annotated supporting sources.

    This is a fixture check, not an entailment detector for arbitrary answers.
    """
    passages = case['passages']
    results = [dict(chunk_id=f'control-{i}', filename='control.md', heading=f'Passage {i}', text=text, score=1.0) for i, text in enumerate(passages, 1)]
    calls = []
    def create(**_kwargs):
        calls.append(True)
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop', message=SimpleNamespace(content=json.dumps({'status':'answered','answer':case['answer']})))])
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    output = generate_answer(client, 'Control question', results)
    answer = normalize_citations(output['answer'])
    labels = extract_citation_labels(answer)
    available = {s['label'] for s in output['sources']}
    issues = set()
    abstained = not passages and answer == 'I could not find any passages to answer this question.' and not calls
    if find_uncited_units(answer) and not abstained:
        issues.add('missing_citation')
    if labels - available:
        issues.add('unknown_citation')
    valid_labels = labels & available
    # Human labels apply only to this single-claim control, never arbitrary answers.
    if valid_labels and not valid_labels.intersection(case['supported_labels']):
        issues.add('unsupported_citation')
    expected = set(case['expected_issues'])
    return {'id': case['id'], 'issues': sorted(issues), 'expected_issues': sorted(expected), 'abstained': abstained, 'passed': issues == expected and abstained == case.get('expected_abstention', False), 'warning': output['citation_warning']}


def audit_reviewed_answers(cases):
    """Describe citation structure and previously assigned human support labels.

    Human labels are historical observations; they are not inferred from the
    structural warnings or a fresh assessment of the current model.
    """
    if not isinstance(cases, list) or not cases:
        raise ValueError('Reviewed answers must not be empty.')
    outcomes = []
    seen = set()
    for case in cases:
        identifier = case.get('case_id')
        label = case.get('expected')
        if not isinstance(identifier, str) or not identifier or identifier in seen:
            raise ValueError('Reviewed answer IDs must be non-empty and unique.')
        seen.add(identifier)
        if label not in {'SUPPORTED', 'NEEDS_REVIEW', 'BORDERLINE', 'ABSTENTION'}:
            raise ValueError(f'{identifier}: invalid human review label.')
        answer, sources = case.get('answer'), case.get('sources')
        if not isinstance(answer, str) or not answer.strip() or not isinstance(sources, list):
            raise ValueError(f'{identifier}: invalid answer or sources.')
        source_labels = [source.get('label') for source in sources if isinstance(source, dict)]
        if len(source_labels) != len(sources) or any(not isinstance(x, str) or not x for x in source_labels) or len(set(source_labels)) != len(source_labels):
            raise ValueError(f'{identifier}: invalid source labels.')
        labels = extract_citation_labels(normalize_citations(answer))
        unknown = sorted(labels - set(source_labels))
        uncited = find_uncited_units(answer) if label != 'ABSTENTION' else []
        # Fingerprints preserve per-unit identity without putting answer text in reports.
        unit_fingerprints = sorted(hashlib.sha256(unit.encode('utf-8')).hexdigest() for unit in uncited)
        outcomes.append({'id': identifier, 'historical_human_label': label, 'unknown_labels': unknown, 'uncited_units': len(uncited), 'uncited_unit_fingerprints': unit_fingerprints})
    return outcomes


def summarize(results, controls):
    answerable = [r for r in results if r['answerable']]
    if not answerable:
        raise ValueError('At least one answerable evaluation case is required.')
    n = len(answerable)
    return {
        'answerable_cases': n,
        'negative_cases': len(results) - n,
        'hit_at_k': sum(r['hit'] for r in answerable) / n,
        'rank1': sum(r['first_relevant_rank'] == 1 for r in answerable) / n,
        'mrr_at_k': sum(1 / r['first_relevant_rank'] if r['first_relevant_rank'] else 0 for r in answerable) / n,
        'all_expected_at_k': sum(r['all_expected_found'] for r in answerable) / n,
        'scope_violations': sum(bool(r['scope_violations']) for r in results),
        'citation_controls_passed': sum(c['passed'] for c in controls),
        'citation_controls_total': len(controls),
    }
