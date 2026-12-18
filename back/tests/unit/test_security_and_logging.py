# Responsabilidade da pasta: contém testes unitários, de integração e de segurança do back-end.
# Responsabilidade deste arquivo: verifica validação de CPF, minimização de dados e redação de
# logs.
import pytest
from starlette.requests import Request

from app.core.logging import redact_pii
from app.core.security import hash_pii, mask_document, resolve_client_ip, validate_cpf


# _make_request: função auxiliar para montar um Request ASGI mínimo com host e headers.
def _make_request(
    *,
    client_host: str = "198.51.100.10",
    headers: list[tuple[bytes, bytes]] | None = None,
) -> Request:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/v1/health",
        "headers": headers or [],
        "client": (client_host, 12345),
    }
    return Request(scope)


# test_validate_cpf_accepts_valid_and_normalizes_digits: função; não recebe argumentos externos;
# retorna None.
def test_validate_cpf_accepts_valid_and_normalizes_digits() -> None:
    assert validate_cpf("529.982.247-25") == "52998224725"


# test_validate_cpf_rejects_invalid_values: função; recebe bad_cpf (str); retorna None.
@pytest.mark.parametrize("bad_cpf", ["", "11111111111", "12345678900", "52998224720", "abc"])
def test_validate_cpf_rejects_invalid_values(bad_cpf: str) -> None:
    with pytest.raises(ValueError):
        validate_cpf(bad_cpf)


# test_redact_pii_masks_cpf_email_and_secrets: função; não recebe argumentos externos; retorna
# None.
def test_redact_pii_masks_cpf_email_and_secrets() -> None:
    raw = (
        "Donor 529.982.247-25 email maria@example.org "
        "key sk_" + "test_1234567890abcd "
        "asaas $aact_prod_secretToken123456 "
        "sandbox $aact_hmlg_sandboxToken999 "
        "auth Bearer myVerySecretBearerToken12345"
    )
    redacted = redact_pii(raw)
    assert "529.982.247-25" not in redacted
    assert "maria@example.org" not in redacted
    assert "1234567890abcd" not in redacted
    assert "secretToken123456" not in redacted
    assert "sandboxToken999" not in redacted
    assert "myVerySecretBearerToken12345" not in redacted
    assert "[CPF_REDACTED]" in redacted
    assert "[EMAIL_REDACTED]" in redacted
    assert "[SECRET_REDACTED]" in redacted


# test_hash_pii_and_mask_document_hide_plaintext: função; não recebe argumentos externos;
# retorna None.
def test_hash_pii_and_mask_document_hide_plaintext() -> None:
    digest = hash_pii("52998224725", salt="test-salt")
    assert len(digest) == 64
    assert "52998224725" not in digest
    assert mask_document("52998224725") == "***.***.***-25"


# test_redact_pii_masks_phones_and_ips: garante redação de telefones BR e endereços IPv4.
def test_redact_pii_masks_phones_and_ips() -> None:
    raw = (
        "Contato +55 (81) 98322-3220 ou (11) 99999-0000 "
        "vindo do host 198.51.100.42 e proxy 10.0.0.5"
    )
    redacted = redact_pii(raw)
    assert "98322-3220" not in redacted
    assert "99999-0000" not in redacted
    assert "198.51.100.42" not in redacted
    assert "10.0.0.5" not in redacted
    assert "[PHONE_REDACTED]" in redacted
    assert "[IP_REDACTED]" in redacted


# test_hash_pii_separates_domains_when_purpose_is_set: garante separação por finalidade.
def test_hash_pii_separates_domains_when_purpose_is_set() -> None:
    h_default = hash_pii("maria@example.org", salt="test-salt")
    h_contact = hash_pii("maria@example.org", salt="test-salt", purpose="contact")
    h_donor = hash_pii("maria@example.org", salt="test-salt", purpose="donation_email")
    assert h_default != h_contact
    assert h_contact != h_donor


# test_redact_pii_masks_headers_and_ipv6_and_silences_httpx: garante redação de headers
# sensíveis/IPv6 e nível WARNING para loggers httpx/httpcore após configure_logging.
def test_redact_pii_masks_headers_and_ipv6_and_silences_httpx() -> None:
    import logging

    from app.core.logging import configure_logging

    admin_sample = "".join(("test", "AdminKey", "999"))
    tok_sample = "".join(("test", "AccessTok", "12345"))
    raw = (
        f"Failed with X-Admin-Key: {admin_sample} "
        f"and access_token={tok_sample} from 2001:0db8:85a3:0000:0000:8a2e:0370:7334"
    )
    redacted = redact_pii(raw)
    assert admin_sample not in redacted
    assert tok_sample not in redacted
    assert "2001:0db8:85a3" not in redacted
    assert "[SECRET_REDACTED]" in redacted
    assert "[IP_REDACTED]" in redacted

    configure_logging()
    assert logging.getLogger("httpx").level == logging.WARNING
    assert logging.getLogger("httpcore").level == logging.WARNING


# test_resolve_client_ip_ignores_spoofed_headers_without_trusted_proxy: função; não recebe
# argumentos externos; retorna None.
def test_resolve_client_ip_ignores_spoofed_headers_without_trusted_proxy() -> None:
    req = _make_request(
        client_host="203.0.113.40",
        headers=[(b"x-forwarded-for", b"1.2.3.4"), (b"x-real-ip", b"5.6.7.8")],
    )
    assert resolve_client_ip(req) == "203.0.113.40"


# test_resolve_client_ip_uses_rightmost_untrusted_ip_from_trusted_proxy: função; não recebe
# argumentos externos; retorna None.
def test_resolve_client_ip_uses_rightmost_untrusted_ip_from_trusted_proxy() -> None:
    req = _make_request(
        client_host="172.18.0.5",
        headers=[(b"x-forwarded-for", b"9.9.9.9, 198.51.100.77, 172.18.0.2")],
    )
    resolved = resolve_client_ip(
        req,
        trusted_proxy_ips=["172.16.0.0/12", "127.0.0.1/32"],
    )
    assert resolved == "198.51.100.77"


# test_resolve_client_ip_reads_vercel_edge_headers_when_enabled: função; não recebe argumentos
# externos; retorna None.
def test_resolve_client_ip_reads_vercel_edge_headers_when_enabled() -> None:
    req = _make_request(
        client_host="127.0.0.1",
        headers=[
            (b"x-vercel-forwarded-for", b"198.51.100.88"),
            (b"x-forwarded-for", b"1.1.1.1"),
        ],
    )
    assert resolve_client_ip(req, trust_vercel_headers=True) == "198.51.100.88"


# test_redact_pii_masks_compressed_ipv6_and_preserves_timestamps: garante redação de ::1/IPv6
# comprimido sem corromper horários comuns de log.
def test_redact_pii_masks_compressed_ipv6_and_preserves_timestamps() -> None:
    raw = (
        "12:30:45 peer=::1 gw=fe80::1 edge=[2001:db8::1]:8000 "
        "mapped=::ffff:192.0.2.1"
    )
    redacted = redact_pii(raw)
    assert "12:30:45" in redacted
    assert "::1" not in redacted
    assert "fe80::1" not in redacted
    assert "2001:db8::1" not in redacted
    assert "192.0.2.1" not in redacted
    assert redacted.count("[IP_REDACTED]") == 4
