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
def legacy_service_unit_test_workspace(request):
    if request.node.path.name not in LEGACY_ENDPOINT_TESTS:
        yield
        return
    import app.main as main
    main.app.dependency_overrides[main.get_owned_workspace] = lambda: uuid.UUID('44444444-4444-4444-8444-444444444444')
    try:
        yield
    finally:
        main.app.dependency_overrides.pop(main.get_owned_workspace, None)
