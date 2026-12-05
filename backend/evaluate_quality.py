"""Run read-only retrieval benchmarks and offline labelled citation controls."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer
from sqlalchemy import Text, cast, create_engine, select, text
from sqlalchemy.engine import make_url

from app.embedding_service import EMBEDDING_MODEL
from app.models import Document, DocumentChunk
from app.postgres_search_service import search_postgres_chunks
from app.quality_evaluation import audit_reviewed_answers, evaluate_citation_control, score_retrieval, summarize, validate_cases, validate_controls

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / 'evaluation'


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def corpus_snapshot(connection, workspace_id):
    rows = connection.execute(
        select(Document.filename, Document.status, DocumentChunk.source_chunk_id,
               DocumentChunk.heading, DocumentChunk.chunk_order, DocumentChunk.content,
               DocumentChunk.embedding_model, DocumentChunk.chunking_version,
               cast(DocumentChunk.embedding, Text))
        .outerjoin(DocumentChunk, DocumentChunk.document_id == Document.id)
        .where(Document.workspace_id == workspace_id)
        .order_by(Document.filename, DocumentChunk.chunk_order)
    ).all()
    payload = [list(row) for row in rows]
    fingerprint = hashlib.sha256(json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
    return rows, fingerprint


def compare_baseline(current, baseline):
    fields = ('dataset_sha256', 'controls_sha256', 'reviewed_answers_sha256', 'corpus_sha256', 'embedding_model', 'top_k')
    mismatch = [field for field in fields if current['metadata'].get(field) != baseline.get('metadata', {}).get(field)]
    if mismatch:
        return {'comparable': False, 'reason': 'Metadata differs: ' + ', '.join(mismatch)}
    metrics = ('hit_at_k', 'rank1', 'mrr_at_k', 'all_expected_at_k', 'scope_violations', 'citation_controls_passed')
    return {'comparable': True, 'deltas': {name: round(current['summary'][name] - baseline['summary'][name], 6) for name in metrics}}


def markdown(report):
    m, s = report['metadata'], report['summary']
    lines = ['# KnowSphere quality evaluation', '',
             f"Run (UTC): {m['run_at_utc']}", f"Corpus fingerprint: `{m['corpus_sha256']}`",
             f"Dataset fingerprint: `{m['dataset_sha256']}`", f"Embedding model: `{m['embedding_model']}`; top k: {m['top_k']}", '',
             '## Retrieval', '', '| Metric | Result |', '|---|---:|',
             f"| Answerable cases | {s['answerable_cases']} |", f"| Hit at {m['top_k']} | {s['hit_at_k']:.1%} |",
             f"| First relevant at rank 1 | {s['rank1']:.1%} |", f"| MRR at {m['top_k']} | {s['mrr_at_k']:.3f} |",
             f"| All labelled sections found | {s['all_expected_at_k']:.1%} |", f"| Scope violations | {s['scope_violations']} |",
             f"| Negative cases (not scored for abstention) | {s['negative_cases']} |", '',
             '## Citation controls', '',
             f"{s['citation_controls_passed']}/{s['citation_controls_total']} labelled synthetic controls matched their expected issues.",
             'Unsupported-citation checks use manually labelled supporting passages for these fixed single-claim controls. They do not determine entailment for new answers.', '',
             '## Per-question results', '', '| Case | Scope | First relevant rank | All labelled sections |', '|---|---|---:|---|']
    for r in report['retrieval']:
        rank = str(r['first_relevant_rank']) if r['first_relevant_rank'] else ('not found' if r['answerable'] else 'not scored')
        all_found = ('yes' if r['all_expected_found'] else 'no') if r['answerable'] else 'not scored'
        lines.append(f"| {r['id']} | {'selected' if r['scope'] else 'all'} | {rank} | {all_found} |")
    lines += ['', 'Negative questions are exploratory: vector search always returns nearest neighbours; no answer or abstention quality is inferred from retrieval alone.',
              'The mock answer provider checks citation plumbing, not live model answer quality. Existing V2 labels are development data, not an independent holdout.', '']
    reviewed = report['historical_answer_audit']
    lines += ['## Historical human-reviewed answers', '',
              f"{len(reviewed)} previously captured answers were audited for citation structure. These labels describe historical outputs and are not a fresh evaluation of the current model.",
              f"Human labels: {sum(x['historical_human_label'] == 'SUPPORTED' for x in reviewed)} supported; {sum(x['historical_human_label'] == 'NEEDS_REVIEW' for x in reviewed)} need review; {sum(x['historical_human_label'] == 'BORDERLINE' for x in reviewed)} borderline; {sum(x['historical_human_label'] == 'ABSTENTION' for x in reviewed)} abstentions.",
              f"Structural warnings: {sum(bool(x['unknown_labels']) for x in reviewed)} answers with unknown labels; {sum(x['uncited_units'] > 0 for x in reviewed)} answers with potentially uncited units.",
              'Citation placement is heuristic; structural warnings do not establish whether a claim is factually supported.', '']
    if report.get('baseline_comparison'):
        lines += ['## Baseline comparison', '', '```json', json.dumps(report['baseline_comparison'], indent=2), '```', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--top-k', type=int, default=5)
    parser.add_argument('--output', type=Path, default=EVAL / 'quality_report.json')
    parser.add_argument('--baseline', type=Path, help='Previous JSON report with matching corpus and configuration')
    parser.add_argument('--fail-on-regression', action='store_true', help='Fail if a comparable baseline regresses or scope/citation checks fail')
    args = parser.parse_args()
    if not 1 <= args.top_k <= 100:
        parser.error('--top-k must be between 1 and 100')
    if args.fail_on_regression and not args.baseline:
        parser.error('--fail-on-regression requires --baseline')
    retrieval_path, control_path = EVAL / 'quality_retrieval_cases.json', EVAL / 'quality_citation_controls.json'
    reviewed_path = EVAL / 'grounding_unseen_generated_cases.json'
    if args.output.suffix.lower() != '.json':
        parser.error('--output must have a .json extension')
    protected = [retrieval_path, control_path, reviewed_path] + ([args.baseline] if args.baseline else [])
    if any(path.resolve() in (args.output.resolve(), args.output.with_suffix('.md').resolve()) for path in protected):
        parser.error('Output files must not overwrite an evaluation set or baseline.')
    cases = validate_cases(json.loads(retrieval_path.read_text(encoding='utf-8'))['cases'])
    controls = validate_controls(json.loads(control_path.read_text(encoding='utf-8'))['cases'])
    reviewed = audit_reviewed_answers(json.loads(reviewed_path.read_text(encoding='utf-8')))
    dataset_hash, controls_hash = file_hash(retrieval_path), file_hash(control_path)
    reviewed_hash = file_hash(reviewed_path)
    load_dotenv(ROOT / 'backend' / '.env')
    url_text = os.environ.get('DATABASE_URL')
    if not url_text:
        raise SystemExit('DATABASE_URL must be configured.')
    url = make_url(url_text)
    if url.database != 'knowsphere_dev' or url.host not in ('127.0.0.1', 'localhost'):
        raise SystemExit('DATABASE_URL must point to the local knowsphere_dev database.')
    try:
        workspace_id = uuid.UUID(os.environ.get('KNOWSPHERE_DEV_WORKSPACE_ID', ''))
    except ValueError as error:
        raise SystemExit('KNOWSPHERE_DEV_WORKSPACE_ID must be configured.') from error
    print('Loading the cached embedding model (no downloads)...', flush=True)
    model = SentenceTransformer(EMBEDDING_MODEL, local_files_only=True, device='cpu')
    print('Reading a consistent snapshot of the development workspace...', flush=True)
    # Prefer IPv4 on Windows to avoid lengthy localhost IPv6 connection delays.
    if url.host == 'localhost':
        url = url.set(host='127.0.0.1')
    engine = create_engine(url, connect_args={'connect_timeout': 5})
    try:
        with engine.connect() as con:
            con.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY'))
            docs = con.execute(select(Document.id, Document.filename, Document.status).where(Document.workspace_id == workspace_id)).all()
            if not docs:
                raise ValueError('The configured workspace has no documents.')
            ready = {row.filename: row.id for row in docs if row.status == 'ready'}
            rows, corpus_hash = corpus_snapshot(con, workspace_id)
            available = {(row.filename, row.heading) for row in rows if row.status == 'ready' and row.embedding_model == EMBEDDING_MODEL}
            for case in cases:
                missing_docs = set(case.get('scope') or []) - ready.keys()
                missing_sections = {(e['filename'], e['heading']) for e in case['expected_sections']} - available
                if missing_docs or missing_sections:
                    raise ValueError(f"{case['id']}: scope or labelled sections are unavailable: {sorted(missing_docs)} {sorted(missing_sections)}")
            results = []
            for case in cases:
                print(f"Evaluating {case['id']}...", flush=True)
                ids = [ready[name] for name in case['scope']] if case['scope'] else None
                retrieved = search_postgres_chunks(con, workspace_id, case['question'], model, top_k=args.top_k, document_ids=ids)
                results.append(score_retrieval(case, retrieved))
    finally:
        engine.dispose()
    # generate_answer prints diagnostics; keep report output clean.
    with contextlib.redirect_stdout(io.StringIO()):
        citation_results = [evaluate_citation_control(case) for case in controls]
    report = {'metadata': {'run_at_utc': datetime.now(timezone.utc).isoformat(), 'dataset_sha256': dataset_hash, 'controls_sha256': controls_hash, 'reviewed_answers_sha256': reviewed_hash, 'corpus_sha256': corpus_hash, 'embedding_model': EMBEDDING_MODEL, 'top_k': args.top_k},
              'summary': summarize(results, citation_results), 'retrieval': results, 'citation_controls': citation_results, 'historical_answer_audit': reviewed}
    if args.baseline:
        report['baseline_comparison'] = compare_baseline(report, json.loads(args.baseline.read_text(encoding='utf-8')))
        if args.baseline.resolve() == args.output.resolve():
            raise SystemExit('Baseline and output must be different files.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    args.output.with_suffix('.md').write_text(markdown(report), encoding='utf-8')
    print(json.dumps(report['summary'], indent=2))
    print(f'Reports: {args.output} and {args.output.with_suffix(".md")}')
    if args.fail_on_regression:
        comparison = report['baseline_comparison']
        if not comparison['comparable']:
            raise SystemExit('Baseline is not comparable; see report.')
        deltas = comparison['deltas']
        if report['summary']['scope_violations'] or report['summary']['citation_controls_passed'] != report['summary']['citation_controls_total'] or any(deltas[k] < 0 for k in ('hit_at_k', 'rank1', 'mrr_at_k', 'all_expected_at_k', 'citation_controls_passed')) or deltas['scope_violations'] > 0:
            raise SystemExit('Quality regression or failed control detected; see report.')


if __name__ == '__main__':
    main()
