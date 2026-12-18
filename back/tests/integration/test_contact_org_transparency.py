# Responsabilidade da pasta: contém testes unitários, de integração e de segurança do back-end.
# Responsabilidade: testa contatos, dados institucionais e totais de transparência.
# test_contact_org_transparency.
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.db.models import DonationRecord
from app.main import create_app


# phase4_client: função assíncrona; não recebe argumentos externos; retorna o cliente ou valor
# preparado pelo fixture do teste.
@pytest.fixture
async def phase4_client():
    settings = Settings(
        app_env="test",
        pii_hash_salt="phase4-test-salt",
    )
    app = create_app(settings=settings)
    await app.state.db.ensure_ready()
    await app.state.db.create_donation(
        DonationRecord(
            amount_cents=5000,
            currency="brl",
            provider="asaas",
            provider_payment_id="pay_done_1",
            idempotency_key="idem_done_1",
            status="succeeded",
            donor_name="Segredo",
            pix_copy_paste="000201",
        )
    )
    await app.state.db.create_donation(
        DonationRecord(
            amount_cents=2000,
            currency="brl",
            provider="asaas",
            provider_payment_id="pay_pend_1",
            idempotency_key="idem_pend_1",
            status="pending",
            pix_copy_paste="000201",
        )
    )

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            yield client
    finally:
        await app.state.db.close()


# test_contact_requires_lgpd_consent_and_persists_masked: função assíncrona; recebe phase4_client
# não recebe argumentos externos; retorna None.
async def test_contact_requires_lgpd_consent_and_persists_masked(phase4_client) -> None:
    rejected = await phase4_client.post(
        "/api/v1/contact",
        json={
            "category": "alimentos",
            "sender_name": "Joana",
            "sender_contact": "joana@example.org",
            "message": "Gostaria de doar cestas basicas nesta semana.",
            "lgpd_consent": False,
        },
    )
    assert rejected.status_code == 422

    accepted = await phase4_client.post(
        "/api/v1/contact",
        json={
            "category": "alimentos",
            "sender_name": "Joana",
            "sender_contact": "joana@example.org",
            "message": "Gostaria de doar cestas basicas nesta semana.",
            "lgpd_consent": True,
        },
    )
    assert accepted.status_code == 201
    body = accepted.json()
    assert body["status"] == "received"
    assert body["category"] == "alimentos"
    assert "joana@example.org" not in str(body)


# test_org_info_and_anonymous_transparency_summary: função assíncrona; recebe phase4_client (não
# informado); retorna None.
async def test_org_info_and_anonymous_transparency_summary(phase4_client) -> None:
    org_resp = await phase4_client.get("/api/v1/org/info")
    assert org_resp.status_code == 200
    org_data = org_resp.json()
    assert org_data["name"] == "ONG CAINE"
    assert org_data["pix_only"] is True
    assert org_data["instagram_url"] == "https://www.instagram.com/ongcaine/"
    assert org_data["whatsapp_url"] == "https://wa.me/5581983223220"
    assert org_data["facebook_url"] == "https://www.facebook.com/ongcaineoficial"
    assert org_data["public_phone"] == "+55 81 98322-3220"
    assert org_data["public_email"] == ""
    assert org_data["privacy_policy_version"] == "2026-12"
    assert org_data["contact_retention_days"] == 180
    assert org_data["donation_pii_retention_days"] == 1825
    assert "cnpj" in org_data
    assert "dpo_email" in org_data

    transp_resp = await phase4_client.get("/api/v1/transparency/summary")
    assert transp_resp.status_code == 200
    data = transp_resp.json()
    assert data["total_confirmed_donations"] == 1
    assert data["total_confirmed_cents"] == 5000
    assert "Segredo" not in str(data)


# test_contact_persists_lgpd_consent_proof_and_retention: verifica prova de consentimento
# (timestamp e versão da política), prazo de retenção e hash com domínio separado.
async def test_contact_persists_lgpd_consent_proof_and_retention() -> None:
    from app.core.security import hash_pii

    settings = Settings(
        app_env="test",
        pii_hash_salt="phase4-test-salt",
        org_cnpj="12.345.678/0001-90",
        org_dpo_email="dpo@ongcaine.org",
        lgpd_policy_version="2026-12",
        lgpd_contact_retention_days=90,
    )
    app = create_app(settings=settings)
    await app.state.db.ensure_ready()
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            org_resp = await client.get("/api/v1/org/info")
            assert org_resp.status_code == 200
            assert org_resp.json()["cnpj"] == "12.345.678/0001-90"
            assert org_resp.json()["dpo_email"] == "dpo@ongcaine.org"

            resp = await client.post(
                "/api/v1/contact",
                json={
                    "category": "duvidas",
                    "sender_name": "Clara",
                    "sender_contact": "clara@example.org",
                    "message": "Gostaria de confirmar o horario de atendimento.",
                    "lgpd_consent": True,
                },
            )
            assert resp.status_code == 201

        msgs = await app.state.db.list_contact_messages(limit=10)
        assert len(msgs) == 1
        saved = msgs[0]
        assert saved.lgpd_consent is True
        assert saved.lgpd_consent_at is not None
        assert saved.lgpd_consent_version == "2026-12"
        assert saved.retention_expires_at is not None
        delta_days = (saved.retention_expires_at - saved.created_at).days
        assert 89 <= delta_days <= 90
        assert saved.sender_contact_hash == hash_pii(
            "clara@example.org",
            salt="phase4-test-salt",
            purpose="contact",
        )
    finally:
        await app.state.db.close()


# test_contact_rejects_whitespace_only_and_masks_short_contacts: rejeita entradas só com
# espaços e mascara contatos curtos sem expor a maior parte do identificador.
async def test_contact_rejects_whitespace_only_and_masks_short_contacts(phase4_client) -> None:
    whitespace_resp = await phase4_client.post(
        "/api/v1/contact",
        json={
            "category": "duvidas",
            "sender_name": "   ",
            "sender_contact": "     ",
            "message": "          ",
            "lgpd_consent": True,
        },
    )
    assert whitespace_resp.status_code == 422

    from app.api.v1.contact import _mask_contact

    assert _mask_contact("12345") == "*****"
    assert _mask_contact("123456") == "******"
    assert _mask_contact("12345678") == "******78"
    assert _mask_contact("joana@example.org") == "jo***@example.org"
