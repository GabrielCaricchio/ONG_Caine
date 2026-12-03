from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import stripe
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import Settings
from app.db.models import ContactMessage, Donation, SystemState
from app.db.session import DatabaseManager
from app.main import create_app
from app.providers.email_notifier import ConfiguredEmailNotifier
from app.providers.payment_port import PixChargeRequest
from app.providers.static_pix_brcode import StaticPixBrCodeProvider
from app.providers.stripe_pix import StripePixProvider


def test_settings_email_config_and_ephemeral_db_property() -> None:
    cfg = Settings(
        database_url="sqlite+aiosqlite:///./ong_caine.db",
        email_provider=' "RESEND" ',  # type: ignore[arg-type]
        resend_api_key=' "re_test_123" ',
        email_from=" 'ONG CAINE <noreply@ongcaine.org>' ",
        food_donation_notify_email=" g.caricchio.si@gmail.com ",
        smtp_host=" smtp.example.com ",
        smtp_user=" user ",
        smtp_password=' "dummy-smtp-token" ',  # noqa: S106
    )
    assert cfg.email_provider == "resend"
    assert cfg.resend_api_key == "re_test_123"
    assert cfg.email_from == "ONG CAINE <noreply@ongcaine.org>"
    assert cfg.food_donation_notify_email == "g.caricchio.si@gmail.com"
    assert cfg.smtp_host == "smtp.example.com"
    assert cfg.smtp_user == "user"
    assert cfg.smtp_password == "dummy-smtp-token"  # noqa: S105
    assert cfg.is_ephemeral_db is True

    pg_cfg = Settings(database_url="postgres://u:p@host.neon.tech/db?sslmode=require")
    assert pg_cfg.is_ephemeral_db is False


async def test_ensure_schema_migrates_email_notified_and_seeds_projects_once(tmp_path) -> None:
    db_path = tmp_path / "legacy.db"
    db_url = f"sqlite+aiosqlite:///{db_path}"

    # Create legacy contact_messages table without email_notified column
    legacy_db = DatabaseManager(db_url)
    async with legacy_db.engine.begin() as conn:
        await conn.execute(
            text(
                """
                CREATE TABLE contact_messages (
                    id VARCHAR(36) PRIMARY KEY,
                    category VARCHAR(32) NOT NULL,
                    sender_name VARCHAR(120) NOT NULL,
                    sender_contact_masked VARCHAR(120) NOT NULL,
                    sender_contact_hash VARCHAR(64) NOT NULL,
                    message TEXT NOT NULL,
                    lgpd_consent BOOLEAN NOT NULL DEFAULT 0,
                    created_at DATETIME
                )
                """
            )
        )
    await legacy_db.dispose()

    db = DatabaseManager(db_url)
    try:
        await db.ensure_schema()
        async with db.session_factory() as session:
            # Verify column exists by inserting/querying ContactMessage
            msg = ContactMessage(
                category="alimentos",
                sender_name="Maria",
                sender_contact_masked="ma***@example.org",
                sender_contact_hash="hash1",
                message="Cestas basicas disponiveis.",
                lgpd_consent=True,
                email_notified=True,
            )
            session.add(msg)
            await session.commit()

            state = await session.get(SystemState, "projects_seeded")
            assert state is not None
            assert state.value == "1"

            projects = (await session.scalars(text("SELECT id FROM projects"))).all()
            assert len(projects) == 3

            # Delete one project and ensure subsequent ensure_schema does NOT re-seed
            await session.execute(text("DELETE FROM projects"))
            await session.commit()

        db._schema_ready = False
        await db.ensure_schema()
        async with db.session_factory() as session:
            projects_after = (await session.scalars(text("SELECT id FROM projects"))).all()
            assert len(projects_after) == 0
    finally:
        await db.dispose()


def test_vercel_postgres_uses_null_pool(monkeypatch) -> None:
    from sqlalchemy.pool import NullPool

    monkeypatch.setenv("VERCEL", "1")
    db = DatabaseManager("postgresql+asyncpg://user:pass@ep-cool.neon.tech/neondb?ssl=require")
    assert isinstance(db.engine.pool, NullPool)


