# Responsabilidade da pasta: reúne os testes de carga da ONG CAINE (CLI, executor e GUI).
# Responsabilidade deste arquivo: executa todos os 5 testes em sequência e consolida resultados.
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from load_tests.cli_common import (  # noqa: E402
    build_common_parser,
    execute_single_test,
    target_from_args,
)
from load_tests.config import TestTypeName, build_test_profile  # noqa: E402
from load_tests.engine import RoutePacer, preflight_check  # noqa: E402
from load_tests.metrics import TestSummary  # noqa: E402
from load_tests.reporting import (  # noqa: E402
    ReportIOError,
    export_csv_report,
    export_html_report,
    save_json_report,
)

SUITE_ORDER: tuple[TestTypeName, ...] = ("smoke", "load", "soak", "spike", "stress")


# Imprime tabela comparativa final entre os 5 tipos de teste executados.
def print_suite_comparison(summaries: list[TestSummary]) -> None:
    """Print consolidated comparison table for the full suite."""
    line = "=" * 86
    print(f"\n{line}")
    print("  RESUMO CONSOLIDADO DA SUÍTE COMPLETA DE TESTES DE CARGA — ONG CAINE")
    print(line)
    print(
        f"  {'Teste':<28} {'Status':<10} {'Reqs':>6} {'RPS':>6} "
        f"{'p50(ms)':>8} {'p95(ms)':>8} {'429':>5} {'5xx':>5}"
    )
    print("  " + "-" * 82)
    for item in summaries:
        print(
            f"  {item.title[:27]:<28} {item.verdict:<10} {item.total_requests:>6} "
            f"{item.rps:>6.1f} {item.p50_ms:>8.1f} {item.p95_ms:>8.1f} "
            f"{item.rate_limit_count:>5} {item.server_error_count:>5}"
        )
    print(line)


# Executa sequencialmente Smoke -> Load -> Stress -> Spike -> Soak e consolida relatórios.
def main() -> int:
    """Run all five load tests sequentially and produce consolidated output."""
    parser = build_common_parser(
        "Executa toda a suíte de testes de carga (Smoke, Load, Soak, Spike e Stress).",
        include_suite_flags=True,
    )
    args = parser.parse_args()
    cfg = target_from_args(args)
    scale = max(0.2, float(args.scale))

    pre = preflight_check(cfg)
    cfg.discovery_notes = pre.warnings
    if not pre.reachable:
        print(f"\n[!] API inacessível em {cfg.api_base_url}.")
        for note in pre.warnings:
            print(f"    - {note}")
        return 1

    shared_pacer = RoutePacer(cfg.safe_route_rpm)
    stop_event = threading.Event()
    interrupted = False

    summaries: list[TestSummary] = []
    for idx, test_type in enumerate(SUITE_ORDER):
        base_profile = build_test_profile(test_type)
        scaled_duration = round(base_profile.total_duration_s * scale, 1)
        try:
            summary = execute_single_test(
                test_type,
                cfg=cfg,
                duration_s=scaled_duration,
                save_report=False,
                shared_pacer=shared_pacer if test_type in {"smoke", "load", "soak"} else None,
                run_preflight=False,
                stop_event=stop_event,
            )
        except KeyboardInterrupt:
            interrupted = True
            break
        summaries.append(summary)
        if summary.cancelled:
            interrupted = True
            break

        if test_type == "smoke" and summary.verdict == "FALHA":
            print("\n[!] Smoke Test falhou. Interrompendo suíte para evitar carga excessiva.")
            break

        # Pausa curta entre Spike e Stress para alívio parcial da janela de rate limit.
        if test_type == "spike" and idx < len(SUITE_ORDER) - 1 and args.cooldown > 0:
            print(f"\n... Aguardando {args.cooldown:.0f}s antes do próximo teste...")
            try:
                time.sleep(args.cooldown)
            except KeyboardInterrupt:
                interrupted = True
                break

    if summaries:
        print_suite_comparison(summaries)
    if not args.no_save and summaries:
        saved = save_json_report(summaries, prefix="suite")
        if saved is not None:
            print(f"  Relatório consolidado JSON salvo em: {saved}")
    try:
        if args.export_html and summaries:
            html_file = export_html_report(summaries, args.export_html)
            print(f"  Relatório consolidado HTML exportado em: {html_file}")
        if args.export_csv and summaries:
            csv_file = export_csv_report(summaries, args.export_csv)
            print(f"  Relatório consolidado CSV exportado em: {csv_file}")
    except ReportIOError as exc:
        print(f"\n[Erro ao exportar relatório] {exc}", file=sys.stderr)
        return 1

    if interrupted:
        return 130
    return 1 if any(s.verdict == "FALHA" for s in summaries) else 0


if __name__ == "__main__":
    raise SystemExit(main())
