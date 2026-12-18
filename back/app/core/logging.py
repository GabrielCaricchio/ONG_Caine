# Responsabilidade da pasta: centraliza configuração, segurança, logging e regras transversais.
# Responsabilidade: mascara dados pessoais e segredos antes de gravar logs.
from __future__ import annotations

import ipaddress
import logging
import re

_CPF_FORMATTED_RE = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
_CPF_DIGITS_RE = re.compile(r"(?<!\d)\d{11}(?!\d)")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(
    r"(?:\+?55[\s-]*)?(?:\(\d{2}\)[\s-]*|\b\d{2}[\s-]+)\d{4,5}[-\s]?\d{4}\b"
)
_IPV4_RE = re.compile(
    r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"
)
_IPV6_CANDIDATE_RE = re.compile(
    r"(?<![0-9A-Za-z:])(?:[0-9a-fA-F]{0,4}:){2,7}(?:[0-9a-fA-F]{0,4}|(?:\d{1,3}\.){3}\d{1,3})(?![0-9A-Za-z:])"
)
_SECRET_RE = re.compile(
    r"(?:sk|pk|whsec)_(?:live|test)?_?[0-9A-Za-z]{8,}"
    r"|\$aact_(?:prod|hmlg|sandbox)_[A-Za-z0-9_=-]{8,}"
    r"|Bearer\s+[A-Za-z0-9._~+/-]{8,}=*"
    r"|(?:X-Admin-Key|asaas-access-token|access_token)\s*[:=]\s*[^\s,;\"']+"
    ,
    re.IGNORECASE,
)


# Valida candidato IPv6 via ipaddress (cobrindo notação comprimida :: sem afetar horários).
def _replace_ipv6_if_valid(match: re.Match[str]) -> str:
    candidate = match.group(0)
    try:
        ipaddress.IPv6Address(candidate)
    except ValueError:
        return candidate
    return "[IP_REDACTED]"


# Substitui CPFs, e-mails, telefones, IPs e tokens identificáveis antes de emitir uma mensagem.
def redact_pii(text: str) -> str:
    """Redact Brazilian CPFs, emails, phones, IPv4/IPv6 addresses, and secrets from logs."""
    cleaned = _SECRET_RE.sub("[SECRET_REDACTED]", text)
    cleaned = _CPF_FORMATTED_RE.sub("[CPF_REDACTED]", cleaned)
    cleaned = _CPF_DIGITS_RE.sub("[CPF_REDACTED]", cleaned)
    cleaned = _EMAIL_RE.sub("[EMAIL_REDACTED]", cleaned)
    cleaned = _PHONE_RE.sub("[PHONE_REDACTED]", cleaned)
    cleaned = _IPV6_CANDIDATE_RE.sub(_replace_ipv6_if_valid, cleaned)
    cleaned = _IPV4_RE.sub("[IP_REDACTED]", cleaned)
    return cleaned


# Formatador que aplica redact_pii à linha completa produzida pelo sistema de logging.
class PiiRedactingFormatter(logging.Formatter):
    """Logging formatter that strips PII before writing log lines."""

# Formata um registro de log e devolve o texto com dados sensíveis mascarados.
    def format(self, record: logging.LogRecord) -> str:
        return redact_pii(super().format(record))


# Configura handler seguro no logger raiz, silencia URLs de httpx/httpcore e protege uvicorn.
def configure_logging() -> None:
    formatter = PiiRedactingFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)

    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uv_logger = logging.getLogger(logger_name)
        for uv_handler in uv_logger.handlers:
            uv_handler.setFormatter(formatter)
