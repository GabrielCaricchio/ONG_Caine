FROM python:3.14-slim 

WORKDIR /app # Define /app como diretório de trabalho padrão para as próximas instruções

COPY --from=ghcr.io/astral-sh/uv:0.6.14 /uv /usr/local/bin/uv 

COPY pyproject.toml uv.lock ./ 
RUN uv export --frozen --no-dev --no-hashes -o requirements.txt \
    && uv pip install --system --no-cache -r requirements.txt \
    && rm -f requirements.txt
# Exporta dependências travadas (--frozen) sem dev (--no-dev), instala no Python global sem cache e remove o arquivo temporário

COPY app ./app 

RUN useradd --create-home --shell /bin/sh appuser # Cria usuário sem privilégios administrativos com home e /bin/sh
USER appuser # Passa a executar os comandos e o container com 'appuser' (não-root)

EXPOSE 8000 

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health')" || exit 1
# Verifica a cada 30s (após 10s iniciais) se o endpoint de health responde; falha após 3 tentativas (timeout de 5s cada)

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
# Comando padrão ao iniciar o container: roda a app ASGI em todas as interfaces na porta 8000 respeitando headers de proxy