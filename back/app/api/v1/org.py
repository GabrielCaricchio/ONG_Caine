# Responsabilidade da pasta: define os endpoints HTTP da API, valida parâmetros e escolhe
# respostas.
# Responsabilidade deste arquivo: fornece informações institucionais públicas e canais
# configurados.
from __future__ import annotations

import re

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from app.core.config import Settings
from app.core.security import respond_with_public_cache

router = APIRouter(prefix="/org", tags=["org"])
_DIGITS_RE = re.compile(r"\D+")


# Esquema dos dados institucionais usados pela interface para exibir canais e forma de pagamento.
# Inclui name, tagline, slogan, location, instagram_url, whatsapp_url,
# facebook_url, public_email, ....
class OrgInfoResponse(BaseModel):
    name: str
    tagline: str
    slogan: str
    location: str
    instagram_url: str
    whatsapp_url: str
    facebook_url: str
    public_email: str
    public_phone: str
    cnpj: str = ""
    dpo_email: str = ""
    privacy_policy_version: str = "2026-12"
    contact_retention_days: int = 180
    donation_pii_retention_days: int = 1825
    pix_only: bool
    payment_provider: str
    pix_key: str = ""


# Monta dados institucionais com valores padrão e canais configuráveis vindos das settings.
@router.get("/info", response_model=OrgInfoResponse)
async def get_org_info(request: Request, response: Response) -> OrgInfoResponse | Response:
    settings: Settings = request.app.state.settings
    wa_digits = _DIGITS_RE.sub("", settings.org_whatsapp_digits)
    should_expose_pix_key = (
        settings.expose_pix_key_publicly
        or settings.payment_provider == "static_pix"
        or not settings.asaas_api_key.strip()
    )
    payload = OrgInfoResponse(
        name="ONG CAINE",
        tagline="ONG CAINE | PCD E TEA",
        slogan="Inclusão, acolhimento e oportunidades.",
        location="Jaboatão dos Guararapes – PE",
        instagram_url="https://www.instagram.com/ongcaine/",
        whatsapp_url=f"https://wa.me/{wa_digits}" if wa_digits else "",
        facebook_url=settings.org_facebook_url.strip(),
        public_email=settings.org_public_email.strip(),
        public_phone=settings.org_public_phone.strip(),
        cnpj=settings.org_cnpj.strip(),
        dpo_email=(settings.org_dpo_email.strip() or settings.org_public_email.strip()),
        privacy_policy_version=settings.lgpd_policy_version.strip(),
        contact_retention_days=settings.lgpd_contact_retention_days,
        donation_pii_retention_days=settings.lgpd_donation_pii_retention_days,
        pix_only=True,
        payment_provider=settings.payment_provider,
        pix_key=settings.pix_key.strip() if should_expose_pix_key else "",
    )
    return respond_with_public_cache(
        request,
        response,
        payload,
        max_age=60,
        s_maxage=300,
        stale_while_revalidate=600,
    )
