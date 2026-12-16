# Responsabilidade da pasta: reúne os testes de carga da ONG CAINE (CLI, executor e GUI).
# Responsabilidade deste arquivo: executa o Smoke Test (verificação mínima de fumaça).
from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from load_tests.cli_common import run_test_cli  # noqa: E402


# Executa o Smoke Test via linha de comando ou execução direta do arquivo Python.
def main() -> int:
    """Run the Smoke Test from the command line."""
    return run_test_cli("smoke")


if __name__ == "__main__":
    raise SystemExit(main())
