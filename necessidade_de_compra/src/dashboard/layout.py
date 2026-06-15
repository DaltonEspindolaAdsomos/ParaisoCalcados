"""
src/dashboard/layout.py
Monta o layout completo do painel de Necessidade de Compra.
Inspirado no painel ADSOMOS da imagem de referência.
"""
from __future__ import annotations

from datetime import date, timedelta

import dash_bootstrap_components as dbc
from dash import dash_table, dcc, html

# ── Paleta de cores (tema escuro/azul similar ao painel) ─────────────────
COR_PRIMARIA   = "#1F4E79"   # azul escuro cabeçalhos
COR_SECUNDARIA = "#2E75B6"   # azul médio
COR_ACENTO     = "#F4B942"   # laranja/amarelo destaque
COR_FUNDO      = "#F0F4F8"   # cinza claro fundo geral
COR_CARD       = "#FFFFFF"
COR_TEXTO      = "#1A1A2E"
COR_BARRA      = "#4A86C8"   # barras dos gráficos

# ── Atalhos de data ────────────────────────────────────────────────────────
HOJE   = date.today()
# Usa o mês anterior como padrão (dados mais prováveis de existir)
_MES_ANTERIOR_FIM   = HOJE.replace(day=1) - timedelta(days=1)
_MES_ANTERIOR_INICIO = _MES_ANTERIOR_FIM.replace(day=1)

ATALHOS_DATAS = {
    "hoje":          (HOJE,                          HOJE),
    "ultimos_7":     (HOJE - timedelta(days=6),      HOJE),
    "este_mes":      (HOJE.replace(day=1),           HOJE),
    "ultimos_30":    (HOJE - timedelta(days=29),     HOJE),
    "ultimos_6m":    (HOJE - timedelta(days=180),    HOJE),
    "este_ano":      (HOJE.replace(month=1, day=1),  HOJE),
}


def _card(titulo: str, conteudo: html.Div, cor_topo: str = COR_PRIMARIA) -> dbc.Card:
    """Wrapper de card com borda colorida no topo."""
    return dbc.Card(
        [
            dbc.CardHeader(
                titulo,
                style={
                    "background": cor_topo,
                    "color": "#fff",
                    "fontWeight": "bold",
                    "fontSize": "0.82rem",
                    "padding": "6px 12px",
                    "letterSpacing": "0.04em",
                },
            ),
            dbc.CardBody(conteudo, style={"padding": "8px"}),
        ],
        style={"borderRadius": "6px", "boxShadow": "0 1px 4px rgba(0,0,0,.12)", "marginBottom": "10px", "height": "100%"},
    )


def _tabela_resumo(table_id: str, colunas: list[dict], extra_styles: list[dict] | None = None) -> dash_table.DataTable:
    """Cria uma DataTable padronizada para os painéis analíticos."""
    cell_conditional = [
        {"if": {"column_id": c["id"]}, "textAlign": "right"}
        for c in colunas
        if c["id"] in ("percentual", "saldo", "quantidade", "necessidade_compra")
    ]
    #-------------------------------------------------------------------------
    # Adiciona larguras mínimas para colunas padrão
    #-------------------------------------------------------------------------
    default_widths = [
        {"if": {"column_id": "percentual"}, "minWidth": "120px"},
        {"if": {"column_id": "saldo"}, "minWidth": "90px"},
        {"if": {"column_id": "quantidade"}, "minWidth": "110px"},
        {"if": {"column_id": "necessidade_compra"}, "minWidth": "160px"},
    ]
    cell_conditional = default_widths + cell_conditional
    if extra_styles:
        cell_conditional = extra_styles + cell_conditional

    return dash_table.DataTable(
        id=table_id,
        columns=colunas,
        data=[],
        sort_action="native",
        filter_action="native",
        page_action="none",
        row_selectable="multi",
        selected_rows=[],
        fixed_rows={"headers": True, "data": 0},
        style_table={
            "overflowX": "auto",
            "overflowY": "auto",
            "minHeight": "320px",
            "maxHeight": "320px",
        },
        style_header={
            "backgroundColor": COR_PRIMARIA,
            "color": "white",
            "fontWeight": "bold",
            "textAlign": "center",
            "padding": "8px 10px",
            "fontSize": "0.82rem",
            "whiteSpace": "normal",
        },
        style_cell={
            "textAlign": "left",
            "padding": "6px 10px",
            "color": COR_TEXTO,
            "border": "1px solid #e0e6ed",
            "whiteSpace": "normal",
            "height": "auto",
            "fontSize": "0.84rem",
            "minWidth": "60px",
        },
        style_cell_conditional=cell_conditional,
        style_data_conditional=[
            {"if": {"row_index": "odd"}, "backgroundColor": "#f7f9fc"},
            {
                "if": {
                    "filter_query": "{necessidade_compra} > 0",
                    "column_id": "necessidade_compra",
                },
                "backgroundColor": COR_ACENTO,
                "color": "#fff",
                "fontWeight": "bold",
            },
            {
                "if": {
                    "filter_query": "{necessidade_compra} < 0",
                    "column_id": "necessidade_compra",
                },
                "backgroundColor": "#d9534f",
                "color": "#fff",
                "fontWeight": "bold",
            },
             {
                "if": {
                    "filter_query": "{necessidade_compra} = 0",
                    "column_id": "necessidade_compra",
                },
                "backgroundColor": "#15db30",
                "color": "#fff",
                "fontWeight": "bold",
            },
        ],
        style_as_list_view=False,
    )


