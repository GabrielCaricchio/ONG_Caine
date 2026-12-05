# Responsabilidade da pasta: define modelos, contratos de persistência e implementação do
# repositório.
# Responsabilidade deste arquivo: implementa a parte correspondente de __init__.
"""Cloud Firestore persistence models and repositories."""

from app.db.memory_repository import InMemoryRepository
from app.db.repository import DatabaseRepository, FirestoreRepository, get_db_repo

__all__ = [
    "DatabaseRepository",
    "FirestoreRepository",
    "InMemoryRepository",
    "get_db_repo",
]
