# Responsabilidade da pasta: reúne os testes de carga da ONG CAINE (CLI, executor e GUI).
# Responsabilidade deste arquivo: expõe metadados e módulos principais do pacote load_tests.
"""Suíte de testes de carga da plataforma ONG CAINE (Local e Vercel)."""

from __future__ import annotations

__all__ = [
    "VERCEL_SITE_URL",
    "LOCAL_API_URL",
    "LOCAL_FRONT_URL",
]

from load_tests.config import LOCAL_API_URL, LOCAL_FRONT_URL, VERCEL_SITE_URL
