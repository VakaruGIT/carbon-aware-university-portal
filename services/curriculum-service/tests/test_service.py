"""Part 1 of step 25: the service runs, reports its health and answers errors in the shared
problem+json format (decision 017)."""


def test_health_does_not_need_the_database(raw_client, monkeypatch):
    """Liveness must not restart pods during a database outage."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x:y@127.0.0.1:1/none")
    from app import db

    db.get_engine.cache_clear()
    assert raw_client.get("/health").json() == {"status": "ok"}


def test_ready_checks_the_database(raw_client):
    assert raw_client.get("/ready").status_code == 200


def test_ready_is_503_when_the_database_is_down(raw_client, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x:y@127.0.0.1:1/none")
    from app import db

    db.get_engine.cache_clear()
    response = raw_client.get("/ready")
    assert response.status_code == 503
    assert response.json()["type"] == "service_unavailable"
    assert "psycopg" not in response.text  # no driver text reaches a client


def test_metrics_count_requests_by_route_pattern(raw_client):
    raw_client.get("/health")
    body = raw_client.get("/metrics").text
    assert 'curriculum_requests_total{method="GET",route="/health",status="200"}' in body
    assert "curriculum_up" in body


def test_unknown_route_is_problem_json(raw_client):
    response = raw_client.get("/nope")
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["type"] == "not_found"
