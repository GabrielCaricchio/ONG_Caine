# Responsabilidade da pasta: reúne os testes de carga da ONG CAINE (CLI, executor e GUI).
# Responsabilidade: centraliza parsing, validação CLI, Ctrl+C gracioso e execução dos testes.
from __future__ import annotations

import argparse
import math
import sys
import threading
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

try:
    from load_tests.config import (  # noqa: E402
        TargetConfig,
        TestTypeName,
        build_target_config,
        build_test_profile,
    )
    from load_tests.engine import LoadTestRunner, RoutePacer, normalize_http_url  # noqa: E402
    from load_tests.metrics import TEST_TYPE_GLOSSARY, TestSummary  # noqa: E402
    from load_tests.reporting import (  # noqa: E402
        ReportIOError,
        export_csv_report,
        export_html_report,
        print_live_progress,
        print_terminal_summary,
        save_json_report,
    )
except ModuleNotFoundError as exc:
    if __name__ == "__main__":
        print(
            f"[Erro de importação] Não foi possível localizar o pacote 'load_tests': {exc}",
            file=sys.stderr,
        )
        raise SystemExit(1) from exc
    raise


# Configura stdout/stderr para UTF-8 no Windows sem falhar em terminais redirecionados.
def _configure_console_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            with suppress(AttributeError, OSError, ValueError):
                reconfigure(encoding="utf-8", errors="replace")


# Imprime mensagem protegendo contra UnicodeEncodeError e ausência de console.
def _safe_print(text: str, *, stderr: bool = False) -> None:
    stream = sys.stderr if stderr else sys.stdout
    if stream is None:
        return
    try:
        print(text, file=stream)
    except UnicodeEncodeError:
        enc = getattr(stream, "encoding", None) or "ascii"
        safe = text.encode(enc, errors="replace").decode(enc, errors="replace")
        with suppress(OSError):
            print(safe, file=stream)
    except OSError:
        return


