# Responsabilidade da pasta: reúne os testes de carga da ONG CAINE (CLI, executor e GUI).
# Responsabilidade: interface gráfica clean/minimalista em Tkinter com gráficos e legendas.
from __future__ import annotations

import queue
import sys
import threading
import time
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Literal

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from load_tests.config import (  # noqa: E402
    ENDPOINT_SPECS,
    LOCAL_ADMIN_KEY,
    LOCAL_API_URL,
    LOCAL_DOCKER_URL,
    VERCEL_SITE_URL,
    TargetConfig,
    TargetName,
    TestTypeName,
    build_target_config,
    build_test_profile,
    detect_local_endpoints,
)
from load_tests.engine import LoadTestRunner, RoutePacer, preflight_check  # noqa: E402
from load_tests.metrics import (  # noqa: E402
    METRIC_GLOSSARY,
    TEST_TYPE_GLOSSARY,
    TestSummary,
)
from load_tests.reporting import (  # noqa: E402
    ReportIOError,
    export_csv_report,
    export_html_report,
    load_saved_reports,
    save_json_report,
)

# Paleta clara minimalista inspirada em painéis modernos de observabilidade.
_PALETTE = {
    "bg": "#F8FAFC",
    "surface": "#FFFFFF",
    "surface_alt": "#F1F5F9",
    "border": "#E2E8F0",
    "text": "#0F172A",
    "muted": "#64748B",
    "primary": "#2563EB",
    "primary_dark": "#1D4ED8",
    "accent": "#7C3AED",
    "ok": "#059669",
    "ok_bg": "#ECFDF5",
    "warn": "#D97706",
    "warn_bg": "#FFFBEB",
    "err": "#DC2626",
    "err_bg": "#FEF2F2",
}

_SUITE_ORDER: tuple[TestTypeName, ...] = ("smoke", "load", "soak", "spike", "stress")


# Formata contagem de status HTTP de forma compacta para exibição na faixa superior.
def format_status_counts(status_counts: dict[str, int]) -> str:
    """Format status code distribution as compact readable summary."""
    if not status_counts:
        return "Status HTTP: —"
    parts = [f"{code}:{count}" for code, count in status_counts.items()]
    return "Status HTTP: " + " · ".join(parts)


