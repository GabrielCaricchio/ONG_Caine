# Responsabilidade da pasta: centraliza configuração, segurança, logging e regras transversais.
# Responsabilidade: valida CPF e aplica proteções HTTP à API.
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import logging
import re
from collections.abc import Awaitable, Callable, Sequence
from typing import Annotated

from fastapi import Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from limits import RateLimitItem
from limits import parse as parse_rate_limit
from limits.storage import MemoryStorage, Storage, storage_from_string
from limits.strategies import FixedWindowRateLimiter
from pydantic import BaseModel
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_NON_DIGITS_RE = re.compile(r"\D+")
_ADMIN_AUTH_LIMIT: RateLimitItem = parse_rate_limit("5/minute")
logger = logging.getLogger(__name__)

_IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


# Converte textos de IP ou CIDR em redes imutáveis ignorando entradas inválidas.
def _parse_trusted_networks(entries: Sequence[str]) -> list[_IPNetwork]:
    networks: list[_IPNetwork] = []
    for raw in entries:
        cleaned = raw.strip()
        if not cleaned:
            continue
        try:
            networks.append(ipaddress.ip_network(cleaned, strict=False))
        except ValueError:
            logger.warning("Ignoring invalid trusted proxy entry: %s", cleaned)
    return networks


# Retorna o endereço IP normalizado se a string representar um IP válido, ou None caso contrário.
def _parse_ip(raw_ip: str) -> str | None:
    candidate = raw_ip.strip()
    if not candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


# Verifica se o endereço pertence a alguma rede de proxy reverso confiável.
def _is_trusted_ip(ip_str: str | None, networks: Sequence[_IPNetwork]) -> bool:
    if not ip_str or not networks:
        return False
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return any(addr in net for net in networks)


# Resolve o IP real do cliente com proteção contra falsificação de cabeçalhos em proxy/CDN.
def resolve_client_ip(
    request: Request,
    *,
    trusted_proxy_ips: Sequence[str] = (),
    trust_vercel_headers: bool = False,
) -> str:
    """Resolve client IP from trusted Vercel/reverse-proxy headers without allowing spoofing."""
    peer_ip = _parse_ip(request.client.host) if request.client and request.client.host else None

    if trust_vercel_headers:
        vercel_xff = request.headers.get("x-vercel-forwarded-for", "")
        for part in vercel_xff.split(","):
            parsed = _parse_ip(part)
            if parsed:
                return parsed
        real_ip = _parse_ip(request.headers.get("x-real-ip", ""))
        if real_ip:
            return real_ip

    networks = _parse_trusted_networks(trusted_proxy_ips)
    if _is_trusted_ip(peer_ip, networks):
        cf_ip = _parse_ip(request.headers.get("cf-connecting-ip", ""))
        if cf_ip:
            return cf_ip
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            candidates = [_parse_ip(part) for part in xff.split(",")]
            valid_candidates = [ip for ip in candidates if ip]
            for ip in reversed(valid_candidates):
                if not _is_trusted_ip(ip, networks):
                    return ip
            if valid_candidates:
                return valid_candidates[-1]
        real_ip = _parse_ip(request.headers.get("x-real-ip", ""))
        if real_ip:
            return real_ip

    return peer_ip or (request.client.host if request.client else "unknown")


# Constrói armazenamento de rate limit distribuído (Redis) ou em memória conforme configuração.
def build_rate_limit_storage(
    *,
    redis_url: str = "",
    backend: str = "auto",
) -> Storage:
    """Build rate-limit storage backend with safe fallback unless Redis is strictly required."""
    cleaned_url = redis_url.strip()
    if backend == "memory" or not cleaned_url:
        return MemoryStorage()
    try:
        storage = storage_from_string(cleaned_url)
        if not isinstance(storage, Storage):
            raise TypeError(f"Unsupported async rate-limit storage: {type(storage).__name__}")
        return storage
    except Exception as exc:
        if backend == "redis":
            raise RuntimeError(
                f"Falha ao inicializar Redis para rate limit ({type(exc).__name__})."
            ) from exc
        logger.warning(
            "Redis rate-limit storage unavailable (%s); falling back to MemoryStorage.",
            type(exc).__name__,
        )
        return MemoryStorage()


# Normaliza o CPF para onze dígitos, valida os verificadores e rejeita identificadores inválidos.
def validate_cpf(raw_cpf: str) -> str:
    """Validate a Brazilian CPF and return normalized 11 digits."""
    digits = _NON_DIGITS_RE.sub("", raw_cpf or "")
    if len(digits) != 11 or len(set(digits)) == 1:
        raise ValueError("CPF invalido.")

    for check_idx in (9, 10):
        total = sum(int(digits[i]) * (check_idx + 1 - i) for i in range(check_idx))
        expected = (total * 10) % 11
        if expected == 10:
            expected = 0
        if int(digits[check_idx]) != expected:
            raise ValueError("CPF invalido.")
    return digits


