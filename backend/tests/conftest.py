"""Legacy JSON endpoint unit tests exercise mocked services, not authorization.

Real session and ownership checks are covered separately in
test_auth_workspace_isolation.py; production never installs these overrides.
"""
import uuid
import pytest

LEGACY_ENDPOINT_TESTS = {
    'test_ask_endpoints.py', 'test_ask_retrieval_modes.py',
    'test_document_scoped_search.py', 'test_document_details.py',
    'test_index_health_endpoint.py',
}


@pytest.fixture(autouse=True)
def legacy_service_unit_test_workspace(request, monkeypatch):
    if request.node.path.name not in LEGACY_ENDPOINT_TESTS:
        yield
        return
    import app.main as main
    workspace_id = uuid.UUID('44444444-4444-4444-8444-444444444444')
    main.app.dependency_overrides[main.get_owned_workspace] = lambda: main.WorkspaceAccess(workspace_id, workspace_id)
    # These unit tests use mock services; real locking is covered by integration tests.
    monkeypatch.setattr(main, 'OwnedWorkspaceEngine', lambda engine, access: engine)
    monkeypatch.setattr(main, 'assess_evidence', lambda *args: 'SUFFICIENT')
    monkeypatch.setattr(main, 'scope_has_searchable_chunks', lambda *args: True)
    try:
        yield
    finally:
        main.app.dependency_overrides.pop(main.get_owned_workspace, None)