def test_stripe_pix_includes_idempotency_metadata_and_retrieves_status() -> None:
    fake_pi = SimpleNamespace(
        id="pi_meta_1",
        status="requires_action",
        next_action=SimpleNamespace(
            pix_display_qr_code=SimpleNamespace(
                data="000201PIX",
                image_url_png="https://qr.stripe.com/1.png",
                expires_at=1893456000,
            )
        ),
    )
    fake_client = MagicMock()
    fake_client.v1.payment_intents.create.return_value = fake_pi
    fake_client.v1.payment_intents.retrieve.side_effect = [
        SimpleNamespace(status="succeeded"),
        SimpleNamespace(status="canceled"),
        SimpleNamespace(status="requires_payment_method"),
        SimpleNamespace(status="requires_action"),
    ]

    provider = StripePixProvider(client=fake_client, webhook_secret="whsec_test")
    provider.create_pix_charge(PixChargeRequest(amount_cents=1500, idempotency_key="idem-xyz"))
    params = fake_client.v1.payment_intents.create.call_args.kwargs["params"]
    assert params["metadata"]["idempotency_key"] == "idem-xyz"

    assert provider.get_payment_status("pi_meta_1") == "succeeded"
    assert provider.get_payment_status("pi_meta_1") == "expired"
    assert provider.get_payment_status("pi_meta_1") == "failed"
    assert provider.get_payment_status("pi_meta_1") == "pending"

    static_provider = StaticPixBrCodeProvider(
        pix_key="123", merchant_name="ONG", merchant_city="RECIFE"
    )
    assert static_provider.get_payment_status("static_1") == "pending"


async def test_health_reports_database_mode_and_payment_provider(tmp_path) -> None:
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'h.db'}",
        payment_provider="static_pix",
        pix_key="pix@ongcaine.org",
    )
    app = create_app(settings=settings)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            resp = await client.get("/api/v1/health")
            assert resp.status_code == 200
            data = resp.json()
            assert data["database"] == "ephemeral"
            assert data["payment_provider"] == "static_pix"
    finally:
        await app.state.db.dispose()


async def test_donation_fallback_flags_and_status_reconciliation(tmp_path) -> None:
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'don_reconcile.db'}",
        payment_provider="stripe",
        stripe_secret_key="sk_test_dummy",
        stripe_webhook_secret="whsec_dummy",
        pix_key="chave@ongcaine.org",
        pii_hash_salt="test-salt-1234567890",
    )
    app = create_app(settings=settings)
    await app.state.db.ensure_schema()

    class FailingStripeGateway:
        def create_pix_charge(self, req):
            raise stripe.APIConnectionError(message="Stripe timeout")

        def verify_webhook(self, payload, signature):
            raise ValueError("not used")

        def get_payment_status(self, provider_payment_id: str) -> str:
            return "pending"

    class ReconcilingGateway:
        def create_pix_charge(self, req):
            raise NotImplementedError

        def verify_webhook(self, payload, signature):
            raise NotImplementedError

        def get_payment_status(self, provider_payment_id: str) -> str:
            return "succeeded"

    async with app.state.db.session_factory() as session:
        session.add(
            Donation(
                id="don-stripe-reconcile",
                amount_cents=5000,
                currency="brl",
                provider="stripe",
                provider_payment_id="pi_reconcile_1",
                idempotency_key="idem-rec-1",
                status="pending",
                pix_copy_paste="000201STRIPE",
            )
        )
        await session.commit()

    try:
        with patch("app.api.v1.donations.get_payment_gateway", return_value=FailingStripeGateway()):
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                fallback_resp = await client.post(
                    "/api/v1/donations/pix",
                    headers={"Idempotency-Key": "fallback-key-1"},
                    json={"amount_cents": 2000, "donor_cpf": "52998224725"},
                )
                assert fallback_resp.status_code == 201
                fb_data = fallback_resp.json()
                assert fb_data["provider"] == "static_pix"
                assert fb_data["fallback_used"] is True
                assert fb_data["provider_label"] == "Pix Direto — Chave da ONG"

        with patch("app.api.v1.donations.get_payment_gateway", return_value=ReconcilingGateway()):
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                status_resp = await client.get("/api/v1/donations/don-stripe-reconcile/status")
                assert status_resp.status_code == 200
                st_data = status_resp.json()
                assert st_data["status"] == "succeeded"
                assert st_data["provider"] == "stripe"
                assert st_data["fallback_used"] is False
    finally:
        await app.state.db.dispose()