def _colunas_padrao(incluir_necessidade: bool = True) -> list[dict]:
    cols = [
        {"name": "PERCENTUAL %", "id": "percentual",  "type": "numeric",
         "format": {"specifier": ".2f"}},
        {"name": "SALDO",        "id": "saldo",       "type": "numeric",
         "format": {"specifier": ",d"}},
        {"name": "QUANTIDADE",   "id": "quantidade",  "type": "numeric",
         "format": {"specifier": ",d"}},
    ]
    if incluir_necessidade:
        cols.append(
            {"name": "NECESSIDADE DE COMPRA", "id": "necessidade_compra",
             "type": "numeric", "format": {"specifier": ",.0f"}}
        )
    return cols


# ── Barra de filtros superior ──────────────────────────────────────────────
def _filtros_periodo() -> dbc.Card:
    btn_style = {
        "fontSize": "0.72rem",
        "padding": "3px 8px",
        "margin": "2px",
        "borderRadius": "4px",
    }
    return dbc.Card(
        dbc.CardBody(
            dbc.Row(
                [
                    dbc.Col(html.Strong("Emissão", style={"fontSize": "0.8rem"}), width="auto",
                            className="d-flex align-items-center"),
                    dbc.Col(
                        html.Div(
                            [
                                dbc.Button("Hoje",           id="btn-hoje",    color="secondary", outline=True, size="sm", style=btn_style),
                                dbc.Button("Este Mês",       id="btn-emes",    color="secondary", outline=True, size="sm", style=btn_style),
                                dbc.Button("Últimos 7 Dias", id="btn-7d",      color="secondary", outline=True, size="sm", style=btn_style),
                                dbc.Button("Últimos 30 Dias",id="btn-30d",     color="secondary", outline=True, size="sm", style=btn_style),
                                dbc.Button("Últimos 6 Meses",id="btn-6m",      color="secondary", outline=True, size="sm", style=btn_style),
                                dbc.Button("Este Ano",       id="btn-ano",     color="secondary", outline=True, size="sm", style=btn_style),
                            ],
                            className="d-flex flex-wrap",
                        ),
                        width="auto",
                    ),
                    dbc.Col(
                        dbc.Row(
                            [
                                dbc.Col(dcc.DatePickerSingle(
                                    id="data-de",
                                    date=_MES_ANTERIOR_INICIO,
                                    display_format="DD/MM/YYYY",
                                    placeholder="De",
                                    style={"fontSize": "0.78rem"},
                                ), width="auto"),
                                dbc.Col(html.Span("até", style={"lineHeight": "36px", "fontSize": "0.8rem"}), width="auto"),
                                dbc.Col(dcc.DatePickerSingle(
                                    id="data-ate",
                                    date=_MES_ANTERIOR_FIM,
                                    display_format="DD/MM/YYYY",
                                    placeholder="Até",
                                    style={"fontSize": "0.78rem"},
                                ), width="auto"),
                            ],
                            align="center",
                            className="g-1",
                        ),
                        width="auto",
                    ),
                    dbc.Col(
                        dbc.Button(
                            [html.I(className="bi bi-search me-1"), "Atualizar"],
                            id="btn-atualizar",
                            color="primary",
                            size="sm",
                            style={"fontSize": "0.78rem"},
                        ),
                        width="auto",
                        className="d-flex align-items-center",
                    ),
                ],
                align="center",
                className="g-2",
            ),
            style={"padding": "6px 12px"},
        ),
        style={"marginBottom": "8px", "borderLeft": f"4px solid {COR_PRIMARIA}"},
    )


