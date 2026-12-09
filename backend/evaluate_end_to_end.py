"""Run labelled live API evaluation in a rolled-back local development transaction."""
import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
from functools import wraps
import json
import os
from pathlib import Path
import time
import uuid

from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import Text, cast, create_engine, select
from sqlalchemy.engine import make_url

import app.main as main
from app.auth import WorkspaceAccess
from app.answer_service import ANSWER_MODEL, extract_citation_labels, normalize_citations
from app.citation_placement import find_uncited_units
from app.models import Document, DocumentChunk, Workspace

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / 'evaluation'
CASES = EVAL / 'end_to_end_cases.json'


def instrument_stage(function, stage, failures):
    '''Record only a safe stage and exception type, never prompts or secrets.'''
    @wraps(function)
    def wrapped(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except Exception as error:
            failures.append({'stage': stage, 'exception_type': type(error).__name__})
            raise
    return wrapped


def api_failure(response, failures):
    '''Keep safe diagnostics without recording a response body or request URL.'''
    return {'http_status': response.status_code, 'stages': list(failures)}


def validate_dataset(data):
    cases = data.get('cases')
    allowed = data.get('allowed_filenames')
    categories = {'answerable', 'unanswerable', 'ambiguous', 'follow_up', 'multi_document'}
    statuses = {'answered', 'insufficient_evidence', 'clarification_needed'}
    if not isinstance(cases, list) or not 30 <= len(cases) <= 50:
        raise ValueError('Dataset must contain 30–50 cases.')
    if not isinstance(allowed, list) or not allowed or len(allowed) != len(set(allowed)):
        raise ValueError('Dataset must define unique allowed filenames.')
    seen = set()
    for case in cases:
        ident = case.get('id')
        if not isinstance(ident, str) or not ident or ident in seen:
            raise ValueError('Case IDs must be unique and nonempty.')
        seen.add(ident)
        if case.get('category') not in categories or case.get('expected_status') not in statuses:
            raise ValueError(f'{ident}: invalid category or status.')
        if not isinstance(case.get('question'), str) or not case['question'].strip() or not isinstance(case.get('reference'), str) or not case['reference'].strip():
            raise ValueError(f'{ident}: question and reference are required.')
        expected_status = {'answerable':'answered','multi_document':'answered','follow_up':'answered','unanswerable':'insufficient_evidence','ambiguous':'clarification_needed'}[case['category']]
        if case['expected_status'] != expected_status:
            raise ValueError(f'{ident}: inconsistent category and status.')
        sections = case.get('expected_sections')
        if not isinstance(sections, list) or any(not isinstance(s, dict) or s.get('filename') not in allowed or not s.get('heading') for s in sections):
            raise ValueError(f'{ident}: invalid expected sections.')
        if (case['expected_status'] == 'answered') != bool(sections):
            raise ValueError(f'{ident}: answer cases require labelled sections.')
        if case['category'] == 'multi_document' and len({s['filename'] for s in sections}) < 2:
            raise ValueError(f'{ident}: multi-document case needs two documents.')
        if case['category'] == 'follow_up' and not case.get('setup_question'):
            raise ValueError(f'{ident}: missing setup question.')
    if {c['category'] for c in cases} != categories:
        raise ValueError('Dataset must cover all categories.')
    return data


def score(case, response, allowed):
    status = response.get('status')
    sources = response.get('sources', [])
    if not isinstance(sources, list):
        raise ValueError('Invalid source list')
    expected = {(x['filename'], x['heading']) for x in case['expected_sections']}
    returned = [(s.get('filename'), s.get('heading')) for s in sources]
    labels = extract_citation_labels(normalize_citations(response.get('answer', '')))
    available = {s.get('label') for s in sources}
    scope_leaks = sorted({s.get('filename') for s in sources if s.get('filename') not in allowed}, key=str)
    ranks = [i for i, item in enumerate(returned, 1) if item in expected]
    answered = status == 'answered'
    return {'status_match':status == case['expected_status'], 'status':status,
            'first_relevant_rank':min(ranks) if ranks else None,
            'all_expected_found':expected.issubset(set(returned)) if expected else None,
            'scope_violations':scope_leaks, 'unknown_labels':sorted(labels - available),
            'missing_citation':answered and (not labels or bool(find_uncited_units(response.get('answer','')))),
            'citation_warning':response.get('citation_warning'), 'answer':response.get('answer'), 'sources':sources}


def make_summary(rows):
    result = {}
    for category in sorted({r['category'] for r in rows}):
        group = [r for r in rows if r['category'] == category]
        completed = [r for r in group if r.get('outcome') == 'completed']
        result[category] = {'total':len(group), 'completed':len(completed),
                            'status_matches':sum(r['score']['status_match'] for r in completed),
                            'errors':len(group)-len(completed),
                            'all_expected_found':sum(r['score']['all_expected_found'] is True for r in completed),
                            'retrieval_scored':sum(r['score']['all_expected_found'] is not None for r in completed),
                            'citation_issues':sum(bool(r['score']['unknown_labels'] or r['score']['missing_citation'] or r['score']['citation_warning']) for r in completed)}
    return result


def write_report(report, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str)+'\n', encoding='utf-8')
    lines=['# End-to-end evaluation', '', f"Run UTC: {report['metadata']['run_at_utc']}", f"Dataset SHA-256: `{report['metadata']['dataset_sha256']}`", f"Corpus SHA-256: `{report['metadata']['corpus_sha256']}`", f"Answer model: `{ANSWER_MODEL}`", f"Cases attempted: {len(report['cases'])}/{report['metadata']['planned_cases']}", '', 'Development cases, not an independent holdout. The API uses a rolled-back transaction and an isolated workspace dependency; authentication is not evaluated here. Answers and citation support require human review. Citation checks only assess structure, not entailment.','', '| Category | Completed | Expected status | All labelled sections retrieved | Citation issues | Errors |','|---|---:|---:|---:|---:|---:|']
    for name, s in report['summary'].items():
        retrieval = f"{s['all_expected_found']}/{s['retrieval_scored']}" if s['retrieval_scored'] else '—'
        lines.append(f"| {name} | {s['completed']}/{s['total']} | {s['status_matches']}/{s['completed']} | {retrieval} | {s['citation_issues']} | {s['errors']} |")
    lines += ['', '## Per-question results', '', '| Case | Expected | Observed | All sections | Citation issue |', '|---|---|---|---|---|']
    for r in report['cases']:
        s=r.get('score',{})
        issue=bool(s.get('unknown_labels') or s.get('missing_citation') or s.get('citation_warning'))
        lines.append(f"| {r['id']} | {r['expected_status']} | {s.get('status',r['outcome'])} | {s.get('all_expected_found')} | {issue if s else '—'} |")
    lines += ['', 'The JSON report retains questions, reference points, answers and retrieved passages for manual factual and citation-support review. Errors are not counted as successful abstentions. No correctness or groundedness score is inferred from matching status or citation syntax.']
    output.with_suffix('.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')