# Gera HMAC-SHA256 com salt e finalidade opcional para indexar dados sem expor valor original.
def hash_pii(value: str, *, salt: str, purpose: str = "") -> str:
    """Compute a non-reversible HMAC-SHA256 digest for LGPD-safe indexing."""
    scoped = f"{purpose}:{value}" if purpose else value
    return hmac.new(salt.encode("utf-8"), scoped.encode("utf-8"), hashlib.sha256).hexdigest()


# Mascara o CPF para exibição, preservando apenas os dois últimos dígitos.
def mask_document(digits: str) -> str:
    """Mask CPF digits for display/audit without exposing full identifier."""
    clean = _NON_DIGITS_RE.sub("", digits)
    if len(clean) != 11:
        return "***"
    return f"***.***.***-{clean[-2:]}"


# Autoriza endpoints administrativos por comparação constante e retorna erros sem revelar a chave.
# require_admin_key: função; recebe request (Request), x_admin_key (Annotated[str | None,
# Header(alias='X-Admin-Key')]); retorna None.
def require_admin_key(
    request: Request,
    x_admin_key: Annotated[str | None, Header(alias="X-Admin-Key")] = None,
) -> None:
    """Verify admin API key in constant time without leaking configuration."""
    expected = str(request.app.state.settings.admin_api_key or "")
    if not expected:
        raise HTTPException(status_code=503, detail="Acesso administrativo nao configurado.")
    if not x_admin_key or not hmac.compare_digest(x_admin_key, expected):
        raise HTTPException(status_code=401, detail="Credencial administrativa invalida.")


# Middleware ASGI que rejeita corpos maiores que o limite durante o streaming antes do buffer.
class RequestSizeLimitMiddleware:
    """Reject oversized request bodies incrementally before JSON parsing to prevent memory DoS."""

# Guarda a aplicação ASGI e o limite de bytes aplicado às requisições HTTP.
    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        self.app = app
        self._max_bytes = max_bytes

# Envia resposta JSON de erro diretamente quando o payload é inválido ou excede o teto.
    @staticmethod
    async def _send_error(send: Send, *, status_code: int, detail: str) -> None:
        response = JSONResponse(status_code=status_code, content={"detail": detail})
        await response(
            {"type": "http", "asgi": {"version": "3.0"}, "headers": []},
            _noop_receive,
            send,
        )

# Intercepta o recebimento de chunks HTTP e interrompe imediatamente se o teto de bytes for violado.
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        raw_cl = headers.get(b"content-length")
        if raw_cl is not None:
            try:
                if int(raw_cl.decode("latin-1")) > self._max_bytes:
                    await self._send_error(
                        send,
                        status_code=413,
                        detail="Payload excede o limite permitido.",
                    )
                    return
            except (ValueError, UnicodeDecodeError):
                await self._send_error(
                    send,
                    status_code=400,
                    detail="Content-Length invalido.",
                )
                return

        received_bytes = 0
        buffered_messages: list[Message] = []
        more_body = True

        while more_body:
            message = await receive()
            msg_type = message.get("type")
            if msg_type == "http.disconnect":
                return
            if msg_type != "http.request":
                buffered_messages.append(message)
                continue
            chunk = message.get("body", b"")
            received_bytes += len(chunk)
            if received_bytes > self._max_bytes:
                await self._send_error(
                    send,
                    status_code=413,
                    detail="Payload excede o limite permitido.",
                )
                return
            buffered_messages.append(message)
            more_body = bool(message.get("more_body", False))

        async def _replay_receive() -> Message:
            if buffered_messages:
                return buffered_messages.pop(0)
            return await receive()

        await self.app(scope, _replay_receive, send)


# Receptor vazio auxiliar utilizado ao responder diretamente de dentro do middleware ASGI.
async def _noop_receive() -> Message:
    return {"type": "http.request", "body": b"", "more_body": False}


# Limita chamadas por IP, método e caminho usando janela fixa em memória ou Redis distribuído.
class RateLimitMiddleware(BaseHTTPMiddleware):
    """Deterministic per-IP/per-route rate limiter independent of FastAPI router wrappers."""

# Inicializa armazenamento, lista de proxies confiáveis e regra de limite padrão do middleware.
    def __init__(
        self,
        app: ASGIApp,
        *,
        default_limit: str,
        redis_url: str = "",
        rate_limit_backend: str = "auto",
        trusted_proxy_ips: Sequence[str] = (),
        trust_vercel_headers: bool = False,
        storage: Storage | None = None,
    ) -> None:
        super().__init__(app)
        self._storage: Storage = storage or build_rate_limit_storage(
            redis_url=redis_url,
            backend=rate_limit_backend,
        )
        self._limiter = FixedWindowRateLimiter(self._storage)
        self._default_rule: RateLimitItem = parse_rate_limit(default_limit)
        self._admin_auth_rule = _ADMIN_AUTH_LIMIT
        self._trusted_proxy_ips = tuple(trusted_proxy_ips)
        self._trust_vercel_headers = trust_vercel_headers

