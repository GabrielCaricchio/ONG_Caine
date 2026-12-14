# Responsabilidade da pasta: reúne os testes de carga da ONG CAINE (CLI, executor e GUI).
# Responsabilidade: formata resultados no terminal e salva/exporta relatórios com proteção I/O.
from __future__ import annotations

import csv
import html
import json
import logging
import sys
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from typing import Any

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

try:
    from load_tests.config import REPORTS_DIR  # noqa: E402
    from load_tests.metrics import (  # noqa: E402
        METRIC_GLOSSARY,
        TEST_TYPE_GLOSSARY,
        TestSummary,
    )
except ModuleNotFoundError as exc:
    if __name__ == "__main__":
        print(
            f"[Erro de importação] Não foi possível localizar o pacote 'load_tests': {exc}",
            file=sys.stderr,
        )
        raise SystemExit(1) from exc
    raise

logger = logging.getLogger(__name__)
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


# Exceção lançada quando uma exportação explícita (CSV/HTML) falha ao gravar em disco.
class ReportIOError(RuntimeError):
    """Raised when an explicit report export fails due to path or I/O permissions."""


# Configura stdout/stderr para UTF-8 no Windows sem falhar em terminais redirecionados.
def _configure_console_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            with suppress(AttributeError, OSError, ValueError):
                reconfigure(encoding="utf-8", errors="replace")


# Imprime texto no terminal tratando falhas de encoding e ausência de console no Windows.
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


# Protege células de texto contra interpretação como fórmula ao abrir o CSV no Excel.
def _sanitize_csv_cell(value: object) -> object:
    if isinstance(value, str) and value.startswith(_CSV_FORMULA_PREFIXES):
        return f"'{value}"
    return value


def _snap_float(snap: dict[str, Any], key: str, default: float = 0.0) -> float:
    raw = snap.get(key, default)
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default


def _snap_int(snap: dict[str, Any], key: str, default: int = 0) -> int:
    raw = snap.get(key, default)
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


# Imprime progresso compacto durante execuções via terminal.
def print_live_progress(snap: dict[str, Any]) -> None:
    """Print single-line live progress for CLI runs."""
    elapsed_s = _snap_float(snap, "elapsed_s")
    planned_s = _snap_float(snap, "planned_s")
    stage = str(snap.get("stage") or "Execução")
    concurrency = _snap_int(snap, "concurrency")
    total_requests = _snap_int(snap, "total_requests")
    rps = _snap_float(snap, "rps")
    p95_ms = _snap_float(snap, "p95_ms")
    rate_limit_count = _snap_int(snap, "rate_limit_count")
    server_error_count = _snap_int(snap, "server_error_count")
    _safe_print(
        f"  [{elapsed_s:5.1f}s/{planned_s:4.0f}s] "
        f"{stage} | VUs={concurrency} | "
        f"Reqs={total_requests} | RPS={rps:5.1f} | "
        f"p95={p95_ms:6.1f}ms | 429={rate_limit_count} | "
        f"Err={server_error_count}"
    )


