def test_not_found_uses_error_envelope_and_request_id(client):
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    payload = response.json()
    assert payload["error"]["code"] == "NOT_FOUND"
    assert payload["error"]["message"] == "Not Found"
    assert payload["request_id"] == response.headers["x-request-id"]
