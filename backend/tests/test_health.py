def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "Campus Water Portal API",
        "version": "0.1.0",
    }


def test_readiness_reports_database_storage_and_ai(client):
    response = client.get("/health/ready")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["checks"]["database"]["status"] == "ok"
    assert payload["checks"]["database"]["postgis_version"]
    assert payload["checks"]["storage"]["status"] == "ok"
    assert payload["checks"]["storage"]["bucket"] == "campus-water-photos"
    assert payload["checks"]["ai"]["status"] == "unavailable"
    assert payload["checks"]["ai"]["mode"] == "manual"


def test_meta_reports_phase_four_features(client):
    response = client.get("/api/v1/meta")

    assert response.status_code == 200
    payload = response.json()
    assert payload["api_version"] == "v1"
    assert payload["environment"] == "test"
    assert payload["ai"]["status"] == "unavailable"
    assert payload["storage"]["configured"] is True
    assert payload["features"]["authentication"] is True
    assert payload["features"]["assets"] is True
    assert payload["features"]["health_logs"] is True
    assert payload["features"]["photo_upload"] is True
    assert payload["features"]["tickets"] is True
    assert payload["features"]["ai_classification"] is False
    assert payload["features"]["analytics"] is True
    assert payload["features"]["weather"] is True


def test_security_headers_present(client):
    response = client.get("/health")

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert response.headers["x-permitted-cross-domain-policies"] == "none"
    assert response.headers["cross-origin-opener-policy"] == "same-origin"


def test_cors_allows_configured_origin(client):
    response = client.get("/health", headers={"Origin": "http://localhost:5173"})

    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_rejects_unconfigured_origin(client):
    response = client.get("/health", headers={"Origin": "https://evil.example"})

    assert "access-control-allow-origin" not in response.headers