# Retorna 429 quando o cliente excede a cota; senão encaminha a requisição à aplicação.
# dispatch: função assíncrona; recebe a própria instância (`self`), request (Request), call_next
# (Callable[[Request], Awaitable[Response]]); retorna Response.
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        client_ip = resolve_client_ip(
            request,
            trusted_proxy_ips=self._trusted_proxy_ips,
            trust_vercel_headers=self._trust_vercel_headers,
        )
        bucket_key = f"{client_ip}:{request.method}:{request.url.path}"
        if not self._limiter.hit(self._default_rule, bucket_key):
            return JSONResponse(
                status_code=429,
                content={"detail": "Muitas requisicoes. Tente novamente em instantes."},
                headers={"Retry-After": "60"},
            )
        path = request.url.path
        auth_scope: str | None = None
        if path == "/api/v1/admin" or path.startswith("/api/v1/admin/"):
            auth_scope = "admin-auth"
        elif path.startswith("/api/v1/webhooks/"):
            auth_scope = "webhook-auth"
        elif path.startswith("/api/v1/internal/"):
            auth_scope = "internal-auth"

        auth_bucket_key = f"{client_ip}:{auth_scope}" if auth_scope else ""
        if auth_scope and not self._limiter.test(
            self._admin_auth_rule,
            auth_bucket_key,
        ):
            return JSONResponse(
                status_code=429,
                content={"detail": "Muitas tentativas de acesso. Tente novamente em instantes."},
                headers={"Retry-After": "60"},
            )

        response = await call_next(request)
        if auth_scope and response.status_code == 401:
            self._limiter.hit(self._admin_auth_rule, auth_bucket_key)
        return response


# Adiciona cabeçalhos de defesa a cada resposta, incluindo HSTS quando executado em produção.
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Apply baseline OWASP security headers to every HTTP response."""

# Registra se a aplicação está em produção para habilitar o cabeçalho HSTS.
    def __init__(self, app: ASGIApp, *, is_production: bool = False) -> None:
        super().__init__(app)
        self._is_production = is_production

# Acrescenta cabeçalhos de segurança à resposta produzida pelo restante da aplicação.
# dispatch: função assíncrona; recebe a própria instância (`self`), request (Request), call_next
# (Callable[[Request], Awaitable[Response]]); retorna Response.
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        response.headers.setdefault("Cache-Control", "no-store, private")
        if self._is_production:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response


# Preserva cabeçalhos Vary existentes e garante Origin para evitar cache poisoning de CORS na CDN.
def _merge_vary_origin(existing: str | None) -> str:
    if not existing:
        return "Origin"
    parts = [part.strip() for part in existing.split(",") if part.strip()]
    if any(part.lower() == "origin" for part in parts):
        return ", ".join(parts)
    parts.append("Origin")
    return ", ".join(parts)


# Aplica Cache-Control público, gera ETag determinístico e responde 304 para If-None-Match.
def respond_with_public_cache[ModelT: BaseModel](
    request: Request,
    response: Response,
    payload: ModelT,
    *,
    max_age: int,
    s_maxage: int | None = None,
    stale_while_revalidate: int | None = None,
) -> ModelT | Response:
    """Attach public Cache-Control/ETag headers and short-circuit 304 Not Modified responses."""
    directives = ["public", f"max-age={max_age}"]
    if s_maxage is not None:
        directives.append(f"s-maxage={s_maxage}")
    if stale_while_revalidate is not None:
        directives.append(f"stale-while-revalidate={stale_while_revalidate}")
    if max_age == 0 and s_maxage is None:
        directives.append("must-revalidate")
    cache_control = ", ".join(directives)
    digest = hashlib.sha256(payload.model_dump_json().encode("utf-8")).hexdigest()[:16]
    etag = f'"{digest}"'
    vary_value = _merge_vary_origin(response.headers.get("Vary"))
    response.headers["Cache-Control"] = cache_control
    response.headers["ETag"] = etag
    response.headers["Vary"] = vary_value

    if_none_match = request.headers.get("if-none-match", "")
    if if_none_match:
        tags = [tag.strip().removeprefix("W/") for tag in if_none_match.split(",")]
        if "*" in tags or etag in tags:
            return Response(
                status_code=304,
                headers={
                    "Cache-Control": cache_control,
                    "ETag": etag,
                    "Vary": vary_value,
                },
            )
    return payload