def _filtros_dimensoes() -> dbc.Card:
    select_style = {"fontSize": "0.78rem", "height": "32px"}
    lbl_style    = {"fontSize": "0.72rem", "fontWeight": "bold", "marginBottom": "2px"}

    def _sel(id_: str, placeholder: str) -> html.Div:
        return html.Div(
            [
                html.Label(placeholder, style=lbl_style),
                dcc.Dropdown(
                    id=id_,
                    placeholder="Selecione...",
                    multi=True,
                    clearable=True,
                    style=select_style,
                ),
            ]
        )

    return dbc.Card(
        dbc.CardBody(
            dbc.Row(
                [
                    dbc.Col(_sel("fil-grupo-loja",   "Grupo de Loja"),   md=2),
                    dbc.Col(_sel("fil-loja",         "Loja"),            md=2),
                    dbc.Col(_sel("fil-grupo",        "Grupo"),           md=2),
                    dbc.Col(_sel("fil-subgrupo",     "Subgrupo"),        md=2),
                    dbc.Col(_sel("fil-departamento", "Departamento"),    md=2),
                    dbc.Col(_sel("fil-marca",        "Marca"),           md=2),
                    dbc.Col(_sel("fil-grade",        "Grade"),           md=2),
                    dbc.Col(_sel("fil-produto",      "Produto"),         md=3),
                    dbc.Col(
                        html.Div(
                            [
                                html.Label("Dias Cobertura", style=lbl_style),
                                dbc.Input(
                                    id="fil-cobertura",
                                    type="number",
                                    value=30,
                                    min=1,
                                    max=365,
                                    style={"fontSize": "0.78rem", "height": "32px"},
                                ),
                            ]
                        ),
                        md=1,
                    ),
                ],
                className="g-2",
            ),
            style={"padding": "6px 12px"},
        ),
        style={"marginBottom": "8px"},
    )


# ── Linha de KPIs (cards de resumo numérico) ──────────────────────────────
def _kpi_cards() -> dbc.Row:
    def _kpi(id_: str, titulo: str, cor: str) -> dbc.Col:
        return dbc.Col(
            dbc.Card(
                dbc.CardBody(
                    [
                        html.P(titulo, style={"fontSize": "0.72rem", "marginBottom": "2px",
                                              "color": "#666", "fontWeight": "bold"}),
                        html.H4(id=id_, children="—",
                                style={"color": cor, "fontWeight": "bold", "marginBottom": 0}),
                    ],
                    style={"padding": "10px 14px"},
                ),
                style={"borderTop": f"3px solid {cor}", "borderRadius": "6px",
                       "boxShadow": "0 1px 4px rgba(0,0,0,.1)"},
            ),
            md=3,
        )

    return dbc.Row(
        [
            _kpi("kpi-total-skus",         "Total SKUs Analisados",      COR_SECUNDARIA),
            _kpi("kpi-total-saldo",        "Saldo Total em Estoque",     COR_PRIMARIA),
            _kpi("kpi-total-vendas",       "Quantidade Faturada",        "#2E8B57"),
            _kpi("kpi-total-necessidade",  "Necessidade de Compra",      "#C0392B"),
        ],
        className="g-2 mb-2",
    )


# ── Linha de gráficos ──────────────────────────────────────────────────────
def _graficos() -> dbc.Row:
    return dbc.Row(
        [
            dbc.Col(
                _card(
                    "Total Quantidade por Grupo de Loja",
                    dcc.Graph(
                        id="grafico-loja",
                        config={"displayModeBar": False},
                        style={"height": "220px"},
                    ),
                ),
                md=6,
            ),
            dbc.Col(
                _card(
                    "Necessidade de Compra por Departamento",
                    dcc.Graph(
                        id="grafico-departamento",
                        config={"displayModeBar": False},
                        style={"height": "220px"},
                    ),
                ),
                md=6,
            ),
        ],
        className="g-2 mb-1",
    )


# ── Tabelas analíticas (linha 1: Departamento + Grupo + Subgrupo) ─────────
def _tabelas_linha1() -> dbc.Row:
    cols_dim = lambda nome_col: [{"name": nome_col.upper(), "id": "dimensao"}] + _colunas_padrao()

    return dbc.Row(
        [
            dbc.Col(
                _card(
                    "Departamento",
                    _tabela_resumo(
                        "tab-departamento",
                        [{"name": "DEPARTAMENTO", "id": "dimensao"}] + _colunas_padrao(),
                    ),
                    #cor_topo=COR_PRIMARIA,
                    cor_topo="#2E75B6",
                ),
                md=4,
            ),
            dbc.Col(
                _card(
                    "Grupo",
                    _tabela_resumo(
                        "tab-grupo",
                        [{"name": "GRUPO", "id": "dimensao"}] + _colunas_padrao(),
                    ),
                    cor_topo=COR_SECUNDARIA,
                ),
                md=4,
            ),
            dbc.Col(
                _card(
                    "Marca",
                    _tabela_resumo(
                        "tab-marca",
                        [{"name": "MARCA", "id": "dimensao"}] + _colunas_padrao(),
                    ),
                    cor_topo="#2E75B6",
                ),
                md=4,
            ),
        ],
        className="g-2 mb-1 align-items-stretch",
    )


