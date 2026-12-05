# Responsabilidade da pasta: contém testes unitários, de integração e de segurança do back-end.
# Responsabilidade deste arquivo: implementa a parte correspondente de conftest.
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings


# api_client: função assíncrona; recebe nenhum; retorna não especificado explicitamente.
@pytest.fixture
async def api_client():
    from app.main import create_app

    app = create_app(settings=Settings(app_env="test"))
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        yield client
    await app.state.db.close()