# Exibe resumo completo no terminal com métricas, breakdown por rota e diagnóstico.
def print_terminal_summary(summary: TestSummary) -> None:
    """Render a clean human-readable load test report to stdout."""
    line = "=" * 78
    _safe_print(f"\n{line}")
    _safe_print(f"  {summary.title} [{summary.verdict}]  |  Alvo: {summary.target.upper()}")
    front_txt = f"  |  Front: {summary.front_base_url}" if summary.front_base_url else ""
    _safe_print(f"  API: {summary.api_base_url}{front_txt}")
    _safe_print(line)
    _safe_print(
        f"  Duração: {summary.duration_s:.1f}s | Pico VUs: {summary.peak_concurrency} | "
        f"Total Reqs: {summary.total_requests} | RPS: {summary.rps:.2f} | "
        f"Vazão: {summary.throughput_kbps:.1f} KB/s"
    )
    _safe_print(
        f"  Status : 2xx={summary.ok_count} | 429(RateLimit)={summary.rate_limit_count} | "
        f"4xx={summary.client_error_count} | 5xx/Rede={summary.server_error_count}"
    )
    _safe_print(
        f"  Latência (ms): min={summary.min_ms:.1f} | méd={summary.avg_ms:.1f} | "
        f"p50={summary.p50_ms:.1f} | p90={summary.p90_ms:.1f} | "
        f"p95={summary.p95_ms:.1f} | p99={summary.p99_ms:.1f} | máx={summary.max_ms:.1f}"
    )
    if summary.rate_limit_count > 0 and summary.ok_count > 0:
        _safe_print(
            f"  Latência só 2xx: p50={summary.p50_2xx_ms:.1f} ms | "
            f"p95={summary.p95_2xx_ms:.1f} ms (exclui rejeições rápidas 429)"
        )
    _safe_print(
        f"  Cold Start vs Warm: início={summary.cold_start_avg_ms:.1f} ms | "
        f"aquecido={summary.warm_avg_ms:.1f} ms"
    )

    if summary.endpoints:
        _safe_print("\n  Desempenho por Endpoint:")
        _safe_print(
            f"  {'Rota':<34} {'Reqs':>6} {'2xx':>6} {'429':>5} "
            f"{'Err':>5} {'p50(ms)':>9} {'p95(ms)':>9}"
        )
        _safe_print("  " + "-" * 76)
        for ep in summary.endpoints:
            err_n = ep.client_error_count + ep.server_error_count
            _safe_print(
                f"  {ep.label:<34} {ep.total:>6} {ep.ok_count:>6} "
                f"{ep.rate_limit_count:>5} {err_n:>5} {ep.p50_ms:>9.1f} {ep.p95_ms:>9.1f}"
            )

    _safe_print("\n  Diagnóstico:")
    for note in summary.diagnosis:
        _safe_print(f"   - {note}")
    _safe_print(line)


# Salva histórico JSON automaticamente sem interromper o fluxo se o disco falhar.
def save_json_report(
    summaries: list[TestSummary] | TestSummary,
    *,
    output_dir: Path | str | None = None,
    prefix: str = "report",
) -> Path | None:
    """Persist test summary list as timestamped JSON; warn and return None on I/O error."""
    items = summaries if isinstance(summaries, list) else [summaries]
    target_dir = Path(output_dir) if output_dir is not None else REPORTS_DIR
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target_tag = items[0].target if items else "run"
    path = target_dir / f"{prefix}_{target_tag}_{stamp}.json"
    payload = {
        "generated_at": datetime.now().isoformat(),
        "target": target_tag,
        "runs": [item.to_dict() for item in items],
    }
    try:
        serialized = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False)
        target_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(serialized, encoding="utf-8")
        return path
    except (OSError, TypeError, ValueError) as exc:
        logger.warning("Não foi possível salvar histórico JSON em %s: %s", path, exc)
        _safe_print(f"  [Aviso] Falha ao salvar histórico JSON em {path}: {exc}")
        return None


# Valida caminho explícito de exportação antes da criação/escrita do arquivo.
def _prepare_export_path(output_path: Path | str) -> Path:
    resolved = Path(output_path)
    try:
        if resolved.exists() and resolved.is_dir():
            raise ReportIOError(
                f"O caminho informado é um diretório, não um arquivo: {resolved}"
            )
        resolved.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ReportIOError(
            f"Não foi possível preparar o destino '{resolved}': {exc}"
        ) from exc
    return resolved


# Exporta métricas por endpoint de um ou mais testes para CSV compatível com Excel.
def export_csv_report(
    summaries: list[TestSummary] | TestSummary, output_path: Path | str
) -> Path:
    """Export endpoint-level metrics to a UTF-8 BOM CSV file."""
    items = summaries if isinstance(summaries, list) else [summaries]
    resolved = _prepare_export_path(output_path)
    try:
        with resolved.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow([
                "teste",
                "alvo",
                "veredito",
                "duracao_s",
                "rps_geral",
                "rota",
                "camada",
                "requisicoes",
                "sucesso_2xx",
                "rate_limit_429",
                "erro_4xx",
                "erro_5xx_rede",
                "media_ms",
                "p50_ms",
                "p95_ms",
                "max_ms",
            ])
            for item in items:
                for ep in item.endpoints:
                    row = [
                        item.test_type,
                        item.target,
                        item.verdict,
                        item.duration_s,
                        item.rps,
                        ep.label,
                        ep.layer,
                        ep.total,
                        ep.ok_count,
                        ep.rate_limit_count,
                        ep.client_error_count,
                        ep.server_error_count,
                        ep.avg_ms,
                        ep.p50_ms,
                        ep.p95_ms,
                        ep.max_ms,
                    ]
                    writer.writerow([_sanitize_csv_cell(col) for col in row])
    except OSError as exc:
        raise ReportIOError(f"Não foi possível gravar o CSV '{resolved}': {exc}") from exc
    return resolved


