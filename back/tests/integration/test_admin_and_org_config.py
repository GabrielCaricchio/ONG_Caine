# Responsabilidade da pasta: contém testes unitários, de integração e de segurança do back-end.
# Responsabilidade: verifica autenticação admin e exposição segura das configurações públicas.
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.db.models import ContactMessageRecord, DonationRecord
from app.main import create_app


# admin_client: função assíncrona; não recebe argumentos externos; retorna o cliente ou valor
# preparado pelo fixture do teste.
@pytest.fixture
async def admin_client():
    settings = Settings(
        app_env="test",
        admin_api_key="super-secret-admin-key-2026",
        pii_hash_salt="admin-test-salt-123456",
        org_whatsapp_digits="5581999990000",
        org_facebook_url="https://facebook.com/ongcaine",
        org_public_email="contato@ongcaine.org",
    )
    app = create_app(settings=settings)
    await app.state.db.ensure_ready()
    await app.state.db.create_contact_message(
        ContactMessageRecord(
            id="msg-1",
            category="alimentos",
            sender_name="Ana",
            sender_contact_masked="an***@example.org",
            sender_contact_hash="hash-secret-do-not-expose",
            message="Entrega de cestas.",
            lgpd_consent=True,
        )
    )
    await app.state.db.create_donation(
        DonationRecord(
            id="don-static-1",
            amount_cents=3000,
            currency="brl",
            provider="static_pix",
            idempotency_key="idem-static-1",
            status="pending",
            donor_name="Pedro",
            donor_doc_hash="doc-hash-secret",
            donor_doc_masked="***.***.***-25",
            pix_copy_paste="000201STATIC",
        )
    )
    await app.state.db.create_donation(
        DonationRecord(
            id="don-asaas-1",
            amount_cents=4000,
            currency="brl",
            provider="asaas",
            provider_payment_id="pay_123",
            idempotency_key="idem-asaas-1",
            status="pending",
            pix_copy_paste="000201ASAAS",
        )
    )

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as c:
            yield c
    finally:
        await app.state.db.close()


# test_admin_endpoints_require_valid_key_and_redact_hashes: função assíncrona; recebe admin_client
# não recebe argumentos externos; retorna None.
async def test_admin_endpoints_require_valid_key_and_redact_hashes(admin_client) -> None:
    no_key = await admin_client.get("/api/v1/admin/messages")
    assert no_key.status_code == 401

    wrong_key = await admin_client.get(
        "/api/v1/admin/donations",
        headers={"X-Admin-Key": "wrong"},
    )
    assert wrong_key.status_code == 401

    msgs = await admin_client.get(
        "/api/v1/admin/messages",
        headers={"X-Admin-Key": "super-secret-admin-key-2026"},
    )
    assert msgs.status_code == 200
    msg_items = msgs.json()["items"]
    assert len(msg_items) == 1
    assert msg_items[0]["sender_contact_masked"] == "an***@example.org"
    assert "hash-secret-do-not-expose" not in str(msg_items)

    donations = await admin_client.get(
        "/api/v1/admin/donations",
        headers={"X-Admin-Key": "super-secret-admin-key-2026"},
    )
    assert donations.status_code == 200
    don_items = donations.json()["items"]
    assert len(don_items) == 2
    assert "doc-hash-secret" not in str(don_items)


# test_admin_can_confirm_static_pix_but_cannot_override_asaas: função assíncrona; recebe
# o cliente HTTP assíncrono admin_client; retorna None.
async def test_admin_can_confirm_static_pix_but_cannot_override_asaas(admin_client) -> None:
    headers = {"X-Admin-Key": "super-secret-admin-key-2026"}
    confirm_static = await admin_client.patch(
        "/api/v1/admin/donations/don-static-1/confirm",
        headers=headers,
    )
    assert confirm_static.status_code == 200
    assert confirm_static.json()["status"] == "succeeded"

    confirm_asaas = await admin_client.patch(
        "/api/v1/admin/donations/don-asaas-1/confirm",
        headers=headers,
    )
    assert confirm_asaas.status_code == 409


# test_org_info_exposes_configured_public_channels: função assíncrona; recebe admin_client (não
# informado); retorna None.
async def test_org_info_exposes_configured_public_channels(admin_client) -> None:
    resp = await admin_client.get("/api/v1/org/info")
    assert resp.status_code == 200
    data = resp.json()
    assert data["whatsapp_url"] == "https://wa.me/5581999990000"
    assert data["facebook_url"] == "https://facebook.com/ongcaine"
    assert data["public_email"] == "contato@ongcaine.org"


