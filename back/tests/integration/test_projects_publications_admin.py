from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.db.models import ContactMessage, Donation
from app.main import create_app

_ADMIN_HEADERS = {"X-Admin-Key": "super-secret-admin-key-2026"}


@pytest.fixture
async def full_admin_client(tmp_path):
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'projects_admin.db'}",
        admin_api_key="super-secret-admin-key-2026",
        pii_hash_salt="admin-test-salt-123456",
        payment_provider="stripe",
        stripe_secret_key="sk_test_dummy",
        stripe_webhook_secret="whsec_dummy",
        pix_key="pix@ongcaine.org",
        resend_api_key="re_test_dummy",
    )
    app = create_app(settings=settings)
    await app.state.db.ensure_schema()
    async with app.state.db.session_factory() as session:
        session.add(
            ContactMessage(
                id="msg-food-1",
                category="alimentos",
                sender_name="Beatriz",
                sender_contact_masked="be***@example.org",
                sender_contact_hash="hash-secret-1",
                message="Posso entregar cestas basicas.",
                lgpd_consent=True,
                email_notified=True,
            )
        )
        session.add(
            Donation(
                id="don-static-pending",
                amount_cents=1500,
                currency="brl",
                provider="static_pix",
                idempotency_key="idem-st-1",
                status="pending",
                pix_copy_paste="000201STATIC",
            )
        )
        session.add(
            Donation(
                id="don-stripe-pending",
                amount_cents=3500,
                currency="brl",
                provider="stripe",
                provider_payment_id="pi_sync_1",
                idempotency_key="idem-sp-1",
                status="pending",
                pix_copy_paste="000201STRIPE",
            )
        )
        await session.commit()

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            yield client
    finally:
        await app.state.db.dispose()


async def test_public_projects_seeded_and_admin_projects_crud(full_admin_client) -> None:
    # Public endpoint returns the 3 seeded active projects ordered by display_order
    pub_list = await full_admin_client.get("/api/v1/projects")
    assert pub_list.status_code == 200
    items = pub_list.json()["items"]
    assert len(items) == 3
    assert [p["display_order"] for p in items] == [1, 2, 3]

    # Unauthorized admin access blocked
    assert (await full_admin_client.get("/api/v1/admin/projects")).status_code == 401

    # Create archived project + active project
    archived = await full_admin_client.post(
        "/api/v1/admin/projects",
        headers=_ADMIN_HEADERS,
        json={
            "title": "Projeto Arquivado",
            "tag": "Historico",
            "description": "Projeto concluido em edicao anterior.",
            "status": "archived",
            "display_order": 10,
        },
    )
    assert archived.status_code == 201
    archived_id = archived.json()["id"]

    created = await full_admin_client.post(
        "/api/v1/admin/projects",
        headers=_ADMIN_HEADERS,
        json={
            "title": "Oficina de Musica",
            "tag": "Cultura inclusiva",
            "description": "Oficinas semanais de musicalizacao para criancas com TEA.",
            "status": "active",
            "display_order": 0,
        },
    )
    assert created.status_code == 201
    created_id = created.json()["id"]

    # Public list only shows active projects, sorted with display_order=0 first
    pub_after = await full_admin_client.get("/api/v1/projects")
    pub_items = pub_after.json()["items"]
    assert len(pub_items) == 4
    assert pub_items[0]["id"] == created_id

    # Admin list shows all 5 projects (including archived)
    adm_list = await full_admin_client.get("/api/v1/admin/projects", headers=_ADMIN_HEADERS)
    assert adm_list.status_code == 200
    assert len(adm_list.json()["items"]) == 5

    # Update project
    patched = await full_admin_client.patch(
        f"/api/v1/admin/projects/{created_id}",
        headers=_ADMIN_HEADERS,
        json={"title": "Oficina de Arte e Musica", "status": "archived"},
    )
    assert patched.status_code == 200
    assert patched.json()["title"] == "Oficina de Arte e Musica"
    assert patched.json()["status"] == "archived"

    # Delete project
    deleted = await full_admin_client.delete(
        f"/api/v1/admin/projects/{archived_id}",
        headers=_ADMIN_HEADERS,
    )
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True, "id": archived_id}


