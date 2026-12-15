"""Evaluate a frozen synthetic holdout using authenticated API calls and a rollback-only test DB."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time
from unittest import result
import uuid
import threading

from app.followup_experiment import prepare_followup
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

import app.auth as auth
import app.main as main
from app.answer_service import ANSWER_MODEL
from evaluate_end_to_end import instrument_stage, api_failure, score, make_summary

ROOT=Path(__file__).resolve().parent.parent
HOLDOUT=ROOT/'evaluation'/'independent_holdout'
DATASET=HOLDOUT/'cases.json'
ORIGIN='http://localhost:3000'


def validate_dataset(data):
    """Reject inconsistent cases before any database or provider calls."""
    if not isinstance(data, dict):
        raise ValueError('Dataset must be an object')
    names=data.get('allowed_filenames')
    if (not isinstance(names, list) or not names
            or any(not isinstance(n, str) or not n or Path(n).name!=n or not n.endswith('.md') for n in names)
            or len(names)!=len(set(names))):
        raise ValueError('Invalid holdout filenames')
    cases=data.get('cases')
    if not isinstance(cases, list) or not cases:
        raise ValueError('Cases must be a non-empty list')
    expected_by_category={'answerable':'answered','follow_up':'answered',
                          'multi_document':'answered','unanswerable':'insufficient_evidence',
                          'ambiguous':'clarification_needed'}
    seen=set()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError('Each case must be an object')
        ident=case.get('id')
        if not isinstance(ident,str) or not ident.strip() or ident in seen:
            raise ValueError('Cases must have unique non-empty IDs')
        seen.add(ident)
        category=case.get('category')
        if category not in expected_by_category or case.get('expected_status')!=expected_by_category[category]:
            raise ValueError(f'{ident}: category and expected status do not match')
        if any(not isinstance(case.get(k),str) or not case[k].strip() for k in ('question','reference')):
            raise ValueError(f'{ident}: question and reference are required')
        sections=case.get('expected_sections')
        if not isinstance(sections,list) or any(not isinstance(section,dict)
                or section.get('filename') not in names
                or not isinstance(section.get('heading'),str) or not section['heading'].strip()
                for section in sections):
            raise ValueError(f'{ident}: invalid labelled evidence')
        if (case['expected_status']=='answered') != bool(sections):
            raise ValueError(f'{ident}: answered cases require evidence; other cases must not label evidence')
        pairs=[(section['filename'],section['heading']) for section in sections]
        if len(pairs)!=len(set(pairs)):
            raise ValueError(f'{ident}: duplicate labelled evidence')
        if category=='multi_document' and len({section['filename'] for section in sections})<2:
            raise ValueError(f'{ident}: multi-document cases need two documents')
        if category=='follow_up' and (not isinstance(case.get('setup_question'),str) or not case['setup_question'].strip()):
            raise ValueError(f'{ident}: follow-up needs a setup question')
    if {case['category'] for case in cases} != set(expected_by_category):
        raise ValueError('Dataset must cover every required category')
    return data


def load_dataset():
    return validate_dataset(json.loads(DATASET.read_text(encoding='utf-8')))


def evaluation_exit_code(report, expected_ids):
    """Fail incomplete requests, status mismatches, and out-of-scope sources.

    Citation warnings and missing labelled sections remain reported quality
    signals; this runner does not assert an unapproved quality threshold.
    """
    cases=report.get('cases', [])
    ids=[case.get('id') for case in cases]
    if len(ids)!=len(expected_ids) or len(set(ids))!=len(ids) or set(ids)!=set(expected_ids):
        return 1
    for case in cases:
        score_data=case.get('score')
        if (case.get('outcome')!='completed' or not isinstance(score_data,dict)
                or score_data.get('status_match') is not True
                or score_data.get('scope_violations') != []):
            return 1
    return 0


def corpus_hash(names):
    digest=hashlib.sha256()
    for name in sorted(names):
        digest.update(name.encode('utf-8')+b'\0'+(HOLDOUT/'documents'/name).read_bytes()+b'\0')
    return digest.hexdigest()


def save(report, output):
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def run(output):
    data=load_dataset()
    load_dotenv(Path(__file__).resolve().parent/'.env')
    url=make_url(os.environ['TEST_DATABASE_URL'])
    if url.database!='knowsphere_test' or url.host not in ('localhost','127.0.0.1'):
        raise ValueError('TEST_DATABASE_URL must point to local knowsphere_test')
    if not os.getenv('GROQ_API_KEY'):
        raise ValueError('GROQ_API_KEY is not configured')
    engine=create_engine(url,connect_args={'connect_timeout':5})
    report={'metadata':{'created_utc':datetime.now(timezone.utc).isoformat(),'dataset_sha256':hashlib.sha256(DATASET.read_bytes()).hexdigest(),'corpus_sha256':corpus_hash(data['allowed_filenames']),'model':ANSWER_MODEL,'planned_cases':len(data['cases']),'description':data['description'],'database':'knowsphere_test','transaction':'rollback'},'cases':[],'summary':{}}
    try:
        with engine.connect() as con:
            transaction=con.begin()
            class TestEngine:
                @contextmanager
                def begin(self):
                    with con.begin_nested(): yield con
                connect=begin
            wrapper=TestEngine()
            previous_engine,previous_mode=main.get_database_engine,main.get_search_mode
            previous_overrides=main.app.dependency_overrides.copy()
            names = (
                    'search_postgres_chunks',
                    'classify_question',
                    'assess_evidence',
                    'generate_answer',
                    'rewrite_followup',
                )
            original={name:getattr(main,name) for name in names}
            failures=[]
            stage_times = {}

            def timed(function, name):
                def wrapped(*args, **kwargs):
                    started = time.perf_counter()
                    try:
                        return function(*args, **kwargs)
                    finally:
                        elapsed = time.perf_counter() - started
                        stage_times.setdefault(name, []).append(round(elapsed, 4))
                return wrapped
            try:
                main.get_database_engine=lambda:wrapper
                main.get_search_mode=lambda:'postgres'
                main.app.dependency_overrides[auth.auth_engine]=lambda:wrapper
                for name in names:
                    monitored = instrument_stage(original[name], name, failures)
                    setattr(main, name, timed(monitored, name))
                # Evaluation-only state. The runner executes one request at a time.
                experiment_state = threading.local()


                def experimental_rewrite(client, question, history):
                    experiment_state.result = None

                    if not history:
                        return question

                    result = prepare_followup(client, question, history)
                    experiment_state.result = result
                    return result["question"]


                def experimental_classify(client, question):
                    result = getattr(experiment_state, "result", None)
                    experiment_state.result = None

                    if result is not None and result["question"] == question:
                        return result["classification"]

                    # First questions retain the existing classifier.
                    return original["classify_question"](client, question)


                main.rewrite_followup = timed(
                    instrument_stage(experimental_rewrite, "rewrite_followup", failures),
                    "rewrite_followup",
                )
                main.classify_question = timed(
                    instrument_stage(experimental_classify, "classify_question", failures),
                    "classify_question",
                )
                with TestClient(main.app,headers={'Origin':ORIGIN}) as client:
                    email=f'holdout-{uuid.uuid4().hex}@example.com'
                    con.execute(auth.User.__table__.insert().values(id=uuid.uuid4(), email=email, password_hash=auth.hasher.hash('holdout evaluation password!')))
                    response=client.post('/auth/login',json={'email':email,'password':'holdout evaluation password!'})
                    response.raise_for_status()
                    csrf=response.json()['csrf_token']
                    response=client.post('/workspaces',headers={'X-CSRF-Token':csrf},json={'name':'Isolated holdout'})
                    response.raise_for_status()
                    headers={'X-CSRF-Token':csrf,'X-Workspace-ID':response.json()['id']}
                    for filename in data['allowed_filenames']:
                        content=(HOLDOUT/'documents'/filename).read_bytes()
                        response=client.post('/documents/upload',headers=headers,files={'file':(filename,content,'text/markdown')})
                        response.raise_for_status()
                        print('Indexed',filename,flush=True)
                    for case in data['cases']:
                        failures.clear()
                        stage_times.clear()
                        start = time.monotonic()
                        row={'id':case['id'],'category':case['category'],'question':case['question'],'reference':case['reference'],'expected_status':case['expected_status'],'outcome':'error'}
                        try:
                            created=client.post('/conversations',headers=headers); created.raise_for_status()
                            cid=created.json()['id']
                            if case.get('setup_question'):
                                setup=client.post(f'/conversations/{cid}/ask',headers=headers,json={'question':case['setup_question']})
                                if setup.is_error: row['failure_detail']=api_failure(setup,failures)
                                setup.raise_for_status()
                                if setup.json().get('status')!='answered':raise ValueError('Follow-up setup did not answer')
                                row['setup_question']=case['setup_question']
                                row['setup_answer']=setup.json()['answer']
                                row['setup_sources'] = setup.json()['sources']

                                # Keep setup timings separate from the evaluated question.
                                row['setup_stage_times_seconds'] = {
                                    name: values[:] for name, values in stage_times.items()
                                }
                            stage_times.clear()
                            question_started = time.perf_counter()
                            response = client.post(
                                f'/conversations/{cid}/ask',
                                headers=headers,
                                json={'question': case['question']},
                            )
                            row['question_latency_seconds'] = round(
                                time.perf_counter() - question_started, 3
                            )
                            if response.is_error: row['failure_detail']=api_failure(response,failures)
                            response.raise_for_status()
                            row['score']=score(case,response.json(),data['allowed_filenames'])
                            row['outcome']='completed'
                        except Exception as error:
                            row['error']=type(error).__name__
                        row['latency_seconds']=round(time.monotonic()-start,2)
                        row['stage_times_seconds'] = {
                            name: values[:] for name, values in stage_times.items()
                        }
                        report['cases'].append(row)
                        report['summary']=make_summary(report['cases'])
                        save(report,output)
                        print(f"{len(report['cases'])}/{len(data['cases'])} {case['id']}: {row.get('score',{}).get('status',row['outcome'])}",flush=True)
            finally:
                for name in names:setattr(main,name,original[name])
                main.get_database_engine,main.get_search_mode=previous_engine,previous_mode
                main.app.dependency_overrides.clear();main.app.dependency_overrides.update(previous_overrides)
                transaction.rollback()
    finally:
        engine.dispose()
    return evaluation_exit_code(report, [case['id'] for case in data['cases']])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=HOLDOUT/'results.json')
    raise SystemExit(run(parser.parse_args().output))
