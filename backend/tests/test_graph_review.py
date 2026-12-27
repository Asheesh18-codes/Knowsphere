import uuid

from sqlalchemy import delete, func, select, update

import app.graph_review_service as review
from app.models import Document, DocumentChunk, GraphCandidate, GraphRelation
from tests.test_auth_workspace_isolation import environment, register, workspace
from tests.test_graph_constraints import add_document_and_chunk


def candidate(client, text):
    assert text == 'Test passage.'
    return [{
        'source_name': 'Test',
        'source_type': 'concept',
        'relation_type': 'USES',
        'target_name': 'passage',
        'target_type': 'concept',
        'evidence': 'Test passage.',
    }]


def setup_review(environment, monkeypatch):
    owner, other, con, _ = environment
    _, csrf = register(owner)
    wid = workspace(owner, csrf, 'Review')
    did, cid = add_document_and_chunk(con, uuid.UUID(wid), '01_review.md')
    monkeypatch.setattr(review, 'extract_relationships', candidate)

    import app.main as main

    monkeypatch.setattr(main, 'get_groq_client', lambda: object())
    headers = {'X-Workspace-ID': wid, 'X-CSRF-Token': csrf}
    return owner, other, con, wid, did, cid, headers


def test_candidate_review_approval_is_idempotent_and_scoped(environment, monkeypatch):
    owner, other, con, wid, did, cid, headers = setup_review(environment, monkeypatch)

    passages = owner.get('/graph/review/documents/01_review.md', headers=headers)
    assert passages.status_code == 200
    assert passages.json()['passages'][0]['id'] == str(cid)

    path = '/graph/review/extract'
    payload = {'document_id': str(did), 'chunk_id': str(cid)}
    assert owner.post(
        path, headers={'X-Workspace-ID': wid}, json=payload
    ).status_code == 403

    first = owner.post(path, headers=headers, json=payload)
    assert first.status_code == 200, first.text
    assert first.json() == {'extracted': 1, 'new_candidates': 1}
    assert owner.post(path, headers=headers, json=payload).json()['new_candidates'] == 0
    assert con.execute(select(func.count()).select_from(GraphRelation)).scalar_one() == 0

    candidate_path = f'/graph/review/documents/{did}/candidates'
    listing = owner.get(candidate_path, headers=headers).json()
    item = listing['candidates'][0]
    assert item['passage'] == 'Test passage.' and not item['stale']

    _, other_csrf = register(other)
    other_wid = workspace(other, other_csrf, 'Other')
    other_headers = {'X-Workspace-ID': other_wid, 'X-CSRF-Token': other_csrf}
    decision = f"/graph/review/candidates/{item['id']}/decision"

    assert other.post(
        decision, headers=other_headers, json={'decision': 'approved'}
    ).status_code == 409
    assert other.get(candidate_path, headers=other_headers).status_code == 404
    assert owner.post(
        decision, headers=headers, json={'decision': 'approved'}
    ).status_code == 200
    assert owner.post(
        decision, headers=headers, json={'decision': 'approved'}
    ).status_code == 200
    assert con.execute(select(func.count()).select_from(GraphRelation)).scalar_one() == 1

    graph = owner.get('/graph', headers=headers).json()
    assert len(graph['edges']) == 1
    source = graph['edges'][0]['sources'][0]
    assert source['document_id'] == str(did)
    assert source['source_chunk_id'] == str(cid)

    citation = owner.get(
        f"/documents/01_review.md/citation/{source['source_chunk_id']}",
        params={'document_id': str(did)},
        headers=headers,
    )
    assert citation.status_code == 200, citation.text
    assert citation.json()['citation']['text'] == 'Test passage.'
    assert owner.get(candidate_path, headers=headers).json()['candidates'] == []


def test_stale_rejection_deletion_and_extraction_failure(environment, monkeypatch):
    owner, _, con, wid, did, cid, headers = setup_review(environment, monkeypatch)
    path = '/graph/review/extract'
    candidate_path = f'/graph/review/documents/{did}/candidates'
    payload = {'document_id': str(did), 'chunk_id': str(cid)}

    assert owner.post(path, headers=headers, json=payload).status_code == 200
    item = owner.get(candidate_path, headers=headers).json()['candidates'][0]

    con.execute(
        update(DocumentChunk)
        .where(DocumentChunk.id == cid)
        .values(content='Changed passage.')
    )
    assert owner.get(candidate_path, headers=headers).json()['candidates'][0]['stale']

    decision = f"/graph/review/candidates/{item['id']}/decision"
    assert owner.post(
        decision, headers=headers, json={'decision': 'approved'}
    ).status_code == 409
    assert owner.post(
        decision, headers=headers, json={'decision': 'rejected'}
    ).status_code == 200

    def fail(client, text):
        raise ValueError('bad response')

    monkeypatch.setattr(review, 'extract_relationships', fail)
    assert owner.post(path, headers=headers, json=payload).status_code == 422
    assert con.execute(select(func.count()).select_from(GraphRelation)).scalar_one() == 0

    con.execute(delete(Document).where(Document.id == did))
    assert con.execute(select(func.count()).select_from(GraphCandidate)).scalar_one() == 0


def test_legacy_extraction_endpoint_also_requires_review(environment, monkeypatch):
    owner, _, con, wid, did, cid, headers = setup_review(environment, monkeypatch)

    response = owner.post(
        '/graph/build/chunk',
        headers=headers,
        json={'document_id': str(did), 'chunk_id': str(cid)},
    )
    assert response.status_code == 200, response.text
    assert response.json()['relationships_extracted'] == 1
    assert response.json()['new_candidates'] == 1
    assert con.execute(select(func.count()).select_from(GraphRelation)).scalar_one() == 0

    candidates = owner.get(
        f'/graph/review/documents/{did}/candidates', headers=headers
    ).json()['candidates']
    assert len(candidates) == 1
