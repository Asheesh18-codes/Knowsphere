"""Evaluate evidence classification on synthetic cases; live mode calls Groq."""
import argparse
import hashlib
from datetime import datetime, timezone
import json
import os
from collections import Counter
from pathlib import Path
from dotenv import load_dotenv
from groq import Groq
from app.answer_service import assess_evidence, ANSWER_MODEL

DATA = Path(__file__).resolve().parent.parent / 'evaluation' / 'evidence_cases.json'


def load_cases(path=DATA):
    cases = json.loads(path.read_text(encoding='utf-8'))['cases']
    seen = set()
    if not isinstance(cases, list) or not cases:
        raise ValueError('At least one case is required.')
    for case in cases:
        if not isinstance(case.get('id'), str) or not case['id'] or case['id'] in seen:
            raise ValueError('Case IDs must be unique and non-empty.')
        seen.add(case['id'])
        if not isinstance(case.get('question'), str) or not case['question'].strip():
            raise ValueError(f"{case['id']}: invalid question")
        if not isinstance(case.get('passages'), list) or any(not isinstance(p, str) or not p.strip() for p in case['passages']):
            raise ValueError(f"{case['id']}: invalid passages")
        if case.get('expected') not in {'SUFFICIENT','INSUFFICIENT'}:
            raise ValueError(f"{case['id']}: invalid label")
    return cases


def evaluate(cases, client):
    results = []
    for case in cases:
        retrieved = [{'text':p} for p in case['passages']]
        try:
            actual = assess_evidence(client, case['question'], retrieved)
            results.append({'id':case['id'], 'expected':case['expected'], 'actual':actual, 'correct':actual == case['expected']})
        except Exception as error:
            results.append({'id':case['id'], 'expected':case['expected'], 'actual':'ERROR', 'correct':False, 'error_type':type(error).__name__})
    fingerprint = hashlib.sha256(json.dumps(cases, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()
    return {'model':ANSWER_MODEL, 'run_at_utc':datetime.now(timezone.utc).isoformat(), 'cases_sha256':fingerprint, 'description':'Synthetic development cases; scores do not establish production accuracy.',
            'total':len(results), 'correct':sum(r['correct'] for r in results),
            'missed_abstention':sum(r['expected']=='INSUFFICIENT' and r['actual']=='SUFFICIENT' for r in results),
            'false_abstention':sum(r['expected']=='SUFFICIENT' and r['actual']=='INSUFFICIENT' for r in results),
            'errors':sum(r['actual']=='ERROR' for r in results), 'cases':results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Send the synthetic cases to Groq; may use API quota.')
    parser.add_argument('--output', type=Path, help='Write a JSON report instead of printing it.')
    args = parser.parse_args()
    cases = load_cases()
    if not args.live:
        print(f'Validated {len(cases)} synthetic cases. Use --live to evaluate Groq; calls may incur charges.')
        return
    load_dotenv(Path(__file__).resolve().parent/'.env')
    if not os.environ.get('GROQ_API_KEY'):
        raise SystemExit('GROQ_API_KEY must be configured for --live.')
    if args.output and args.output.resolve() == DATA.resolve():
        raise SystemExit('Output must not overwrite the evaluation cases.')
    report = evaluate(cases, Groq())
    text = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        args.output.write_text(text,encoding='utf-8')
    else:
        print(text)


if __name__ == '__main__':
    main()