# ── Tabelas analíticas (linha 2: Subgrupo + Grade) ────────────────────────
def _tabelas_linha2() -> dbc.Row:
    return dbc.Row(
        [
            dbc.Col(
                _card(
                    "Subgrupo",
                    _tabela_resumo(
                        "tab-subgrupo",
                        [{"name": "SUBGRUPO", "id": "dimensao"}] + _colunas_padrao(),
                    ),
                    cor_topo="#2E75B6",
                ),
                md=6,
            ),
            dbc.Col(
                _card(
                    "Grade (Tamanho)",
                    _tabela_resumo(
                        "tab-grade",
                        [{"name": "GRADE", "id": "dimensao"}] + _colunas_padrao(),
                    ),
                    cor_topo="#2E75B6",
                ),
                md=6,
            ),
        ],
        className="g-2 mb-1 align-items-stretch",
    )


# ── Tabela Produto (linha 3: ocupa tela toda) ─────────────────────────────
def _tabela_produto() -> dbc.Row:
    return dbc.Row(
        [
            dbc.Col(
                _card(
                    "Produtos com Necessidade de Compra",
                    _tabela_resumo(
                        "tab-produto",
                        [
                            {"name": "PRODUTO",    "id": "dimensao"},
                            {"name": "DESCRIÇÃO",  "id": "descricao"},
                        ] + _colunas_padrao(),
                        extra_styles=[
                            {"if": {"column_id": "descricao"}, "minWidth": "300px", "maxWidth": "500px", "whiteSpace": "normal"},
                            {"if": {"column_id": "dimensao"},  "minWidth": "80px",  "maxWidth": "100px"},
                        ],
                    ),
                    cor_topo="#2E75B6",
                ),
                md=12,
            ),
        ],
        className="g-2 mb-1",
    )


# ── Layout principal ──────────────────────────────────────────────────────
def criar_layout() -> html.Div:
    return html.Div(
        [
            # Store para dados em memória (evita re-query desnecessária)
            dcc.Store(id="store-dados"),
            dcc.Store(id="store-status"),
            # Store para drill-down: {"tabela": "tab-departamento", "coluna": "cod_departamento", "valor": "3 - FEMININO"}
            dcc.Store(id="store-drilldown", data=None),

            # Cabeçalho
            dbc.Navbar(
                dbc.Container(
                    dbc.Row(
                        [
                            dbc.Col(
                                html.Div(
                                    [
                                        html.Span("PARAÍSO DOS CALÇADOS",
                                                  style={"fontWeight": "bold", "fontSize": "1rem",
                                                         "color": "#fff", "letterSpacing": "0.06em"}),
                                        html.Span(" · Necessidade de Compra",
                                                  style={"color": "#cce", "fontSize": "0.85rem"}),
                                    ]
                                ),
                                width="auto",
                            ),
                            dbc.Col(
                                html.Div(id="txt-atualizado",
                                         style={"color": "#acd", "fontSize": "0.75rem",
                                                "textAlign": "right"}),
                            ),
                        ],
                        align="center",
                        justify="between",
                    ),
                    fluid=True,
                ),
                color=COR_PRIMARIA,
                dark=True,
                style={"padding": "6px 16px", "marginBottom": "10px"},
            ),

            # Conteúdo principal
            dbc.Container(
                [
                    # Spinner global enquanto carrega dados
                    dbc.Spinner(
                        html.Div(id="spinner-target"),
                        color="primary",
                        type="border",
                        size="sm",
                        fullscreen=False,
                    ),

                    _filtros_periodo(),
                    _filtros_dimensoes(),
                    _kpi_cards(),
                    _graficos(),
                    _tabelas_linha1(),
                    _tabelas_linha2(),
                    _tabela_produto(),

                   
                    
                    # Alerta de erro/status
                    html.Div(id="alerta-status"),
                ],
                fluid=True,
                style={"maxWidth": "1600px"},
            ),
        ],
        style={"backgroundColor": COR_FUNDO, "minHeight": "100vh", "fontFamily": "Segoe UI, sans-serif"},
    )
