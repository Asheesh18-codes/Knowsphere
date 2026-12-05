import pytest
from fastapi.testclient import TestClient

import app.main as main


client = TestClient(main.app)

@pytest.fixture(autouse=True)
def use_json_mode(monkeypatch):
    monkeypatch.setattr(main, "get_search_mode", lambda: "json")
    

def make_report(healthy=True):
    return {
        "healthy": healthy,
        "document_count": 2,
        "chunk_count": 5,
        "documents_without_chunks": [],
        "missing_documents": [],
        "duplicate_chunk_ids": [],
        "invalid_chunks": [],
    }


def test_index_health_returns_healthy_report(monkeypatch):
    monkeypatch.setattr(
        main,
        "check_index_consistency",
        lambda: make_report(),
    )

    response = client.get("/index/health")

    assert response.status_code == 200
    assert response.json() == make_report()


def test_index_health_returns_detected_issues(monkeypatch):
    report = make_report(healthy=False)
    report["missing_documents"] = ["01_missing.md"]

    monkeypatch.setattr(
        main,
        "check_index_consistency",
        lambda: report,
    )

    response = client.get("/index/health")

    assert response.status_code == 200
    assert response.json()["healthy"] is False
    assert response.json()["missing_documents"] == ["01_missing.md"]


@pytest.mark.parametrize(
    "error",
    [
        FileNotFoundError("Index missing"),
        ValueError("Index invalid"),
    ],
)
def test_index_health_returns_503_when_check_cannot_run(
    monkeypatch,
    error,
):
    def fail():
        raise error

    monkeypatch.setattr(main, "check_index_consistency", fail)

    response = client.get("/index/health")

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "The index health check could not read or validate the index."
    )