# test_health_endpoint_returns_ok_and_owasp_headers: recebe api_client: valor não anotado; executa a responsabilidade descrita pelo nome e retorna None.
# Responsabilidade da pasta: contém testes unitários, de integração e de segurança do back-end.
# Responsabilidade deste arquivo: implementa a parte correspondente de test_health.
async def test_health_endpoint_returns_ok_and_owasp_headers(api_client) -> None:
    resp = await api_client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "ong-caine-api"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"


# test_cors_blocks_untrusted_origin: recebe api_client: valor não anotado; executa a responsabilidade descrita pelo nome e retorna None.
async def test_cors_blocks_untrusted_origin(api_client) -> None:
    resp = await api_client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in resp.headers