# Gera um relatório HTML limpo, autocontido e com legendas das métricas.
def export_html_report(
    summaries: list[TestSummary] | TestSummary, output_path: Path | str
) -> Path:
    """Export an HTML report with summary tables and explanatory legends."""
    items = summaries if isinstance(summaries, list) else [summaries]
    resolved = _prepare_export_path(output_path)

    run_blocks: list[str] = []
    for item in items:
        badge_cls = {
            "APROVADO": "ok",
            "ATENCAO": "warn",
            "FALHA": "err",
        }.get(item.verdict, "warn")
        if item.endpoints:
            ep_rows = "".join(
                f"<tr><td>{html.escape(ep.label)}</td><td>{html.escape(ep.layer)}</td>"
                f"<td>{ep.total}</td><td>{ep.ok_count}</td><td>{ep.rate_limit_count}</td>"
                f"<td>{ep.client_error_count + ep.server_error_count}</td>"
                f"<td>{ep.p50_ms:.1f} ms</td><td>{ep.p95_ms:.1f} ms</td></tr>"
                for ep in item.endpoints
            )
        else:
            ep_rows = "<tr><td colspan='8'>Nenhum endpoint executado.</td></tr>"
        status_summary = ", ".join(f"{k}: {v}" for k, v in item.status_counts.items()) or "—"
        notes = (
            "".join(f"<li>{html.escape(n)}</li>" for n in item.diagnosis)
            or "<li>Sem observações registradas.</li>"
        )
        run_blocks.append(
            f"""
            <section class="card">
              <div class="row-head">
                <h2>{html.escape(item.title)} — {html.escape(item.target.upper())}</h2>
                <span class="badge {badge_cls}">{html.escape(item.verdict)}</span>
              </div>
              <p class="muted">API: {html.escape(item.api_base_url)} · Duração:
                {item.duration_s:.1f}s · Pico VUs: {item.peak_concurrency} ·
                Status HTTP: {html.escape(status_summary)}</p>
              <div class="kpis">
                <div><strong>{item.rps:.2f}</strong><span>RPS</span></div>
                <div><strong>{item.p50_ms:.1f} ms</strong><span>p50 (Mediana)</span></div>
                <div><strong>{item.p95_ms:.1f} ms</strong><span>p95</span></div>
                <div><strong>{item.p95_2xx_ms:.1f} ms</strong><span>p95 (só 2xx)</span></div>
                <div><strong>{item.p99_ms:.1f} ms</strong><span>p99</span></div>
                <div><strong>{item.ok_count}/{item.total_requests}</strong>
                  <span>Sucesso 2xx</span></div>
                <div><strong>{item.rate_limit_count}</strong><span>Rate Limit 429</span></div>
                <div><strong>{item.server_error_count}</strong><span>Falhas 5xx/Rede</span></div>
                <div><strong>{item.cold_start_avg_ms:.0f} / {item.warm_avg_ms:.0f} ms</strong>
                  <span>Cold vs Warm</span></div>
              </div>
              <table>
                <thead><tr><th>Rota</th><th>Camada</th><th>Reqs</th><th>2xx</th>
                  <th>429</th><th>Erros</th><th>p50</th><th>p95</th></tr></thead>
                <tbody>{ep_rows}</tbody>
              </table>
              <ul>{notes}</ul>
            </section>
            """
        )

    glossary_rows = "".join(
        f"<li><strong>{html.escape(v['title'])}:</strong> {html.escape(v['what_is'])} "
        f"<em>Uso:</em> {html.escape(v['purpose'])}</li>"
        for v in METRIC_GLOSSARY.values()
    )
    types_rows = "".join(
        f"<li><strong>{html.escape(v['title'])}:</strong> {html.escape(v['what_is'])} "
        f"{html.escape(v['purpose'])}</li>"
        for v in TEST_TYPE_GLOSSARY.values()
    )

    document = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8" />