async def test_public_publications_and_admin_publications_crud(full_admin_client) -> None:
    # Reject non-https cover_image_url
    bad_img = await full_admin_client.post(
        "/api/v1/admin/publications",
        headers=_ADMIN_HEADERS,
        json={
            "title": "Nota invalida",
            "category": "Comunicado",
            "summary": "Resumo da nota com URL insegura.",
            "content": "Conteudo completo da publicacao de teste.",
            "cover_image_url": "http://insecure.example.com/img.png",
            "is_published": True,
        },
    )
    assert bad_img.status_code == 422

    # Create draft and published publications
    draft = await full_admin_client.post(
        "/api/v1/admin/publications",
        headers=_ADMIN_HEADERS,
        json={
            "title": "Rascunho interno",
            "category": "Evento",
            "summary": "Evento ainda em planejamento pela equipe.",
            "content": "Detalhes internos do evento comunitario.",
            "cover_image_url": "",
            "is_published": False,
        },
    )
    assert draft.status_code == 201
    draft_id = draft.json()["id"]
    assert draft.json()["cover_image_url"] is None
    assert draft.json()["published_at"] is None

    published = await full_admin_client.post(
        "/api/v1/admin/publications",
        headers=_ADMIN_HEADERS,
        json={
            "title": "Mutirao de Cestas Basicas",
            "category": "Acao Social",
            "summary": "Entregamos 80 cestas neste fim de semana.",
            "content": "Agradecemos a todos os doadores e voluntarios envolvidos.",
            "cover_image_url": "https://cdn.ongcaine.org/cestas.jpg",
            "is_published": True,
        },
    )
    assert published.status_code == 201
    pub_id = published.json()["id"]
    assert published.json()["published_at"] is not None

    # Public endpoint returns only published items
    public_resp = await full_admin_client.get("/api/v1/publications")
    assert public_resp.status_code == 200
    pub_items = public_resp.json()["items"]
    assert [p["id"] for p in pub_items] == [pub_id]

    # Publish the draft via PATCH
    patched = await full_admin_client.patch(
        f"/api/v1/admin/publications/{draft_id}",
        headers=_ADMIN_HEADERS,
        json={"is_published": True},
    )
    assert patched.status_code == 200
    assert patched.json()["is_published"] is True
    assert patched.json()["published_at"] is not None

    public_after = await full_admin_client.get("/api/v1/publications")
    assert len(public_after.json()["items"]) == 2

    # Delete publication
    deleted = await full_admin_client.delete(
        f"/api/v1/admin/publications/{pub_id}",
        headers=_ADMIN_HEADERS,
    )
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True, "id": pub_id}


async def test_admin_system_status_messages_sync_and_reject(full_admin_client) -> None:
    status_resp = await full_admin_client.get(
        "/api/v1/admin/system-status", headers=_ADMIN_HEADERS
    )
    assert status_resp.status_code == 200
    sys_data = status_resp.json()
    assert sys_data == {
        "database_mode": "ephemeral",
        "payment_provider": "stripe",
        "stripe_configured": True,
        "pix_key_configured": True,
        "email_configured": True,
    }

    msgs_resp = await full_admin_client.get("/api/v1/admin/messages", headers=_ADMIN_HEADERS)
    assert msgs_resp.status_code == 200
    assert msgs_resp.json()["items"][0]["email_notified"] is True

    # Reject static_pix donation
    rej_ok = await full_admin_client.patch(
        "/api/v1/admin/donations/don-static-pending/reject",
        headers=_ADMIN_HEADERS,
    )
    assert rej_ok.status_code == 200
    assert rej_ok.json() == {"donation_id": "don-static-pending", "status": "expired"}

    # Cannot reject stripe donation
    rej_stripe = await full_admin_client.patch(
        "/api/v1/admin/donations/don-stripe-pending/reject",
        headers=_ADMIN_HEADERS,
    )
    assert rej_stripe.status_code == 409

    # Cannot sync static_pix donation
    sync_static = await full_admin_client.post(
        "/api/v1/admin/donations/don-static-pending/sync",
        headers=_ADMIN_HEADERS,
    )
    assert sync_static.status_code == 409

    # Sync stripe donation via gateway
    class FakeSyncGateway:
        def get_payment_status(self, provider_payment_id: str) -> str:
            assert provider_payment_id == "pi_sync_1"
            return "succeeded"

    with patch("app.api.v1.admin.get_payment_gateway", return_value=FakeSyncGateway()):
        sync_ok = await full_admin_client.post(
            "/api/v1/admin/donations/don-stripe-pending/sync",
            headers=_ADMIN_HEADERS,
        )
    assert sync_ok.status_code == 200
    assert sync_ok.json() == {"donation_id": "don-stripe-pending", "status": "succeeded"}


async def test_cors_allows_delete_and_put_preflight(full_admin_client) -> None:
    resp = await full_admin_client.options(
        "/api/v1/admin/projects/123",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "DELETE",
            "Access-Control-Request-Headers": "X-Admin-Key",
        },
    )
    assert resp.status_code == 200
    allow_methods = resp.headers.get("access-control-allow-methods", "")
    assert "DELETE" in allow_methods
    assert "PUT" in allow_methods