# Valida float estritamente positivo e finito para argumentos CLI.
def _positive_float(raw: str) -> float:
    try:
        value = float(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Valor numérico inválido: {raw}") from exc
    if not math.isfinite(value) or value <= 0.0:
        raise argparse.ArgumentTypeError(f"O valor deve ser maior que zero: {raw}")
    return value


# Valida float não-negativo e finito para pausas CLI.
def _nonneg_float(raw: str) -> float:
    try:
        value = float(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Valor numérico inválido: {raw}") from exc
    if not math.isfinite(value) or value < 0.0:
        raise argparse.ArgumentTypeError(f"O valor não pode ser negativo: {raw}")
    return value


# Valida inteiro positivo para contagem de usuários virtuais.
def _positive_int(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Valor inteiro inválido: {raw}") from exc
    if value <= 0:
        raise argparse.ArgumentTypeError(f"O valor deve ser >= 1: {raw}")
    return value


# Constrói validador argparse para URLs HTTP/HTTPS com normalização automática de http://.
def _http_url_type(*, allow_empty: bool = False) -> Callable[[str], str]:
    def _parse(raw: str) -> str:
        try:
            return normalize_http_url(raw, allow_empty=allow_empty)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(str(exc)) from exc

    return _parse


# Cria parser CLI comum aos scripts individuais e ao executor completo.
def build_common_parser(
    description: str,
    *,
    include_suite_flags: bool = False,
) -> argparse.ArgumentParser:
    """Create a shared CLI ArgumentParser for load test scripts."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--target",
        choices=("local", "vercel"),
        default="local",
        help="Ambiente alvo: local (127.0.0.1:8000) ou vercel (https://ongcaine.vercel.app).",
    )
    parser.add_argument(
        "--api-url",
        type=_http_url_type(allow_empty=False),
        default=None,
        help="Sobrescreve a URL base da API FastAPI.",
    )
    parser.add_argument(
        "--front-url",
        type=_http_url_type(allow_empty=True),
        default=None,
        help="Sobrescreve a URL base do front-end React (vazio desabilita GET /).",
    )
    parser.add_argument(
        "--no-front",
        action="store_true",
        help="Ignora a rota GET / do front-end e testa somente a API.",
    )
    flags_group = parser.add_mutually_exclusive_group()
    flags_group.add_argument(
        "--with-flags",
        dest="include_flags",
        action="store_true",
        default=None,
        help="Força inclusão da rota Node /api/flags mesmo no alvo local.",
    )
    flags_group.add_argument(
        "--no-flags",
        dest="include_flags",
        action="store_false",
        help="Desabilita a rota Node /api/flags mesmo no alvo vercel.",
    )
    parser.add_argument(
        "--admin-key",
        default="",
        help="Chave X-Admin-Key opcional para incluir rotas /api/v1/admin/*.",
    )
    parser.add_argument(
        "--timeout",
        type=_positive_float,
        default=15.0,
        help="Timeout por requisição HTTP em segundos (padrão: 15.0).",
    )
    if not include_suite_flags:
        parser.add_argument(
            "--duration",
            type=_positive_float,
            default=None,
            help="Sobrescreve a duração total do teste em segundos (> 0).",
        )
        parser.add_argument(
            "--users",
            type=_positive_int,
            default=None,
            help="Sobrescreve o número (ou pico) de usuários virtuais simultâneos (>= 1).",
        )
    else:
        parser.add_argument(
            "--cooldown",
            type=_nonneg_float,
            default=8.0,
            help="Pausa em segundos entre Spike e Stress (padrão: 8, >= 0).",
        )
        parser.add_argument(
            "--scale",
            type=_positive_float,
            default=1.0,
            help="Fator multiplicador de duração dos testes na suíte (ex.: 0.5, > 0).",
        )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Não salva o relatório JSON automático em load_tests/reports/.",
    )
    parser.add_argument(
        "--export-html",
        type=Path,
        default=None,
        help="Caminho opcional para exportar relatório HTML.",
    )
    parser.add_argument(
        "--export-csv",
        type=Path,
        default=None,
        help="Caminho opcional para exportar relatório CSV.",
    )
    return parser


# Constrói TargetConfig a partir dos argumentos CLI recebidos.
def target_from_args(args: argparse.Namespace) -> TargetConfig:
    """Build a TargetConfig from parsed CLI arguments."""
    return build_target_config(
        target=args.target,
        api_url=args.api_url,
        front_url=args.front_url,
        include_front=not args.no_front,
        include_node_flags=args.include_flags,
        admin_api_key=args.admin_key,
        timeout_s=args.timeout,
    )


# Executa runner em thread para permitir Ctrl+C gracioso e devolve o resumo (parcial ou final).
def _run_with_ctrl_c(runner: LoadTestRunner, stop_event: threading.Event) -> TestSummary:
    box: dict[str, TestSummary] = {}
    err_box: dict[str, BaseException] = {}

    def target() -> None:
        try:
            box["summary"] = runner.run()
        except BaseException as exc:  # pragma: no cover - proteção defensiva
            err_box["err"] = exc

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    try:
        while worker.is_alive():
            worker.join(timeout=0.2)
    except KeyboardInterrupt:
        stop_event.set()
        _safe_print("\n[!] Interrupção (Ctrl+C) recebida. Finalizando com resumo parcial...")
        with suppress(KeyboardInterrupt):
            worker.join(timeout=3.0)
        if "summary" in box:
            return box["summary"]
        raise

    if "err" in err_box:
        raise err_box["err"]
    if "summary" not in box:
        raise RuntimeError("Execução do motor de carga finalizada sem gerar resumo.")
    return box["summary"]


# Executa um único tipo de teste via CLI, imprime progresso/resumo e salva relatórios.
def execute_single_test(
    test_type: TestTypeName,
    *,
    cfg: TargetConfig,
    duration_s: float | None = None,
    users: int | None = None,
    save_report: bool = True,
    export_html_path: Path | None = None,
    export_csv_path: Path | None = None,
    shared_pacer: RoutePacer | None = None,
    run_preflight: bool = True,
    stop_event: threading.Event | None = None,
) -> TestSummary:
    """Execute one load test profile and print/persist its results."""
    _configure_console_streams()
    if test_type not in TEST_TYPE_GLOSSARY:
        raise ValueError(f"Tipo de teste inválido: {test_type!r}")
    profile = build_test_profile(test_type, duration_s=duration_s, users=users)
    info = TEST_TYPE_GLOSSARY[test_type]
    _safe_print(
        f"\n>> Iniciando {profile.title} | Alvo: {cfg.target.upper()} ({cfg.api_base_url})"
    )
    if cfg.front_base_url and cfg.include_front:
        _safe_print(f"  Front-end: {cfg.front_base_url}")
    for note in cfg.discovery_notes:
        _safe_print(f"  [Info] {note}")
    _safe_print(f"  O que é: {info['what_is']}")
    _safe_print(f"  Para que serve: {info['purpose']}\n")

    local_stop = stop_event or threading.Event()
    runner = LoadTestRunner(
        cfg,
        profile,
        on_tick=print_live_progress,
        stop_event=local_stop,
        shared_pacer=shared_pacer,
        run_preflight=run_preflight,
    )
    summary = _run_with_ctrl_c(runner, local_stop)
    print_terminal_summary(summary)

    if save_report:
        saved = save_json_report(summary, prefix=test_type)
        if saved is not None:
            _safe_print(f"  Histórico JSON salvo em: {saved}")
    if export_html_path is not None:
        html_file = export_html_report(summary, export_html_path)
        _safe_print(f"  Relatório HTML exportado em: {html_file}")
    if export_csv_path is not None:
        csv_file = export_csv_report(summary, export_csv_path)
        _safe_print(f"  Relatório CSV exportado em: {csv_file}")
    return summary


# Ponto de entrada padrão para cada arquivo individual de teste.
def run_test_cli(test_type: TestTypeName) -> int:
    """Parse CLI args, run the given test type, and return exit code (0=ok, 1=falha, 130=Ctrl+C)."""
    _configure_console_streams()
    if test_type not in TEST_TYPE_GLOSSARY:
        _safe_print(f"\n[Erro de configuração] Tipo de teste inválido: {test_type!r}", stderr=True)
        return 1

    info = TEST_TYPE_GLOSSARY[test_type]
    parser = build_common_parser(f"{info['title']} — {info['purpose']}")
    stop_event = threading.Event()
    try:
        args = parser.parse_args()
        cfg = target_from_args(args)
        summary = execute_single_test(
            test_type,
            cfg=cfg,
            duration_s=args.duration,
            users=args.users,
            save_report=not args.no_save,
            export_html_path=args.export_html,
            export_csv_path=args.export_csv,
            stop_event=stop_event,
        )
    except KeyboardInterrupt:
        _safe_print("\n[!] Execução interrompida pelo usuário.", stderr=True)
        return 130
    except ReportIOError as exc:
        _safe_print(f"\n[Erro ao exportar relatório] {exc}", stderr=True)
        return 1
    except (ValueError, OSError, RuntimeError) as exc:
        _safe_print(f"\n[Erro na execução do teste] {exc}", stderr=True)
        return 1
    except Exception as exc:
        _safe_print(
            f"\n[Erro inesperado na execução] {type(exc).__name__}: {exc}", stderr=True
        )
        return 1

    if summary.cancelled:
        return 130
    return 1 if summary.verdict == "FALHA" else 0


# Ponto de entrada seguro quando o módulo é executado diretamente pelo botão Play da IDE.
def main() -> int:
    """Display shared CLI helper status and available test commands when invoked directly."""
    _configure_console_streams()
    try:
        parser = build_common_parser("Validador CLI compartilhado de testes de carga")
        _safe_print("[load_tests/cli_common.py] Módulo compartilhado de parser e execução CLI.")
        _safe_print(
            f"  Parser CLI inicializado ({len(parser._actions)} opções) e "
            f"{len(TEST_TYPE_GLOSSARY)} perfis registrados."
        )
        _safe_print("\nScripts executáveis disponíveis:")
        _safe_print("  - Interface gráfica: python load_tests/gui_app.py")
        _safe_print("  - Suíte completa:    python load_tests/run_all.py --target local")
        _safe_print("  - Smoke test:        python load_tests/smoke_test.py --target local")
        _safe_print("  - Load test:         python load_tests/load_test.py --target local")
        _safe_print("  - Stress test:       python load_tests/stress_test.py --target local")
        _safe_print("  - Spike test:        python load_tests/spike_test.py --target local")
        _safe_print("  - Soak test:         python load_tests/soak_test.py --target local")
        return 0
    except KeyboardInterrupt:
        _safe_print("\n[!] Execução interrompida pelo usuário.", stderr=True)
        return 130
    except Exception as exc:
        _safe_print(
            f"\n[Erro inesperado em cli_common.py] {type(exc).__name__}: {exc}", stderr=True
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