<title>Relatório de Testes de Carga — ONG CAINE</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    background: #f6f8fa; color: #1f2937; margin: 0; padding: 32px; }}
  .wrap {{ max-width: 1040px; margin: 0 auto; }}
  h1 {{ margin: 0 0 6px; font-size: 24px; }}
  .muted {{ color: #6b7280; font-size: 13px; margin: 4px 0 16px; }}
  .card {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 10px;
    padding: 20px; margin-bottom: 20px; }}
  .row-head {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; }}
  .row-head h2 {{ margin: 0; font-size: 18px; }}
  .badge {{ padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; }}
  .badge.ok {{ background: #dcfce7; color: #166534; }}
  .badge.warn {{ background: #fef3c7; color: #92400e; }}
  .badge.err {{ background: #fee2e2; color: #991b1b; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
    gap: 10px; margin: 14px 0; }}
  .kpis > div {{ background: #f9fafb; border: 1px solid #e5e7eb;
    border-radius: 8px; padding: 10px; text-align: center; }}
  .kpis strong {{ display: block; font-size: 16px; color: #111827; }}
  .kpis span {{ font-size: 11px; color: #6b7280; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 13px; }}
  th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #e5e7eb; }}
  th {{ background: #f9fafb; color: #374151; }}
  ul {{ margin: 14px 0 0; padding-left: 18px; font-size: 13px; line-height: 1.5; }}
</style>
</head>
<body>
  <div class="wrap">
    <h1>Relatório de Testes de Carga — Plataforma ONG CAINE</h1>
    <p class="muted">Gerado em {html.escape(datetime.now().strftime("%d/%m/%Y %H:%M:%S"))}</p>
    {"".join(run_blocks)}
    <section class="card">
      <h2>Guia Rápido: Tipos de Teste e Métricas</h2>
      <ul>{types_rows}</ul>
      <ul>{glossary_rows}</ul>
    </section>
  </div>
</body>
</html>
"""
    try:
        resolved.write_text(document, encoding="utf-8")
    except OSError as exc:
        raise ReportIOError(f"Não foi possível gravar o HTML '{resolved}': {exc}") from exc
    return resolved


def _safe_mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


# Lê os relatórios JSON salvos em load_tests/reports/ do mais recente para o mais antigo.
def load_saved_reports(
    reports_dir: Path | str | None = None, limit: int = 30
) -> list[dict[str, Any]]:
    """Load saved JSON report files sorted newest-first for comparison."""
    target_dir = Path(reports_dir) if reports_dir is not None else REPORTS_DIR
    safe_limit = max(0, int(limit))
    if safe_limit == 0:
        return []
    try:
        if not target_dir.is_dir():
            return []
        files = sorted(target_dir.glob("*.json"), key=_safe_mtime, reverse=True)
    except OSError as exc:
        logger.warning("Erro ao listar relatórios em %s: %s", target_dir, exc)
        return []
    loaded: list[dict[str, Any]] = []
    for path in files[:safe_limit]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("runs"), list):
                logger.debug("Ignorando JSON com estrutura inesperada: %s", path.name)
                continue
            data["_filename"] = path.name
            loaded.append(data)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            logger.debug("Ignorando relatório inválido %s: %s", path.name, exc)
    return loaded


# Ponto de entrada seguro quando o módulo é executado diretamente pelo botão Play da IDE.
def main() -> int:
    """Display reporting module status and usage guidance when invoked directly."""
    _configure_console_streams()
    try:
        recent = load_saved_reports(limit=5)
        _safe_print("[load_tests/reporting.py] Módulo interno de formatação e exportação.")
        _safe_print(
            f"  Pasta de relatórios: {REPORTS_DIR} "
            f"({'existe' if REPORTS_DIR.exists() else 'será criada ao rodar um teste'})"
        )
        _safe_print(f"  Relatórios JSON válidos recentes encontrados: {len(recent)}")
        _safe_print("\nPara executar os testes e gerar relatórios, utilize:")
        _safe_print("  - Interface gráfica: python load_tests/gui_app.py")
        _safe_print("  - Suíte completa:    python load_tests/run_all.py --target local")
        _safe_print("  - Smoke test:        python load_tests/smoke_test.py --target local")
        return 0
    except KeyboardInterrupt:
        _safe_print("\n[!] Execução interrompida pelo usuário.", stderr=True)
        return 130
    except Exception as exc:
        _safe_print(
            f"\n[Erro inesperado em reporting.py] {type(exc).__name__}: {exc}", stderr=True
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