def run(args):
    data=validate_dataset(json.loads(CASES.read_text(encoding='utf-8')))
    load_dotenv(Path(__file__).resolve().parent / '.env')
    url=make_url(os.environ['DATABASE_URL'])
    if url.database != 'knowsphere_dev' or url.host not in ('localhost','127.0.0.1'):
        raise ValueError('DATABASE_URL must point to the local knowsphere_dev database.')
    workspace_id=uuid.UUID(args.workspace_id)
    engine=create_engine(url, connect_args={'connect_timeout':5})
    try:
        with engine.connect() as con:
            tx=con.begin()
            class TransactionEngine:
                @contextmanager
                def begin(self):
                    with con.begin_nested():
                        yield con
                connect=begin
            wrapper=TransactionEngine()
            workspace=con.execute(select(Workspace.id, Workspace.owner_id).where(Workspace.id==workspace_id)).one()
            access=WorkspaceAccess(workspace.id, workspace.owner_id)
            rows=con.execute(select(Document.filename, DocumentChunk.heading, DocumentChunk.chunk_order, DocumentChunk.content, DocumentChunk.embedding_model, DocumentChunk.chunking_version, cast(DocumentChunk.embedding, Text)).join(DocumentChunk,Document.id==DocumentChunk.document_id).where(Document.workspace_id==workspace_id,Document.filename.in_(data['allowed_filenames']),Document.status=='ready').order_by(Document.filename,DocumentChunk.chunk_order)).all()
            found={r.filename for r in rows}
            missing=set(data['allowed_filenames'])-found
            if missing:
                raise ValueError('Missing searchable evaluation documents: '+', '.join(sorted(missing)))
            corpus_hash=hashlib.sha256(json.dumps([list(r) for r in rows],ensure_ascii=False).encode()).hexdigest()
            if not os.getenv('GROQ_API_KEY'):
                raise ValueError('GROQ_API_KEY is not configured.')
            original_engine, original_mode=main.get_database_engine,main.get_search_mode
            failures=[]
            stages=('classify_question','assess_evidence','generate_answer','rewrite_followup')
            original_stages={name:getattr(main,name) for name in stages}
            for name, function in original_stages.items():
                setattr(main,name,instrument_stage(function,name,failures))
            main.get_database_engine=lambda:wrapper
            main.get_search_mode=lambda:'postgres'
            main.app.dependency_overrides[main.get_owned_workspace]=lambda:access
            report={'metadata':{'run_at_utc':datetime.now(timezone.utc).isoformat(),'dataset_sha256':hashlib.sha256(CASES.read_bytes()).hexdigest(),'corpus_sha256':corpus_hash,'workspace_id':str(workspace_id),'answer_model':ANSWER_MODEL,'allowed_filenames':data['allowed_filenames'],'top_k':5,'planned_cases':len(data['cases']),'transaction_rolled_back':True},'cases':[],'summary':{}}
            try:
                with TestClient(main.app) as client:
                    for case in data['cases']:
                        failures.clear()
                        start=time.monotonic()
                        row={'id':case['id'],'category':case['category'],'question':case['question'],'reference':case['reference'],'expected_status':case['expected_status'],'outcome':'error'}
                        try:
                            created=client.post('/conversations')
                            created.raise_for_status()
                            conversation=created.json()['id']
                            if case.get('setup_question'):
                                setup=client.post(f'/conversations/{conversation}/ask',json={'question':case['setup_question'],'document_filenames':data['allowed_filenames']})
                                if setup.is_error:
                                    row['failure_detail']=api_failure(setup,failures)
                                setup.raise_for_status()
                                if setup.json().get('status') != 'answered':
                                    raise ValueError('Follow-up setup did not produce an answer: '+str(setup.json().get('status')))
                                row['setup_answer']=setup.json()['answer']
                            response=client.post(f'/conversations/{conversation}/ask',json={'question':case['question'],'document_filenames':data['allowed_filenames']})
                            if response.is_error:
                                row['failure_detail']=api_failure(response,failures)
                            response.raise_for_status()
                            row['score']=score(case,response.json(),data['allowed_filenames'])
                            row['outcome']='completed'
                        except Exception as error:
                            row['error']=type(error).__name__
                        row['latency_seconds']=round(time.monotonic()-start,2)
                        report['cases'].append(row)
                        report['summary']=make_summary(report['cases'])
                        write_report(report,args.output)
                        print(f"{len(report['cases'])}/{len(data['cases'])} {case['id']}: {row.get('score',{}).get('status',row['outcome'])}",flush=True)
            finally:
                main.app.dependency_overrides.pop(main.get_owned_workspace,None)
                main.get_database_engine,main.get_search_mode=original_engine,original_mode
                for name, function in original_stages.items():
                    setattr(main,name,function)
                tx.rollback()
    finally:
        engine.dispose()


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace-id',default='44444444-4444-4444-8444-444444444444')
    parser.add_argument('--output',type=Path,default=EVAL/'end_to_end_report.json')
    args=parser.parse_args()
    run(args)