# Aplicação desktop Tkinter para executar, acompanhar e entender os testes de carga.
class LoadTestGuiApp:
    """Minimalist Tkinter dashboard for ONG CAINE load testing."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("ONG CAINE · Monitor de Testes de Carga")
        self.root.geometry("1180x800")
        self.root.minsize(980, 680)
        self.root.configure(bg=_PALETTE["bg"])

        self._events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._stop_event = threading.Event()
        self._worker_thread: threading.Thread | None = None
        self._running = False
        self._latest_summaries: list[TestSummary] = []
        self._displayed_suite: list[dict[str, Any]] = []
        self._current_series: list[dict[str, Any]] = []
        self._history_items: list[dict[str, Any]] = []

        # Variáveis de controle da barra superior.
        self.var_target = tk.StringVar(value="local")
        self.var_api_url = tk.StringVar(value=LOCAL_API_URL)
        self.var_front_url = tk.StringVar(value=LOCAL_DOCKER_URL)
        self.var_include_front = tk.BooleanVar(value=True)
        self.var_include_flags = tk.BooleanVar(value=False)
        self.var_wait_reset_60 = tk.BooleanVar(value=False)
        self.var_admin_key = tk.StringVar(value="")
        self.var_duration = tk.StringVar(value="")
        self.var_users = tk.StringVar(value="")
        self.var_suite_pick = tk.StringVar(value="")

        self.var_status_line = tk.StringVar(
            value="Pronto. Escolha Local ou Vercel e clique em um teste para começar."
        )
        self.var_verdict = tk.StringVar(value="AGUARDANDO")
        self.var_cold_warm = tk.StringVar(value="Cold vs Warm: —")
        self.var_p95_2xx = tk.StringVar(value="p95 (só 2xx): —")
        self.var_http_codes = tk.StringVar(value="Status HTTP: —")
        self.var_explain_title = tk.StringVar(value="Dica interativa")
        self.var_explain_body = tk.StringVar(
            value=(
                "Passe o mouse ou clique em qualquer cartão de métrica (ou botão de teste) "
                "para ver o que aquele dado significa e para que serve."
            )
        )

        self._kpi_vars: dict[str, tk.StringVar] = {
            "rps": tk.StringVar(value="—"),
            "latency_p50": tk.StringVar(value="—"),
            "latency_p95": tk.StringVar(value="—"),
            "latency_p99": tk.StringVar(value="—"),
            "success_rate": tk.StringVar(value="—"),
            "rate_limit_429": tk.StringVar(value="—"),
            "server_error_5xx": tk.StringVar(value="—"),
        }

        self._configure_styles()
        self._build_layout()
        self._on_target_changed()
        self._refresh_history()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(120, self._poll_events)

    # Cria callbacks tipados para botões de teste sem lambdas ambíguos para o mypy.
    def _make_test_command(self, test_type: TestTypeName) -> Callable[[], None]:
        def _cmd() -> None:
            self.start_single_test(test_type)

        return _cmd

    # Cria handler tipado para exibir explicação de um tipo de teste ao passar o mouse.
    def _make_test_hover(self, test_type: TestTypeName) -> Callable[[tk.Event[Any]], None]:
        def _handler(_event: tk.Event[Any]) -> None:
            self._show_test_explanation(test_type)

        return _handler

    # Cria handler tipado para exibir explicação de uma métrica no banner interativo.
    def _make_metric_handler(self, metric_key: str) -> Callable[[tk.Event[Any]], None]:
        def _handler(_event: tk.Event[Any]) -> None:
            self._show_metric_explanation(metric_key)

        return _handler

    # Configura estilos ttk consistentes com a paleta clean.
    def _configure_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=_PALETTE["bg"])
        style.configure("Card.TFrame", background=_PALETTE["surface"])
        style.configure("TNotebook", background=_PALETTE["bg"], borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            padding=(14, 7),
            font=("Segoe UI", 9, "bold"),
            background=_PALETTE["surface_alt"],
            foreground=_PALETTE["muted"],
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", _PALETTE["surface"])],
            foreground=[("selected", _PALETTE["text"])],
        )
        style.configure(
            "Treeview",
            background=_PALETTE["surface"],
            fieldbackground=_PALETTE["surface"],
            foreground=_PALETTE["text"],
            rowheight=26,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Treeview.Heading",
            background=_PALETTE["surface_alt"],
            foreground=_PALETTE["text"],
            font=("Segoe UI", 9, "bold"),
        )

    # Monta a estrutura visual completa da janela.
    def _build_layout(self) -> None:
        container = tk.Frame(self.root, bg=_PALETTE["bg"], padx=18, pady=14)
        container.pack(fill="both", expand=True)

        self._build_header(container)
        self._build_controls_card(container)
        self._build_kpi_row(container)
        self._build_sub_metrics_strip(container)
        self._build_explanation_banner(container)
        self._build_notebook(container)

    # Cabeçalho minimalista com título, status atual e selo de veredito.
    def _build_header(self, parent: tk.Widget) -> None:
        header = tk.Frame(parent, bg=_PALETTE["bg"])
        header.pack(fill="x", pady=(0, 8))

        left = tk.Frame(header, bg=_PALETTE["bg"])
        left.pack(side="left", fill="x", expand=True)
        tk.Label(
            left,
            text="ONG CAINE · Testes de Carga",
            font=("Segoe UI", 16, "bold"),
            fg=_PALETTE["text"],
            bg=_PALETTE["bg"],
        ).pack(anchor="w")
        tk.Label(
            left,
            textvariable=self.var_status_line,
            font=("Segoe UI", 9),
            fg=_PALETTE["muted"],
            bg=_PALETTE["bg"],
        ).pack(anchor="w", pady=(2, 0))

        right = tk.Frame(header, bg=_PALETTE["bg"])
        right.pack(side="right")
        tk.Label(
            right,
            textvariable=self.var_cold_warm,
            font=("Segoe UI", 9),
            fg=_PALETTE["muted"],
            bg=_PALETTE["bg"],
        ).pack(side="left", padx=(0, 12))
        self.lbl_verdict = tk.Label(
            right,
            textvariable=self.var_verdict,
            font=("Segoe UI", 9, "bold"),
            fg=_PALETTE["muted"],
            bg=_PALETTE["surface_alt"],
            padx=12,
            pady=5,
            relief="solid",
            bd=1,
        )
        self.lbl_verdict.pack(side="right")

    # Cartão superior com seleção Local/Vercel, URLs e botões de execução.
    def _build_controls_card(self, parent: tk.Widget) -> None:
        card = tk.Frame(
            parent,
            bg=_PALETTE["surface"],
            highlightbackground=_PALETTE["border"],
            highlightthickness=1,
            padx=14,
            pady=12,
        )
        card.pack(fill="x", pady=(0, 10))

        # Linha 1: Alvo e URLs.
        row1 = tk.Frame(card, bg=_PALETTE["surface"])
        row1.pack(fill="x")

        tk.Label(
            row1, text="Ambiente:", font=("Segoe UI", 9, "bold"),
            fg=_PALETTE["text"], bg=_PALETTE["surface"],
        ).pack(side="left")

        for value, text in (("local", "Local"), ("vercel", "Vercel (ongcaine.vercel.app)")):
            tk.Radiobutton(
                row1,
                text=text,
                value=value,
                variable=self.var_target,
                command=self._on_target_changed,
                bg=_PALETTE["surface"],
                activebackground=_PALETTE["surface"],
                fg=_PALETTE["text"],
                selectcolor=_PALETTE["surface"],
                font=("Segoe UI", 9),
            ).pack(side="left", padx=(8, 4))

        tk.Label(
            row1, text="API:", font=("Segoe UI", 9),
            fg=_PALETTE["muted"], bg=_PALETTE["surface"],
        ).pack(side="left", padx=(14, 4))
        tk.Entry(
            row1, textvariable=self.var_api_url, width=28,
            font=("Segoe UI", 9), relief="solid", bd=1,
        ).pack(side="left")

        tk.Label(
            row1, text="Front:", font=("Segoe UI", 9),
            fg=_PALETTE["muted"], bg=_PALETTE["surface"],
        ).pack(side="left", padx=(10, 4))
        tk.Entry(
            row1, textvariable=self.var_front_url, width=24,
            font=("Segoe UI", 9), relief="solid", bd=1,
        ).pack(side="left")

        tk.Button(
            row1,
            text="Detectar Local",
            command=self._detect_local_into_fields,
            bg=_PALETTE["surface_alt"],
            fg=_PALETTE["text"],
            relief="flat",
            padx=8,
            pady=3,
            font=("Segoe UI", 8),
            cursor="hand2",
        ).pack(side="left", padx=(8, 0))

        # Linha 2: Opções avançadas discretas.
        row2 = tk.Frame(card, bg=_PALETTE["surface"])
        row2.pack(fill="x", pady=(8, 8))

        tk.Checkbutton(
            row2, text="Front (/)", variable=self.var_include_front,
            bg=_PALETTE["surface"], activebackground=_PALETTE["surface"],
            fg=_PALETTE["text"], font=("Segoe UI", 9),
        ).pack(side="left")
        tk.Checkbutton(
            row2, text="/api/flags", variable=self.var_include_flags,
            bg=_PALETTE["surface"], activebackground=_PALETTE["surface"],
            fg=_PALETTE["text"], font=("Segoe UI", 9),
        ).pack(side="left", padx=(6, 8))
        tk.Checkbutton(
            row2, text="Pausa 60s pós-Spike", variable=self.var_wait_reset_60,
            bg=_PALETTE["surface"], activebackground=_PALETTE["surface"],
            fg=_PALETTE["text"], font=("Segoe UI", 9),
        ).pack(side="left", padx=(0, 10))

        tk.Label(
            row2, text="Duração (s):", font=("Segoe UI", 9),
            fg=_PALETTE["muted"], bg=_PALETTE["surface"],
        ).pack(side="left")
        tk.Entry(
            row2, textvariable=self.var_duration, width=5,
            font=("Segoe UI", 9), relief="solid", bd=1,
        ).pack(side="left", padx=(4, 8))

        tk.Label(
            row2, text="VUs:", font=("Segoe UI", 9),
            fg=_PALETTE["muted"], bg=_PALETTE["surface"],
        ).pack(side="left")
        tk.Entry(
            row2, textvariable=self.var_users, width=5,
            font=("Segoe UI", 9), relief="solid", bd=1,
        ).pack(side="left", padx=(4, 10))

        tk.Label(
            row2, text="X-Admin-Key:", font=("Segoe UI", 9),
            fg=_PALETTE["muted"], bg=_PALETTE["surface"],
        ).pack(side="left")
        tk.Entry(
            row2, textvariable=self.var_admin_key, width=15, show="*",
            font=("Segoe UI", 9), relief="solid", bd=1,
        ).pack(side="left", padx=(4, 4))
        tk.Button(
            row2,
            text="Chave Local",
            command=lambda: self.var_admin_key.set(LOCAL_ADMIN_KEY),
            bg=_PALETTE["surface_alt"],
            fg=_PALETTE["text"],
            relief="flat",
            padx=8,
            pady=2,
            font=("Segoe UI", 8),
            cursor="hand2",
        ).pack(side="left")

        # Linha 3: Botões de execução com clique único.
        row3 = tk.Frame(card, bg=_PALETTE["surface"])
        row3.pack(fill="x")

        self._action_buttons: list[tk.Button] = []
        test_buttons: tuple[tuple[TestTypeName, str], ...] = (
            ("smoke", "Smoke"),
            ("load", "Load"),
            ("stress", "Stress"),
            ("spike", "Spike"),
            ("soak", "Soak"),
        )
        for ttype, label in test_buttons:
            btn = tk.Button(
                row3,
                text=label,
                command=self._make_test_command(ttype),
                bg=_PALETTE["surface_alt"],
                fg=_PALETTE["text"],
                activebackground=_PALETTE["border"],
                relief="flat",
                padx=14,
                pady=6,
                font=("Segoe UI", 9, "bold"),
                cursor="hand2",
            )
            btn.pack(side="left", padx=(0, 6))
            btn.bind("<Enter>", self._make_test_hover(ttype))
            self._action_buttons.append(btn)

        btn_all = tk.Button(
            row3,
            text="Executar Todos (Suíte)",
            command=self.start_full_suite,
            bg=_PALETTE["primary"],
            fg="#FFFFFF",
            activebackground=_PALETTE["primary_dark"],
            activeforeground="#FFFFFF",
            relief="flat",
            padx=16,
            pady=6,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        btn_all.pack(side="left", padx=(6, 6))
        self._action_buttons.append(btn_all)

        self.btn_stop = tk.Button(
            row3,
            text="Parar",
            command=self.stop_execution,
            bg=_PALETTE["err_bg"],
            fg=_PALETTE["err"],
            relief="flat",
            padx=12,
            pady=6,
            font=("Segoe UI", 9, "bold"),
            state="disabled",
            cursor="hand2",
        )
        self.btn_stop.pack(side="left")

        btn_csv = tk.Button(
            row3,
            text="Exportar CSV",
            command=self._export_csv,
            bg=_PALETTE["surface_alt"],
            fg=_PALETTE["text"],
            relief="flat",
            padx=12,
            pady=6,
            font=("Segoe UI", 9),
            cursor="hand2",
        )
        btn_csv.pack(side="right")

        btn_html = tk.Button(
            row3,
            text="Exportar HTML",
            command=self._export_html,
            bg=_PALETTE["surface_alt"],
            fg=_PALETTE["text"],
            relief="flat",
            padx=12,
            pady=6,
            font=("Segoe UI", 9),
            cursor="hand2",
        )
        btn_html.pack(side="right", padx=(0, 6))

    # Linha de KPI cards minimalistas com explicação interativa ao passar o mouse/clicar.
    def _build_kpi_row(self, parent: tk.Widget) -> None:
        row = tk.Frame(parent, bg=_PALETTE["bg"])
        row.pack(fill="x", pady=(0, 6))

        cards: tuple[tuple[str, str, str], ...] = (
            ("rps", "RPS", _PALETTE["primary"]),
            ("latency_p50", "p50 (Mediana)", _PALETTE["primary"]),
            ("latency_p95", "p95", _PALETTE["accent"]),
            ("latency_p99", "p99", _PALETTE["accent"]),
            ("success_rate", "Sucesso (2xx)", _PALETTE["ok"]),
            ("rate_limit_429", "Rate Limit 429", _PALETTE["warn"]),
            ("server_error_5xx", "Falhas 5xx/Rede", _PALETTE["err"]),
        )
        for idx, (key, title, color) in enumerate(cards):
            card = tk.Frame(
                row,
                bg=_PALETTE["surface"],
                highlightbackground=_PALETTE["border"],
                highlightthickness=1,
                padx=10,
                pady=8,
                cursor="hand2",
            )
            card.grid(row=0, column=idx, sticky="nsew", padx=(0 if idx == 0 else 6, 0))
            row.grid_columnconfigure(idx, weight=1)

            top = tk.Frame(card, bg=_PALETTE["surface"])
            top.pack(fill="x")
            lbl_title = tk.Label(
                top, text=title, font=("Segoe UI", 8, "bold"),
                fg=_PALETTE["muted"], bg=_PALETTE["surface"],
            )
            lbl_title.pack(side="left")
            lbl_q = tk.Label(
                top, text="?", font=("Segoe UI", 8, "bold"),
                fg=color, bg=_PALETTE["surface"],
            )
            lbl_q.pack(side="right")

            lbl_val = tk.Label(
                card, textvariable=self._kpi_vars[key],
                font=("Segoe UI", 14, "bold"),
                fg=color, bg=_PALETTE["surface"],
            )
            lbl_val.pack(anchor="w", pady=(3, 0))

            handler = self._make_metric_handler(key)
            for widget in (card, top, lbl_title, lbl_q, lbl_val):
                widget.bind("<Enter>", handler)
                widget.bind("<Button-1>", handler)

    # Faixa compacta com p95 (só 2xx), distribuição HTTP e seletor de testes da suíte.
    def _build_sub_metrics_strip(self, parent: tk.Widget) -> None:
        strip = tk.Frame(parent, bg=_PALETTE["bg"])
        strip.pack(fill="x", pady=(0, 6))

        tk.Label(
            strip,
            textvariable=self.var_p95_2xx,
            font=("Segoe UI", 8, "bold"),
            fg=_PALETTE["accent"],
            bg=_PALETTE["bg"],
        ).pack(side="left", padx=(0, 14))

        tk.Label(
            strip,
            textvariable=self.var_http_codes,
            font=("Segoe UI", 8),
            fg=_PALETTE["muted"],
            bg=_PALETTE["bg"],
        ).pack(side="left")

        suite_box = tk.Frame(strip, bg=_PALETTE["bg"])
        suite_box.pack(side="right")
        tk.Label(
            suite_box,
            text="Teste da suíte:",
            font=("Segoe UI", 8),
            fg=_PALETTE["muted"],
            bg=_PALETTE["bg"],
        ).pack(side="left", padx=(0, 6))
        self.cmb_suite_run = ttk.Combobox(
            suite_box,
            textvariable=self.var_suite_pick,
            state="disabled",
            width=34,
            font=("Segoe UI", 8),
        )
        self.cmb_suite_run.pack(side="left")
        self.cmb_suite_run.bind("<<ComboboxSelected>>", self._on_suite_item_selected)

    # Barra discreta que explica o que significa cada métrica ou tipo de teste.
    def _build_explanation_banner(self, parent: tk.Widget) -> None:
        banner = tk.Frame(
            parent,
            bg=_PALETTE["surface_alt"],
            highlightbackground=_PALETTE["border"],
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        banner.pack(fill="x", pady=(0, 10))
        tk.Label(
            banner,
            textvariable=self.var_explain_title,
            font=("Segoe UI", 9, "bold"),
            fg=_PALETTE["primary"],
            bg=_PALETTE["surface_alt"],
        ).pack(side="left", padx=(0, 8))
        self.lbl_explain_body = tk.Label(
            banner,
            textvariable=self.var_explain_body,
            font=("Segoe UI", 9),
            fg=_PALETTE["text"],
            bg=_PALETTE["surface_alt"],
            anchor="w",
            justify="left",
            wraplength=880,
        )
        self.lbl_explain_body.pack(side="left", fill="x", expand=True)
        banner.bind(
            "<Configure>",
            lambda event: self.lbl_explain_body.configure(
                wraplength=max(260, event.width - 210)
            ),
        )

    # Abas principais: Gráficos em tempo real, Rotas, Guia educativo e Histórico.
    def _build_notebook(self, parent: tk.Widget) -> None:
        nb = ttk.Notebook(parent)
        nb.pack(fill="both", expand=True)

        tab_live = ttk.Frame(nb)
        tab_routes = ttk.Frame(nb)
        tab_guide = ttk.Frame(nb)
        tab_history = ttk.Frame(nb)

        nb.add(tab_live, text="  Gráficos em Tempo Real  ")
        nb.add(tab_routes, text="  Por Endpoint (Camadas)  ")
        nb.add(tab_guide, text="  Guia & Legendas  ")
        nb.add(tab_history, text="  Histórico & Comparação  ")

        self._build_live_tab(tab_live)
        self._build_routes_tab(tab_routes)
        self._build_guide_tab(tab_guide)
        self._build_history_tab(tab_history)

    # Aba de gráficos nativos em tk.Canvas e diagnóstico automático.
    def _build_live_tab(self, parent: ttk.Frame) -> None:
        wrap = tk.Frame(parent, bg=_PALETTE["bg"], pady=8)
        wrap.pack(fill="both", expand=True)

        charts_row = tk.Frame(wrap, bg=_PALETTE["bg"])
        charts_row.pack(fill="both", expand=True)
        charts_row.grid_columnconfigure(0, weight=3)
        charts_row.grid_columnconfigure(1, weight=2)
        charts_row.grid_rowconfigure(0, weight=1)

        lat_card = tk.Frame(
            charts_row, bg=_PALETTE["surface"],
            highlightbackground=_PALETTE["border"], highlightthickness=1, padx=10, pady=8,
        )
        lat_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(
            lat_card,
            text="Latência ao Longo do Tempo (ms) — Azul: p50 | Roxo: p95",
            font=("Segoe UI", 9, "bold"), fg=_PALETTE["text"], bg=_PALETTE["surface"],
        ).pack(anchor="w", pady=(0, 4))
        self.canvas_latency = tk.Canvas(
            lat_card, bg=_PALETTE["surface"], highlightthickness=0, height=220,
        )
        self.canvas_latency.pack(fill="both", expand=True)
        self.canvas_latency.bind("<Configure>", lambda _e: self._redraw_charts())

        rps_card = tk.Frame(
            charts_row, bg=_PALETTE["surface"],
            highlightbackground=_PALETTE["border"], highlightthickness=1, padx=10, pady=8,
        )
        rps_card.grid(row=0, column=1, sticky="nsew")
        tk.Label(
            rps_card,
            text="Req/s por Segundo — Verde: 2xx | Âmbar: 429 | Vermelho: 5xx/Rede",
            font=("Segoe UI", 9, "bold"), fg=_PALETTE["text"], bg=_PALETTE["surface"],
        ).pack(anchor="w", pady=(0, 4))
        self.canvas_rps = tk.Canvas(
            rps_card, bg=_PALETTE["surface"], highlightthickness=0, height=220,
        )
        self.canvas_rps.pack(fill="both", expand=True)
        self.canvas_rps.bind("<Configure>", lambda _e: self._redraw_charts())

        diag_card = tk.Frame(
            wrap, bg=_PALETTE["surface"],
            highlightbackground=_PALETTE["border"], highlightthickness=1, padx=12, pady=8,
        )
        diag_card.pack(fill="x", pady=(8, 0))
        tk.Label(
            diag_card, text="Diagnóstico Automático",
            font=("Segoe UI", 9, "bold"), fg=_PALETTE["text"], bg=_PALETTE["surface"],
        ).pack(anchor="w")
        self.txt_diagnosis = tk.Text(
            diag_card, height=4, wrap="word", relief="flat",
            bg=_PALETTE["surface"], fg=_PALETTE["text"], font=("Segoe UI", 9),
        )
        self.txt_diagnosis.pack(fill="x", pady=(4, 0))
        self.txt_diagnosis.insert(
            "1.0",
            "Execute um teste (Smoke, Load, Stress, Spike ou Soak) para ver a análise automática.",
        )
        self.txt_diagnosis.configure(state="disabled")

    # Aba tabular com resultados detalhados por rota e camada arquitetural.
    def _build_routes_tab(self, parent: ttk.Frame) -> None:
        wrap = tk.Frame(parent, bg=_PALETTE["bg"], pady=8)
        wrap.pack(fill="both", expand=True)

        cols = ("rota", "camada", "reqs", "ok", "rl429", "erros", "p50", "p95", "max")
        self.tree_routes = ttk.Treeview(wrap, columns=cols, show="headings")
        headers = {
            "rota": ("Rota", 240),
            "camada": ("Camada", 120),
            "reqs": ("Reqs", 70),
            "ok": ("2xx", 70),
            "rl429": ("429", 70),
            "erros": ("Erros", 70),
            "p50": ("p50 (ms)", 90),
            "p95": ("p95 (ms)", 90),
            "max": ("Máx (ms)", 90),
        }
        for col, (title, width) in headers.items():
            self.tree_routes.heading(col, text=title)
            align: Literal["w", "center"] = "w" if col in {"rota", "camada"} else "center"
            self.tree_routes.column(col, width=width, anchor=align)
        self.tree_routes.pack(fill="both", expand=True)
        self.tree_routes.bind("<<TreeviewSelect>>", self._on_route_selected)

    # Aba educativa fixa com todas as definições e boas práticas.
    def _build_guide_tab(self, parent: ttk.Frame) -> None:
        wrap = tk.Frame(parent, bg=_PALETTE["bg"], pady=8)
        wrap.pack(fill="both", expand=True)
        txt = tk.Text(
            wrap, wrap="word", relief="flat", padx=14, pady=12,
            bg=_PALETTE["surface"], fg=_PALETTE["text"], font=("Segoe UI", 9),
        )
        scroll = ttk.Scrollbar(wrap, command=txt.yview)
        txt.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        txt.pack(side="left", fill="both", expand=True)

        txt.tag_configure("h1", font=("Segoe UI", 11, "bold"), foreground=_PALETTE["primary"])
        txt.tag_configure("h2", font=("Segoe UI", 9, "bold"), foreground=_PALETTE["text"])

        txt.insert("end", "1. Tipos de Teste de Carga\n\n", "h1")
        for info in TEST_TYPE_GLOSSARY.values():
            txt.insert("end", f"• {info['title']}\n", "h2")
            txt.insert(
                "end",
                f"  O que é: {info['what_is']}\n  Para que serve: {info['purpose']}\n\n",
            )

        txt.insert("end", "2. Glossário das Métricas Exibidas\n\n", "h1")
        for info in METRIC_GLOSSARY.values():
            txt.insert("end", f"• {info['title']}\n", "h2")
            txt.insert(
                "end",
                f"  O que é: {info['what_is']}\n"
                f"  Para que serve: {info['purpose']}\n"
                f"  Na ONG CAINE: {info['ong_caine_tip']}\n\n",
            )
        txt.configure(state="disabled")

    # Aba de histórico salvo para comparar execuções Local vs Vercel.
    def _build_history_tab(self, parent: ttk.Frame) -> None:
        wrap = tk.Frame(parent, bg=_PALETTE["bg"], pady=8)
        wrap.pack(fill="both", expand=True)

        bar = tk.Frame(wrap, bg=_PALETTE["bg"])
        bar.pack(fill="x", pady=(0, 6))
        tk.Button(
            bar, text="Atualizar Lista", command=self._refresh_history,
            bg=_PALETTE["surface_alt"], fg=_PALETTE["text"], relief="flat",
            padx=12, pady=5, font=("Segoe UI", 9),
        ).pack(side="left")
        tk.Button(
            bar, text="Visualizar Selecionado", command=self._load_selected_history,
            bg=_PALETTE["primary"], fg="#FFFFFF", relief="flat",
            padx=12, pady=5, font=("Segoe UI", 9, "bold"),
        ).pack(side="left", padx=(8, 0))

        cols = ("arquivo", "alvo", "teste", "veredito", "rps", "p50", "p95", "rl429", "erros")
        self.tree_history = ttk.Treeview(wrap, columns=cols, show="headings")
        cfg_cols = {
            "arquivo": ("Arquivo", 210),
            "alvo": ("Alvo", 80),
            "teste": ("Teste", 150),
            "veredito": ("Status", 90),
            "rps": ("RPS", 70),
            "p50": ("p50 (ms)", 80),
            "p95": ("p95 (ms)", 80),
            "rl429": ("429", 65),
            "erros": ("5xx", 65),
        }
        for col, (title, w) in cfg_cols.items():
            self.tree_history.heading(col, text=title)
            align: Literal["w", "center"] = "w" if col in {"arquivo", "teste"} else "center"
            self.tree_history.column(col, width=w, anchor=align)
        self.tree_history.pack(fill="both", expand=True)

    # Sonda portas locais (8000, 8080, 5173) e preenche os campos de URL na interface.
    def _detect_local_into_fields(self) -> None:
        self.var_target.set("local")
        detected = detect_local_endpoints()
        self.var_api_url.set(detected.api_base_url)
        self.var_front_url.set(detected.front_base_url)
        self.var_include_front.set(detected.include_front)
        self.var_include_flags.set(False)
        if detected.notes:
            self.var_status_line.set(detected.notes[0])

    # Atualiza URLs padrão quando o usuário alterna entre Local e Vercel.
    def _on_target_changed(self) -> None:
        if self.var_target.get() == "vercel":
            self.var_api_url.set(VERCEL_SITE_URL)
            self.var_front_url.set(VERCEL_SITE_URL)
            self.var_include_front.set(True)
            self.var_include_flags.set(True)
            self.var_status_line.set(f"Alvo Vercel selecionado ({VERCEL_SITE_URL}).")
        else:
            self._detect_local_into_fields()

    # Exibe explicação didática de uma métrica na barra informativa.
    def _show_metric_explanation(self, metric_key: str) -> None:
        info = METRIC_GLOSSARY.get(metric_key)
        if not info:
            return
        self.var_explain_title.set(info["title"])
        self.var_explain_body.set(f"{info['what_is']} Para que serve: {info['purpose']}")

    # Exibe explicação do tipo de teste ao passar o mouse sobre o botão.
    def _show_test_explanation(self, test_type: TestTypeName) -> None:
        info = TEST_TYPE_GLOSSARY.get(test_type)
        if not info:
            return
        self.var_explain_title.set(info["title"])
        self.var_explain_body.set(f"{info['what_is']} Para que serve: {info['purpose']}")

    # Mostra o papel arquitetural da rota selecionada na tabela de endpoints.
    def _on_route_selected(self, _event: object) -> None:
        selected = self.tree_routes.selection()
        if not selected:
            return
        values = self.tree_routes.item(selected[0], "values")
        if not values:
            return
        route_label = str(values[0])
        desc = next(
            (spec.description for spec in ENDPOINT_SPECS if spec.label == route_label),
            "Endpoint monitorado da plataforma ONG CAINE.",
        )
        self.var_explain_title.set(route_label)
        self.var_explain_body.set(desc)

    # Troca qual teste da suíte carregada/concluída está sendo inspecionado nos gráficos.
    def _on_suite_item_selected(self, _event: object) -> None:
        idx = self.cmb_suite_run.current()
        if 0 <= idx < len(self._displayed_suite):
            self._render_single_view(self._displayed_suite[idx])

    # Lê campos numéricos opcionais sem interromper com erro silencioso.
    def _parse_optional_overrides(self) -> tuple[float | None, int | None] | None:
        raw_dur = self.var_duration.get().strip()
        raw_usr = self.var_users.get().strip()
        dur: float | None = None
        usr: int | None = None
        if raw_dur:
            try:
                dur = float(raw_dur)
                if dur <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("Valor inválido", "Informe duração positiva em segundos.")
                return None
        if raw_usr:
            try:
                usr = int(raw_usr)
                if usr <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("Valor inválido", "Informe um número inteiro de VUs.")
                return None
        return dur, usr

    # Constrói TargetConfig a partir dos inputs atuais da interface.
    def _current_target_config(self) -> TargetConfig:
        target: TargetName = "vercel" if self.var_target.get() == "vercel" else "local"
        return build_target_config(
            target=target,
            api_url=self.var_api_url.get().strip(),
            front_url=self.var_front_url.get().strip(),
            include_front=self.var_include_front.get(),
            include_node_flags=self.var_include_flags.get(),
            admin_api_key=self.var_admin_key.get().strip(),
            auto_detect_local=False,
        )

    # Habilita ou desabilita botões durante execução ativa.
    def _set_running_state(self, running: bool) -> None:
        self._running = running
        btn_state: Literal["normal", "disabled"] = "disabled" if running else "normal"
        stop_state: Literal["normal", "disabled"] = "normal" if running else "disabled"
        for btn in self._action_buttons:
            btn.configure(state=btn_state)
        self.btn_stop.configure(state=stop_state)

    # Inicia um único teste em thread separada.
    def start_single_test(self, test_type: TestTypeName) -> None:
        if self._running:
            return
        parsed = self._parse_optional_overrides()
        if parsed is None:
            return
        dur, usr = parsed
        cfg = self._current_target_config()
        profile = build_test_profile(test_type, duration_s=dur, users=usr)

        self._stop_event.clear()
        self._set_running_state(True)
        self._show_test_explanation(test_type)
        self.var_verdict.set("EXECUTANDO")
        self.lbl_verdict.configure(fg=_PALETTE["primary"], bg=_PALETTE["surface_alt"])
        self.var_status_line.set(f"Executando {profile.title} em {cfg.api_base_url}...")

        def worker() -> None:
            try:
                runner = LoadTestRunner(
                    cfg,
                    profile,
                    on_tick=lambda snap: self._events.put(("tick", snap)),
                    stop_event=self._stop_event,
                )
                summary = runner.run()
                save_json_report(summary, prefix=test_type)
                self._events.put(("done", [summary]))
            except Exception as exc:
                self._events.put(("error", str(exc)))

        self._worker_thread = threading.Thread(target=worker, daemon=True)
        self._worker_thread.start()

    # Inicia todos os 5 testes em sequência.
    def start_full_suite(self) -> None:
        if self._running:
            return
        parsed = self._parse_optional_overrides()
        if parsed is None:
            return
        dur_override, usr_override = parsed
        cfg = self._current_target_config()
        spike_cooldown_s = 60 if self.var_wait_reset_60.get() else 6

        self._stop_event.clear()
        self._set_running_state(True)
        self.var_verdict.set("SUÍTE ATIVA")
        self.lbl_verdict.configure(fg=_PALETTE["primary"], bg=_PALETTE["surface_alt"])

        def worker() -> None:
            summaries: list[TestSummary] = []
            try:
                pre = preflight_check(cfg)
                cfg.discovery_notes = pre.warnings
                if not pre.reachable:
                    err_msg = "; ".join(pre.warnings) or f"API inacessível em {cfg.api_base_url}."
                    self._events.put(("error", err_msg))
                    return

                shared_pacer = RoutePacer(cfg.safe_route_rpm)
                for idx, test_type in enumerate(_SUITE_ORDER):
                    if self._stop_event.is_set():
                        break
                    profile = build_test_profile(
                        test_type, duration_s=dur_override, users=usr_override
                    )
                    status_msg = (
                        f"Suíte ({idx + 1}/5): {profile.title} em {cfg.api_base_url}..."
                    )
                    self._events.put(("status", status_msg))
                    runner = LoadTestRunner(
                        cfg,
                        profile,
                        on_tick=lambda snap: self._events.put(("tick", snap)),
                        stop_event=self._stop_event,
                        shared_pacer=shared_pacer
                        if test_type in {"smoke", "load", "soak"}
                        else None,
                        run_preflight=False,
                    )
                    summary = runner.run()
                    summaries.append(summary)
                    if test_type == "smoke" and summary.verdict == "FALHA":
                        break
                    if test_type == "spike" and idx < len(_SUITE_ORDER) - 1:
                        for sec in range(spike_cooldown_s, 0, -1):
                            if self._stop_event.is_set():
                                break
                            wait_msg = f"Aguardando alívio ({sec}s) antes do Stress..."
                            self._events.put(("status", wait_msg))
                            time.sleep(1.0)
                if summaries:
                    save_json_report(summaries, prefix="suite")
                self._events.put(("done", summaries))
            except Exception as exc:
                self._events.put(("error", str(exc)))

        self._worker_thread = threading.Thread(target=worker, daemon=True)
        self._worker_thread.start()

    # Solicita interrupção graciosa do teste ativo.
    def stop_execution(self) -> None:
        if self._running:
            self._stop_event.set()
            self.var_status_line.set("Interrompendo execução com segurança...")

    # Drena fila de eventos da thread de carga na thread principal do Tkinter.
    def _poll_events(self) -> None:
        while True:
            try:
                kind, payload = self._events.get_nowait()
            except queue.Empty:
                break

            if kind == "status":
                self.var_status_line.set(str(payload))
            elif kind == "tick":
                self._apply_live_snapshot(payload)
            elif kind == "done":
                self._apply_final_summaries(payload)
            elif kind == "error":
                self._set_running_state(False)
                self.var_verdict.set("ERRO")
                self.lbl_verdict.configure(fg=_PALETTE["err"], bg=_PALETTE["err_bg"])
                self.var_status_line.set(f"Falha na execução: {payload}")
                messagebox.showerror("Erro no teste de carga", str(payload))

        self.root.after(120, self._poll_events)

    # Atualiza KPIs, tabela de rotas e gráficos com snapshot em tempo real.
    def _apply_live_snapshot(self, snap: dict[str, Any]) -> None:
        total = max(1, int(snap["total_requests"]))
        ok_pct = (int(snap["ok_count"]) / total) * 100.0 if snap["total_requests"] else 0.0
        self._kpi_vars["rps"].set(f"{snap['rps']:.1f}")
        self._kpi_vars["latency_p50"].set(f"{snap['p50_ms']:.0f} ms")
        self._kpi_vars["latency_p95"].set(f"{snap['p95_ms']:.0f} ms")
        self._kpi_vars["latency_p99"].set(f"{snap['p99_ms']:.0f} ms")
        self._kpi_vars["success_rate"].set(f"{ok_pct:.1f}%")
        self._kpi_vars["rate_limit_429"].set(str(snap["rate_limit_count"]))
        self._kpi_vars["server_error_5xx"].set(str(snap["server_error_count"]))
        self.var_p95_2xx.set(f"p95 (só 2xx): {float(snap.get('p95_2xx_ms', 0.0)):.0f} ms")
        self.var_http_codes.set(format_status_counts(dict(snap.get("status_counts", {}))))

        self.var_status_line.set(
            f"{snap['title']} · {snap['stage']} · {snap['elapsed_s']:.0f}s/"
            f"{snap['planned_s']:.0f}s · {snap['total_requests']} reqs"
        )
        self._current_series = list(snap.get("time_series", []))
        self._update_routes_table(snap.get("endpoints", []))
        self._redraw_charts()

    # Atualiza UI ao finalizar teste individual ou suíte completa.
    def _apply_final_summaries(self, summaries: list[TestSummary]) -> None:
        self._set_running_state(False)
        self._latest_summaries = summaries
        if not summaries:
            self.var_verdict.set("CANCELADO")
            self.var_status_line.set("Nenhum resultado gerado.")
            return

        self.apply_summary_to_view(summaries[-1], all_summaries=summaries)
        self._refresh_history()

    # Preenche cards, seletor de suíte, tabelas e gráficos a partir de TestSummary ou dict.
    def apply_summary_to_view(
        self,
        summary: TestSummary | dict[str, Any],
        *,
        all_summaries: list[TestSummary] | list[dict[str, Any]] | None = None,
    ) -> None:
        raw_list: list[dict[str, Any]] = []
        if all_summaries:
            raw_list = [
                item.to_dict() if isinstance(item, TestSummary) else dict(item)
                for item in all_summaries
            ]
        else:
            raw_list = [summary.to_dict() if isinstance(summary, TestSummary) else dict(summary)]

        self._displayed_suite = raw_list
        if len(raw_list) > 1:
            options = [f"{i + 1}. {s['title']} ({s['verdict']})" for i, s in enumerate(raw_list)]
            self.cmb_suite_run.configure(values=options, state="readonly")
            self.cmb_suite_run.current(len(raw_list) - 1)
        else:
            self.cmb_suite_run.configure(values=[], state="disabled")
            self.var_suite_pick.set("")

        ctx = raw_list if len(raw_list) > 1 else None
        self._render_single_view(raw_list[-1], suite_context=ctx)

    # Renderiza os indicadores e gráficos de um item específico.
    def _render_single_view(
        self,
        data: dict[str, Any],
        *,
        suite_context: list[dict[str, Any]] | None = None,
    ) -> None:
        total = max(1, int(data["total_requests"]))
        ok_pct = (int(data["ok_count"]) / total) * 100.0 if data["total_requests"] else 0.0

        self._kpi_vars["rps"].set(f"{data['rps']:.1f}")
        self._kpi_vars["latency_p50"].set(f"{data['p50_ms']:.0f} ms")
        self._kpi_vars["latency_p95"].set(f"{data['p95_ms']:.0f} ms")
        self._kpi_vars["latency_p99"].set(f"{data['p99_ms']:.0f} ms")
        self._kpi_vars["success_rate"].set(f"{ok_pct:.1f}%")
        self._kpi_vars["rate_limit_429"].set(str(data["rate_limit_count"]))
        self._kpi_vars["server_error_5xx"].set(str(data["server_error_count"]))
        self.var_cold_warm.set(
            f"Cold vs Warm: {data['cold_start_avg_ms']:.0f} ms / {data['warm_avg_ms']:.0f} ms"
        )
        self.var_p95_2xx.set(f"p95 (só 2xx): {float(data.get('p95_2xx_ms', 0.0)):.0f} ms")
        self.var_http_codes.set(format_status_counts(dict(data.get("status_counts", {}))))

        verdict = str(data["verdict"])
        self.var_verdict.set(verdict)
        colors = {
            "APROVADO": (_PALETTE["ok"], _PALETTE["ok_bg"]),
            "ATENCAO": (_PALETTE["warn"], _PALETTE["warn_bg"]),
            "FALHA": (_PALETTE["err"], _PALETTE["err_bg"]),
        }
        fg, bg = colors.get(verdict, (_PALETTE["muted"], _PALETTE["surface_alt"]))
        self.lbl_verdict.configure(fg=fg, bg=bg)

        if suite_context:
            self.var_status_line.set(
                f"Suíte ({len(suite_context)} testes) em {str(data['target']).upper()} · "
                f"Exibindo: {data['title']}"
            )
            diag_lines = [
                f"[{s['title']}] {s['verdict']} — RPS={s['rps']:.1f} | p95={s['p95_ms']:.0f}ms | "
                f"429={s['rate_limit_count']} | 5xx={s['server_error_count']}"
                for s in suite_context
            ]
        else:
            self.var_status_line.set(
                f"Concluído: {data['title']} ({str(data['target']).upper()}) · "
                f"{data['total_requests']} reqs em {data['duration_s']:.1f}s"
            )
            diag_lines = [f"• {line}" for line in data.get("diagnosis", [])]

        self.txt_diagnosis.configure(state="normal")
        self.txt_diagnosis.delete("1.0", "end")
        self.txt_diagnosis.insert("1.0", "\n".join(diag_lines))
        self.txt_diagnosis.configure(state="disabled")

        self._current_series = list(data.get("time_series", []))
        self._update_routes_table(data.get("endpoints", []))
        self._redraw_charts()

    # Atualiza as linhas da aba Por Endpoint.
    def _update_routes_table(self, endpoints: list[dict[str, Any]]) -> None:
        for row_id in self.tree_routes.get_children():
            self.tree_routes.delete(row_id)
        for ep in endpoints:
            errs = int(ep["client_error_count"]) + int(ep["server_error_count"])
            self.tree_routes.insert(
                "",
                "end",
                values=(
                    ep["label"],
                    ep["layer"],
                    ep["total"],
                    ep["ok_count"],
                    ep["rate_limit_count"],
                    errs,
                    f"{ep['p50_ms']:.1f}",
                    f"{ep['p95_ms']:.1f}",
                    f"{ep['max_ms']:.1f}",
                ),
            )

    # Redesenha os dois gráficos nativos de séries temporais no tk.Canvas.
    def _redraw_charts(self) -> None:
        self._draw_latency_chart(self.canvas_latency, self._current_series)
        self._draw_rps_chart(self.canvas_rps, self._current_series)

    # Desenha linhas suaves de p50 e p95 com grade limpa em ms.
    def _draw_latency_chart(self, canvas: tk.Canvas, series: list[dict[str, Any]]) -> None:
        canvas.delete("all")
        w = max(240, canvas.winfo_width())
        h = max(160, canvas.winfo_height())
        pad_l, pad_r, pad_t, pad_b = 48, 16, 14, 24

        if not series:
            canvas.create_text(
                w // 2, h // 2,
                text="Aguardando medições...", fill=_PALETTE["muted"], font=("Segoe UI", 9),
            )
            return

        max_ms = max(max(float(b["p95_ms"]), float(b["p50_ms"])) for b in series)
        max_ms = max(50.0, max_ms * 1.15)
        plot_w = max(40, w - pad_l - pad_r)
        plot_h = max(40, h - pad_t - pad_b)

        for step in range(5):
            y = pad_t + (plot_h * step / 4)
            val = max_ms * (1.0 - step / 4)
            canvas.create_line(pad_l, y, w - pad_r, y, fill=_PALETTE["surface_alt"], width=1)
            canvas.create_text(
                pad_l - 6, y, text=f"{val:.0f}", anchor="e",
                fill=_PALETTE["muted"], font=("Segoe UI", 8),
            )

        n = len(series)
        pts_p50: list[float] = []
        pts_p95: list[float] = []
        for idx, bucket in enumerate(series):
            x = pad_l + (plot_w * idx / max(1, n - 1)) if n > 1 else pad_l + plot_w / 2
            y50 = pad_t + plot_h * (1.0 - min(1.0, float(bucket["p50_ms"]) / max_ms))
            y95 = pad_t + plot_h * (1.0 - min(1.0, float(bucket["p95_ms"]) / max_ms))
            pts_p50.extend((x, y50))
            pts_p95.extend((x, y95))

        if len(pts_p95) >= 4:
            canvas.create_line(*pts_p95, fill=_PALETTE["accent"], width=2, smooth=True)
            canvas.create_line(*pts_p50, fill=_PALETTE["primary"], width=2, smooth=True)
        elif len(pts_p95) == 2:
            canvas.create_oval(
                pts_p95[0] - 3,
                pts_p95[1] - 3,
                pts_p95[0] + 3,
                pts_p95[1] + 3,
                fill=_PALETTE["accent"],
                outline="",
            )
            canvas.create_oval(
                pts_p50[0] - 3,
                pts_p50[1] - 3,
                pts_p50[0] + 3,
                pts_p50[1] + 3,
                fill=_PALETTE["primary"],
                outline="",
            )

        canvas.create_text(
            pad_l, h - 8, text=f"{series[0]['second']}s", anchor="w",
            fill=_PALETTE["muted"], font=("Segoe UI", 8),
        )
        canvas.create_text(
            w - pad_r, h - 8, text=f"{series[-1]['second']}s", anchor="e",
            fill=_PALETTE["muted"], font=("Segoe UI", 8),
        )

    # Desenha barras empilhadas por segundo para 2xx, 429 e erros reais.
    def _draw_rps_chart(self, canvas: tk.Canvas, series: list[dict[str, Any]]) -> None:
        canvas.delete("all")
        w = max(220, canvas.winfo_width())
        h = max(160, canvas.winfo_height())
        pad_l, pad_r, pad_t, pad_b = 36, 14, 14, 24

        if not series:
            canvas.create_text(
                w // 2, h // 2,
                text="Aguardando medições...", fill=_PALETTE["muted"], font=("Segoe UI", 9),
            )
            return

        max_rps = max(max(float(b["total"]) for b in series), 5.0) * 1.15
        plot_w = max(40, w - pad_l - pad_r)
        plot_h = max(40, h - pad_t - pad_b)

        for step in range(4):
            y = pad_t + (plot_h * step / 3)
            val = max_rps * (1.0 - step / 3)
            canvas.create_line(pad_l, y, w - pad_r, y, fill=_PALETTE["surface_alt"], width=1)
            canvas.create_text(
                pad_l - 6, y, text=f"{val:.0f}", anchor="e",
                fill=_PALETTE["muted"], font=("Segoe UI", 8),
            )

        n = len(series)
        slot_w = plot_w / max(1, n)
        bar_w = max(4.0, min(22.0, slot_w * 0.7))

        for idx, bucket in enumerate(series):
            cx = pad_l + slot_w * idx + slot_w / 2
            x0 = cx - bar_w / 2
            x1 = cx + bar_w / 2
            y_cursor = float(pad_t + plot_h)
            segments = (
                (int(bucket["ok_count"]), _PALETTE["ok"]),
                (int(bucket["rate_limit_count"]), _PALETTE["warn"]),
                (int(bucket["error_count"]), _PALETTE["err"]),
            )
            for count, color in segments:
                if count <= 0:
                    continue
                seg_h = (count / max_rps) * plot_h
                canvas.create_rectangle(x0, y_cursor - seg_h, x1, y_cursor, fill=color, outline="")
                y_cursor -= seg_h

        canvas.create_text(
            w - pad_r, h - 8, text=f"{series[-1]['second']}s", anchor="e",
            fill=_PALETTE["muted"], font=("Segoe UI", 8),
        )

    # Atualiza tabela de relatórios históricos salvos em load_tests/reports/.
    def _refresh_history(self) -> None:
        self._history_items = load_saved_reports()
        for row_id in self.tree_history.get_children():
            self.tree_history.delete(row_id)
        for idx, item in enumerate(self._history_items):
            runs = item.get("runs", [])
            if not runs:
                continue
            last = runs[-1]
            label = f"Suíte ({len(runs)} testes)" if len(runs) > 1 else str(last.get("title", ""))
            self.tree_history.insert(
                "",
                "end",
                iid=str(idx),
                values=(
                    item.get("_filename", ""),
                    str(last.get("target", "")).upper(),
                    label,
                    last.get("verdict", ""),
                    f"{last.get('rps', 0):.1f}",
                    f"{last.get('p50_ms', 0):.0f}",
                    f"{last.get('p95_ms', 0):.0f}",
                    last.get("rate_limit_count", 0),
                    last.get("server_error_count", 0),
                ),
            )

    # Carrega um resultado histórico selecionado (individual ou suíte completa) para o painel.
    def _load_selected_history(self) -> None:
        sel = self.tree_history.selection()
        if not sel:
            messagebox.showinfo("Histórico", "Selecione uma execução na lista primeiro.")
            return
        idx = int(sel[0])
        if not (0 <= idx < len(self._history_items)):
            return
        runs: list[dict[str, Any]] = list(self._history_items[idx].get("runs", []))
        if runs:
            self.apply_summary_to_view(runs[-1], all_summaries=runs)

    # Exporta o último resultado exibido para HTML autossuficiente.
    def _export_html(self) -> None:
        if not self._latest_summaries:
            messagebox.showinfo("Exportar HTML", "Execute ao menos um teste antes de exportar.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".html",
            filetypes=[("Relatório HTML", "*.html")],
            initialfile="relatorio_carga_ong_caine.html",
        )
        if path:
            try:
                saved = export_html_report(self._latest_summaries, Path(path))
                messagebox.showinfo("Exportado", f"Relatório HTML salvo em:\n{saved}")
            except ReportIOError as exc:
                messagebox.showerror("Erro ao exportar HTML", str(exc))

    # Exporta o último resultado exibido para CSV.
    def _export_csv(self) -> None:
        if not self._latest_summaries:
            messagebox.showinfo("Exportar CSV", "Execute ao menos um teste antes de exportar.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("Planilha CSV", "*.csv")],
            initialfile="relatorio_carga_ong_caine.csv",
        )
        if path:
            try:
                saved = export_csv_report(self._latest_summaries, Path(path))
                messagebox.showinfo("Exportado", f"Relatório CSV salvo em:\n{saved}")
            except ReportIOError as exc:
                messagebox.showerror("Erro ao exportar CSV", str(exc))

    # Encerra execução ativa antes de fechar a janela.
    def _on_close(self) -> None:
        self._stop_event.set()
        self.root.destroy()


# Inicia a interface gráfica Tkinter.
def main() -> int:
    """Launch the ONG CAINE load testing Tkinter GUI."""
    root = tk.Tk()
    LoadTestGuiApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