async def test_email_notifier_resend_escapes_html_and_contact_handles_failure(tmp_path) -> None:
    cfg = Settings(
        email_provider="none",
        resend_api_key="re_test_key",
        email_from="ONG CAINE <onboarding@resend.dev>",
        food_donation_notify_email="g.caricchio.si@gmail.com",
    )
    notifier = ConfiguredEmailNotifier(cfg)
    assert notifier.is_configured is True

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_post = AsyncMock(return_value=mock_response)

    with patch("app.providers.email_notifier.httpx.AsyncClient.post", mock_post):
        sent = await notifier.send_food_donation_notification(
            sender_name="<script>alert(1)</script>Ana",
            sender_contact="ana@example.org",
            message="Tenho <b>10kg</b> de arroz.",
        )
    assert sent is True
    mock_post.assert_awaited_once()
    sent_json = mock_post.call_args.kwargs["json"]
    assert sent_json["to"] == ["g.caricchio.si@gmail.com"]
    assert "<script>" not in sent_json["html"]
    assert "&lt;script&gt;" in sent_json["html"]

    # Now test POST /api/v1/contact with food donation & failing email notifier
    db_file = tmp_path / "contact_email.db"
    app_settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{db_file}",
        pii_hash_salt="contact-email-salt-1234",
    )
    app = create_app(settings=app_settings)

    class BrokenNotifier:
        async def send_food_donation_notification(
            self, *, sender_name: str, sender_contact: str, message: str
        ) -> bool:
            raise httpx.ConnectError("SMTP/Resend unreachable")

    class WorkingNotifier:
        async def send_food_donation_notification(
            self, *, sender_name: str, sender_contact: str, message: str
        ) -> bool:
            return True

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            with patch("app.api.v1.contact.get_email_notifier", return_value=BrokenNotifier()):
                resp_fail = await client.post(
                    "/api/v1/contact",
                    json={
                        "category": "alimentos",
                        "sender_name": "Carlos",
                        "sender_contact": "carlos@example.org",
                        "message": "Quero doar cestas basicas.",
                        "lgpd_consent": True,
                    },
                )
                assert resp_fail.status_code == 201
                assert resp_fail.json()["notification_sent"] is False

            with patch("app.api.v1.contact.get_email_notifier", return_value=WorkingNotifier()):
                resp_ok = await client.post(
                    "/api/v1/contact",
                    json={
                        "category": "alimentos",
                        "sender_name": "Lucia",
                        "sender_contact": "lucia@example.org",
                        "message": "Doacao de leite e feijao.",
                        "lgpd_consent": True,
                    },
                )
                assert resp_ok.status_code == 201
                assert resp_ok.json()["notification_sent"] is True
    finally:
        await app.state.db.dispose()


async def test_email_notifier_smtp_and_unconfigured_paths() -> None:
    unconfigured = ConfiguredEmailNotifier(Settings(email_provider="none"))
    assert unconfigured.is_configured is False
    assert (
        await unconfigured.send_food_donation_notification(
            sender_name="Ana",
            sender_contact="ana@example.org",
            message="Cestas basicas",
        )
        is False
    )

    smtp_cfg = Settings(
        email_provider="none",
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_user="notifier@ongcaine.org",
        smtp_password="dummy-smtp-token",  # noqa: S106
        smtp_use_tls=True,
    )
    smtp_notifier = ConfiguredEmailNotifier(smtp_cfg)
    assert smtp_notifier.resolved_provider() == "smtp"

    fake_smtp = MagicMock()
    fake_smtp.__enter__ = MagicMock(return_value=fake_smtp)
    fake_smtp.__exit__ = MagicMock(return_value=False)

    with patch("app.providers.email_notifier.smtplib.SMTP", return_value=fake_smtp):
        ok = await smtp_notifier.send_food_donation_notification(
            sender_name="Pedro",
            sender_contact="81999990000",
            message="Doacao de arroz e feijao.",
        )
    assert ok is True
    fake_smtp.starttls.assert_called_once()
    fake_smtp.login.assert_called_once()
    fake_smtp.send_message.assert_called_once()