# test_admin_donations_omits_donor_name_when_anonymous: garante que doações anônimas nunca
# retornem o nome real no painel administrativo, preservando apenas a flag is_anonymous.
async def test_admin_donations_omits_donor_name_when_anonymous() -> None:
    settings = Settings(
        app_env="test",
        admin_api_key="super-secret-admin-key-2026",
        pii_hash_salt="admin-test-salt-123456",
    )
    app = create_app(settings=settings)
    await app.state.db.ensure_ready()
    await app.state.db.create_donation(
        DonationRecord(
            id="don-anon-1",
            amount_cents=5000,
            currency="brl",
            provider="asaas",
            provider_payment_id="pay_anon_1",
            idempotency_key="idem-anon-1",
            status="succeeded",
            donor_name="Nome Confidencial",
            donor_doc_masked="***.123.456-**",
            is_anonymous=True,
            pix_copy_paste="000201ANON",
        )
    )
    await app.state.db.create_donation(
        DonationRecord(
            id="don-public-1",
            amount_cents=2500,
            currency="brl",
            provider="asaas",
            provider_payment_id="pay_pub_1",
            idempotency_key="idem-pub-1",
            status="pending",
            donor_name="Joao Publico",
            donor_doc_masked="***.654.321-**",
            is_anonymous=False,
            pix_copy_paste="000201PUBLIC",
        )
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            resp = await client.get(
                "/api/v1/admin/donations",
                headers={"X-Admin-Key": "super-secret-admin-key-2026"},
            )
            assert resp.status_code == 200
            raw_text = resp.text
            assert "Nome Confidencial" not in raw_text
            items_by_id = {item["id"]: item for item in resp.json()["items"]}
            assert items_by_id["don-anon-1"]["donor_name"] is None
            assert items_by_id["don-anon-1"]["is_anonymous"] is True
            assert items_by_id["don-anon-1"]["donor_doc_masked"] is None
            assert items_by_id["don-public-1"]["donor_name"] == "Joao Publico"
            assert items_by_id["don-public-1"]["is_anonymous"] is False
            assert items_by_id["don-public-1"]["donor_doc_masked"] == "***.654.321-**"
    finally:
        await app.state.db.close()


# test_admin_lgpd_delete_anonymize_and_purge: verifica endpoints administrativos de eliminação
# de mensagens, anonimização de doação preservando transparência e expurgo por retenção vencida.
async def test_admin_lgpd_delete_anonymize_and_purge() -> None:
    from datetime import timedelta

    from app.db.models import utcnow

    settings = Settings(
        app_env="test",
        admin_api_key="super-secret-admin-key-2026",
        pii_hash_salt="admin-test-salt-123456",
    )
    app = create_app(settings=settings)
    await app.state.db.ensure_ready()

    expired_at = utcnow() - timedelta(days=2)
    await app.state.db.create_contact_message(
        ContactMessageRecord(
            id="msg-del-1",
            category="duvidas",
            sender_name="Titular",
            sender_contact_masked="ti***@example.org",
            sender_contact_hash="h-del-1",
            message="Solicito exclusao dos meus dados.",
            lgpd_consent=True,
            lgpd_consent_at=utcnow(),
            lgpd_consent_version="2026-12",
        )
    )
    await app.state.db.create_contact_message(
        ContactMessageRecord(
            id="msg-exp-1",
            category="duvidas",
            sender_name="Expirado",
            sender_contact_masked="ex***@example.org",
            sender_contact_hash="h-exp-1",
            message="Mensagem antiga vencida.",
            lgpd_consent=True,
            retention_expires_at=expired_at,
        )
    )
    await app.state.db.create_donation(
        DonationRecord(
            id="don-anon-req",
            amount_cents=10000,
            currency="brl",
            provider="asaas",
            provider_payment_id="pay_req",
            idempotency_key="idem-req",
            status="succeeded",
            donor_name="Joana Identificada",
            donor_doc_hash="dh-req",
            donor_doc_masked="***.***.***-25",
            donor_email_hash="eh-req",
            pix_copy_paste="000201REQ",
        )
    )
    await app.state.db.create_donation(
        DonationRecord(
            id="don-exp-ttl",
            amount_cents=5000,
            currency="brl",
            provider="asaas",
            provider_payment_id="pay_ttl",
            idempotency_key="idem-ttl",
            status="succeeded",
            donor_name="Doador Expirado",
            donor_doc_hash="dh-ttl",
            donor_doc_masked="***.***.***-11",
            retention_expires_at=expired_at,
            pix_copy_paste="000201TTL",
        )
    )

    headers = {"X-Admin-Key": "super-secret-admin-key-2026"}
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            del_resp = await client.delete("/api/v1/admin/messages/msg-del-1", headers=headers)
            assert del_resp.status_code == 200
            assert del_resp.json() == {"deleted": True, "id": "msg-del-1"}

            del_missing = await client.delete("/api/v1/admin/messages/msg-del-1", headers=headers)
            assert del_missing.status_code == 404

            anon_resp = await client.patch(
                "/api/v1/admin/donations/don-anon-req/anonymize",
                headers=headers,
            )
            assert anon_resp.status_code == 200
            anon_body = anon_resp.json()
            assert anon_body["donation_id"] == "don-anon-req"
            assert anon_body["is_anonymous"] is True
            assert anon_body["anonymized_at"] is not None

            anon_missing = await client.patch(
                "/api/v1/admin/donations/does-not-exist/anonymize",
                headers=headers,
            )
            assert anon_missing.status_code == 404

            purge_resp = await client.post("/api/v1/admin/lgpd/purge", headers=headers)
            assert purge_resp.status_code == 200
            assert purge_resp.json() == {
                "messages_deleted": 1,
                "donations_anonymized": 1,
            }

            transp = await client.get("/api/v1/transparency/summary")
            assert transp.status_code == 200
            assert transp.json()["total_confirmed_donations"] == 2
            assert transp.json()["total_confirmed_cents"] == 15000

            don_list = await client.get("/api/v1/admin/donations", headers=headers)
            assert don_list.status_code == 200
            assert "Joana Identificada" not in don_list.text
            assert "Doador Expirado" not in don_list.text
    finally:
        await app.state.db.close()


# test_internal_lgpd_purge_route_auth_and_execution: garante proteção por CRON_SECRET ou
# X-Admin-Key na rota agendada de expurgo LGPD e erro 503 quando não configurada.
async def test_internal_lgpd_purge_route_auth_and_execution() -> None:
    from datetime import timedelta

    from app.db.models import utcnow

    unconfigured_app = create_app(
        settings=Settings(app_env="test", pii_hash_salt="salt-123456789012")
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=unconfigured_app),
            base_url="http://testserver",
        ) as client:
            res_503 = await client.get("/api/v1/internal/lgpd/purge")
            assert res_503.status_code == 503
    finally:
        await unconfigured_app.state.db.close()

    app = create_app(
        settings=Settings(
            app_env="test",
            admin_api_key="super-secret-admin-key-2026",
            cron_secret="cron-secret-value-1234567890",
            pii_hash_salt="salt-123456789012",
        )
    )
    await app.state.db.ensure_ready()
    await app.state.db.create_contact_message(
        ContactMessageRecord(
            id="msg-cron-1",
            category="duvidas",
            sender_name="Cron",
            sender_contact_masked="cr***@example.org",
            sender_contact_hash="h-cron",
            message="Mensagem expirada para cron.",
            lgpd_consent=True,
            retention_expires_at=utcnow() - timedelta(days=1),
        )
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            no_auth = await client.get("/api/v1/internal/lgpd/purge")
            assert no_auth.status_code == 401

            bad_auth = await client.get(
                "/api/v1/internal/lgpd/purge",
                headers={"Authorization": "Bearer wrong-cron"},
            )
            assert bad_auth.status_code == 401

            ok_cron = await client.get(
                "/api/v1/internal/lgpd/purge",
                headers={"Authorization": "Bearer cron-secret-value-1234567890"},
            )
            assert ok_cron.status_code == 200
            assert ok_cron.json() == {"messages_deleted": 1, "donations_anonymized": 0}

            ok_admin = await client.get(
                "/api/v1/internal/lgpd/purge",
                headers={"X-Admin-Key": "super-secret-admin-key-2026"},
            )
            assert ok_admin.status_code == 200
            assert ok_admin.json() == {"messages_deleted": 0, "donations_anonymized": 0}
    finally:
        await app.state.db.close()
