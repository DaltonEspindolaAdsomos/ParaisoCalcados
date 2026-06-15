"""
src/dashboard/callbacks.py
Toda a lógica reativa do painel Dash.

Fluxo principal:
  1. Usuário clica em atalho de data  → atualiza data-de / data-ate
  2. Usuário clica em "Atualizar"     → dispara query no banco → store-dados
  3. store-dados muda                 → atualiza KPIs, gráficos e tabelas
  4. Usuário clica "Exportar Excel"   → gera e faz download do .xlsx
"""
from __future__ import annotations

import io
from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd
import plotly.graph_objects as go

from dash import Input, Output, State, callback, ctx, dcc, no_update
import dash_bootstrap_components as dbc
from dash.exceptions import PreventUpdate

from src.dashboard.layout import ATALHOS_DATAS, COR_ACENTO, COR_BARRA, COR_PRIMARIA
from src.services.necessidade_service import NecessidadeService
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Chaves de SKU usadas para contar itens únicos
_SKU_CHAVES = ["cod_produto", "cod_cor", "cod_tam"]

# ── Helpers ───────────────────────────────────────────────────────────────

def _fmt_num(v: float | int) -> str:
    """Formata número com separador de milhar."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "—"
    return f"{v:,.0f}"


def _safe_date(value: str | date | None) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    try:
        # Remove timezone e pega só os 10 primeiros caracteres (YYYY-MM-DD)
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def _df_from_store(data: list[dict] | None) -> pd.DataFrame:
    if not data:
        return pd.DataFrame()
    return pd.DataFrame(data)


def _resumo_para_tabela(
    df: pd.DataFrame,
    coluna_grupo: str,
    coluna_descricao: str | None = None,
) -> list[dict]:
    """
    Agrega df pelo campo `coluna_grupo` e retorna lista de registros
    prontos para o DataTable, calculando percentual em relação ao total.
    """
    if df.empty or coluna_grupo not in df.columns:
        return []

    cols_agg: dict[str, Any] = {
        "saldo":               ("saldo",               "sum"),
        "quantidade":          ("quantidade_faturada",  "sum"),
        "necessidade_compra":  ("necessidade_compra",   "sum"),
    }
    if coluna_descricao and coluna_descricao in df.columns:
        cols_agg["descricao"] = (coluna_descricao, "first")

    resumo = (
        df.groupby(coluna_grupo, dropna=False, as_index=False)
        .agg(**cols_agg)
        .sort_values("necessidade_compra", ascending=False)
        .reset_index(drop=True)
    )

    total_qtd = resumo["quantidade"].sum()
    resumo["percentual"] = (
        (resumo["quantidade"] / total_qtd * 100).round(2)
        if total_qtd > 0 else 0.0
    )

    resumo.rename(columns={coluna_grupo: "dimensao"}, inplace=True)

    # Arredonda para exibição
    for col in ("saldo", "quantidade", "necessidade_compra"):
        resumo[col] = resumo[col].round(0).astype(int, errors="ignore")

    return resumo.to_dict("records")


def _grafico_barras(
    df: pd.DataFrame,
    coluna_grupo: str,
    coluna_valor: str,
    titulo_y: str,
    top_n: int = 15,
    cor: str = COR_BARRA,
    coluna_label: str | None = None,
) -> go.Figure:
    """Cria gráfico de barras horizontal simples."""
    if df.empty or coluna_grupo not in df.columns:
        fig = go.Figure()
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            xaxis_visible=False,
            yaxis_visible=False,
            annotations=[{"text": "Sem dados", "showarrow": False,
                          "font": {"size": 14, "color": "#999"}}],
        )
        return fig

    # Filtra nulos na coluna de grupo
    df_valid = df[df[coluna_grupo].notna()].copy()
    if df_valid.empty:
        fig = go.Figure()
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            xaxis_visible=False,
            yaxis_visible=False,
            annotations=[{"text": "Sem dados", "showarrow": False,
                          "font": {"size": 14, "color": "#999"}}],
        )
        return fig

    resumo = (
        df_valid.groupby(coluna_grupo, dropna=False)[coluna_valor]
        .sum()
        .nlargest(top_n)
        .reset_index()
    )
    resumo.columns = ["grupo", "valor"]

    # Usa coluna_label para exibição se disponível
    if coluna_label and coluna_label in df_valid.columns:
        mapa = df_valid[[coluna_grupo, coluna_label]].drop_duplicates().set_index(coluna_grupo)[coluna_label]
        resumo["label"] = resumo["grupo"].map(mapa).fillna(resumo["grupo"]).astype(str)
    else:
        resumo["label"] = resumo["grupo"].astype(str)

    fig = go.Figure(
        go.Bar(
            x=resumo["label"],
            y=resumo["valor"],
            marker_color=cor,
            text=resumo["valor"].apply(lambda v: f"{v:,.0f}"),
            textposition="outside",
            textfont={"size": 10},
        )
    )
    fig.update_layout(
        margin={"l": 30, "r": 10, "t": 10, "b": 60},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        xaxis={"tickangle": -30, "tickfont": {"size": 10}},
        yaxis={"title": titulo_y, "tickfont": {"size": 9}},
        showlegend=False,
        bargap=0.3,
    )
    return fig


# ── Registro de callbacks ─────────────────────────────────────────────────

def registrar(app, service: NecessidadeService) -> None:
    """Registra todos os callbacks no app Dash."""

    # ── 1. Atalhos de data ────────────────────────────────────────────────
    @app.callback(
        Output("data-de",       "date"),
        Output("data-ate",      "date"),
        Output("fil-cobertura", "value"),
        Input("btn-hoje",  "n_clicks"),
        Input("btn-emes",  "n_clicks"),
        Input("btn-7d",    "n_clicks"),
        Input("btn-30d",   "n_clicks"),
        Input("btn-6m",    "n_clicks"),
        Input("btn-ano",   "n_clicks"),
        prevent_initial_call=True,
    )
    def atualizar_datas(*_):
        from calendar import monthrange
        mapa = {
            "btn-hoje": "hoje",
            "btn-emes": "este_mes",
            "btn-7d":   "ultimos_7",
            "btn-30d":  "ultimos_30",
            "btn-6m":   "ultimos_6m",
            "btn-ano":  "este_ano",
        }
        atalho = mapa.get(ctx.triggered_id, "este_mes")
        de, ate = ATALHOS_DATAS[atalho]

        # Calcula dias de cobertura = dias restantes do mês a partir da data inicial
        ultimo_dia_mes = monthrange(de.year, de.month)[1]
        fim_mes = de.replace(day=ultimo_dia_mes)
        cobertura = (fim_mes - de).days + 1

        return str(de), str(ate), cobertura

    # ── 2. Popular dropdowns de filtro com valores únicos do banco ────────
    @app.callback(
        Output("fil-grupo-loja",   "options"),
        Output("fil-loja",         "options"),
        Output("fil-grupo",        "options"),
        Output("fil-subgrupo",     "options"),
        Output("fil-departamento", "options"),
        Output("fil-marca",        "options"),
        Output("fil-grade",        "options"),
        Output("fil-produto",      "options"),
        Input("store-dados", "data"),
        prevent_initial_call=True,
    )
    def popular_dropdowns(data):
        df = _df_from_store(data)
        if df.empty:
            vazio = [[] for _ in range(8)]
            return vazio

        def _opts(col: str, col_label: str | None = None) -> list[dict]:
            if col not in df.columns:
                return []
            if col_label and col_label in df.columns:
                pairs = df[[col, col_label]].drop_duplicates().dropna(subset=[col])
                pairs = pairs.sort_values(col_label)
                return [{"label": str(row[col_label]) if pd.notna(row[col_label]) else str(row[col]),
                         "value": str(row[col])} for _, row in pairs.iterrows()]
            # coluna já é o label (ex: "006 - CHINELOS")
            vals = sorted(df[col].dropna().unique().astype(str))
            return [{"label": v, "value": v} for v in vals]

        return (
            _opts("loja_grupo_descricao_codigo"),
            _opts("cod_loja",         "loja_descricao_codigo"),
            _opts("cod_grupo"),
            _opts("cod_subgrupo"),
            _opts("cod_departamento"),
            _opts("cod_marca"),
            _opts("cod_tam"),
            _opts("cod_produto",      "produto_descricao_codigo"),
        )

    # ── 3. Query principal → store-dados ─────────────────────────────────
    @app.callback(
        Output("store-dados",     "data"),
        Output("txt-atualizado",  "children"),
        Output("alerta-status",   "children"),
        Output("spinner-target",  "children"),
        Input("btn-atualizar",    "n_clicks"),
        State("data-de",          "date"),
        State("data-ate",         "date"),
        State("fil-cobertura",    "value"),
        prevent_initial_call=True,
    )
    def executar_query(n, data_de, data_ate, cobertura):
        de  = _safe_date(data_de)
        ate = _safe_date(data_ate)

        if not de or not ate:
            return no_update, no_update, dbc.Alert(
                "Informe datas válidas.", color="warning", dismissable=True
            ), no_update

        if ate < de:
            return no_update, no_update, dbc.Alert(
                "Data final deve ser ≥ data inicial.", color="danger", dismissable=True
            ), no_update

        cobertura = int(cobertura or 30)
        logger.info("Dashboard: query %s → %s | cobertura=%d", de, ate, cobertura)

        try:
            df = service.calcular(emi_de=de, emi_ate=ate,
                                  dias_cobertura_desejada=cobertura)
        except Exception as exc:
            logger.exception("Erro na query: %s", exc)
            return no_update, no_update, dbc.Alert(
                f"Erro ao consultar banco de dados: {exc}",
                color="danger", dismissable=True,
            ), no_update

        agora = datetime.now().strftime("%A, %d de %B de %Y %H:%M")
        txt   = f"Atualizado em: {agora}"

        if df.empty:
            return [], txt, dbc.Alert(
                "Nenhum dado encontrado para o período informado.", color="info"
            ), no_update

        return df.to_dict("records"), txt, None, no_update

    # ── 4. Filtros adicionais sobre os dados já carregados ────────────────
    def _aplicar_filtros_ui(
        data: list[dict],
        grupo_loja, loja, grupo, subgrupo, departamento, marca, grade, produto,
    ) -> pd.DataFrame:
        df = _df_from_store(data)
        if df.empty:
            return df

        filtros = {
            "loja_grupo_descricao_codigo": grupo_loja,
            "cod_loja":                    loja,
            "cod_grupo":                   grupo,
            "cod_subgrupo":                subgrupo,
            "cod_departamento":            departamento,
            "cod_marca":                   marca,
            "cod_tam":                     grade,
            "cod_produto":                 produto,
        }
        for col, vals in filtros.items():
            if vals and col in df.columns:
                df = df[df[col].astype(str).isin([str(v) for v in vals])]
        return df

    # ── 5. KPIs ───────────────────────────────────────────────────────────
    @app.callback(
        Output("kpi-total-skus",        "children"),
        Output("kpi-total-saldo",       "children"),
        Output("kpi-total-vendas",      "children"),
        Output("kpi-total-necessidade", "children"),
        Input("store-dados",      "data"),
        Input("fil-grupo-loja",   "value"),
        Input("fil-loja",         "value"),
        Input("fil-grupo",        "value"),
        Input("fil-subgrupo",     "value"),
        Input("fil-departamento", "value"),
        Input("fil-marca",        "value"),
        Input("fil-grade",        "value"),
        Input("fil-produto",      "value"),
    )
    def atualizar_kpis(data, gl, lj, gr, sg, dp, mk, grd, prd):
        df = _aplicar_filtros_ui(data, gl, lj, gr, sg, dp, mk, grd, prd)
        if df.empty:
            return "—", "—", "—", "—"
        total_skus = (
            df.drop_duplicates(subset=_SKU_CHAVES)
              .shape[0]
        )
        total_necessidade = df.loc[
            df["necessidade_compra"] < 0, "necessidade_compra"
        ].sum()
        return (
            _fmt_num(total_skus),
            _fmt_num(df["saldo"].sum()),
            _fmt_num(df["quantidade_faturada"].sum()),
            _fmt_num(total_necessidade),
        )

    # ── 6. Gráficos ───────────────────────────────────────────────────────
    @app.callback(
        Output("grafico-loja",         "figure"),
        Output("grafico-departamento", "figure"),
        Input("store-dados",      "data"),
        Input("fil-grupo-loja",   "value"),
        Input("fil-loja",         "value"),
        Input("fil-grupo",        "value"),
        Input("fil-subgrupo",     "value"),
        Input("fil-departamento", "value"),
        Input("fil-marca",        "value"),
        Input("fil-grade",        "value"),
        Input("fil-produto",      "value"),
    )
    def atualizar_graficos(data, gl, lj, gr, sg, dp, mk, grd, prd):
        df = _aplicar_filtros_ui(data, gl, lj, gr, sg, dp, mk, grd, prd)
        logger.debug(
            "atualizar_graficos: df=%d linhas, colunas=%s, "
            "loja_grupo_descricao_codigo nulos=%s, cod_departamento nulos=%s",
            len(df),
            list(df.columns) if not df.empty else [],
            df["loja_grupo_descricao_codigo"].isna().sum() if not df.empty and "loja_grupo_descricao_codigo" in df.columns else "col ausente",
            df["cod_departamento"].isna().sum() if not df.empty and "cod_departamento" in df.columns else "col ausente",
        )
        fig_loja = _grafico_barras(df, "loja_grupo_descricao_codigo", "quantidade_faturada",
                                   "Qtd Faturada", cor=COR_BARRA)
        fig_dept = _grafico_barras(df, "cod_departamento", "necessidade_compra",
                                   "Necessidade", cor=COR_ACENTO)
        return fig_loja, fig_dept

    # ── 7. Tabelas analíticas ─────────────────────────────────────────────
    _TAB_CONFIG = [
        ("tab-departamento", "cod_departamento", None),
        ("tab-grupo",        "cod_grupo",        None),
        ("tab-marca",        "cod_marca",        None),
        ("tab-subgrupo",     "cod_subgrupo",     None),
        ("tab-grade",        "cod_tam",          None),
        ("tab-produto",      "cod_produto",      "produto_codigo_descricao"),
    ]

    outputs_tabelas = [Output(tid, "data") for tid, _, _ in _TAB_CONFIG]

    @app.callback(
        *outputs_tabelas,
        Input("store-dados",      "data"),
        Input("fil-grupo-loja",   "value"),
        Input("fil-loja",         "value"),
        Input("fil-grupo",        "value"),
        Input("fil-subgrupo",     "value"),
        Input("fil-departamento", "value"),
        Input("fil-marca",        "value"),
        Input("fil-grade",        "value"),
        Input("fil-produto",      "value"),
    )
    def atualizar_tabelas(data, gl, lj, gr, sg, dp, mk, grd, prd):
        df = _aplicar_filtros_ui(data, gl, lj, gr, sg, dp, mk, grd, prd)
        resultados = []
        for _, col_grupo, col_desc in _TAB_CONFIG:
            registros = _resumo_para_tabela(df, col_grupo, col_desc)
            # TIREI O TOP 50 QUE ACHO QUE ESTÁ ERRADO.
            #if col_grupo == "cod_produto":
            #    registros = registros[:50]
            resultados.append(registros)
        return tuple(resultados)

    # ── 8. Drill-down: captura clique nas tabelas → store-drilldown ───────
    # Hierarquia: Departamento → Grupo → Subgrupo → Marca → Produto
    _DRILLDOWN_MAP = {
        "tab-departamento": "cod_departamento",
        "tab-grupo":        "cod_grupo",
        "tab-subgrupo":     "cod_subgrupo",
        "tab-marca":        "cod_marca",
        "tab-grade":        "cod_tam",
    }

    # Ordem da hierarquia
    _HIERARQUIA = ["tab-departamento", "tab-grupo", "tab-subgrupo", "tab-marca", "tab-grade"]

    @app.callback(
        Output("store-drilldown", "data"),
        Output("tab-departamento", "selected_rows"),
        Output("tab-grupo",        "selected_rows"),
        Output("tab-subgrupo",     "selected_rows"),
        Output("tab-marca",        "selected_rows"),
        Output("tab-grade",        "selected_rows"),
        Input("tab-departamento", "selected_rows"),
        Input("tab-grupo",        "selected_rows"),
        Input("tab-subgrupo",     "selected_rows"),
        Input("tab-marca",        "selected_rows"),
        Input("tab-grade",        "selected_rows"),
        State("tab-departamento", "data"),
        State("tab-grupo",        "data"),
        State("tab-subgrupo",     "data"),
        State("tab-marca",        "data"),
        State("tab-grade",        "data"),
        State("store-drilldown",  "data"),
        Input("btn-atualizar",    "n_clicks"),
        prevent_initial_call=True,
    )
    def capturar_drilldown(
        sel_dep, sel_grp, sel_sgr, sel_mar, sel_grd,
        data_dep, data_grp, data_sgr, data_mar, data_grd,
        drilldown_atual, _n,
    ):
        # Atualizar limpa tudo
        if ctx.triggered_id == "btn-atualizar":
            return {}, [], [], [], [], []

        tabela_clicada = ctx.triggered_id
        sel_map = {
            "tab-departamento": (sel_dep, data_dep),
            "tab-grupo":        (sel_grp, data_grp),
            "tab-subgrupo":     (sel_sgr, data_sgr),
            "tab-marca":        (sel_mar, data_mar),
            "tab-grade":        (sel_grd, data_grd),
        }

        if tabela_clicada not in sel_map:
            raise PreventUpdate

        sel_rows, tab_data = sel_map[tabela_clicada]
        coluna = _DRILLDOWN_MAP[tabela_clicada]

        # drilldown_atual é um dict {tabela: {coluna, valores, sel_rows}}
        filtros = dict(drilldown_atual or {})

        if not sel_rows or not tab_data:
            # Desmarcou tudo nessa tabela — remove esse nível e os downstream
            idx_nivel = _HIERARQUIA.index(tabela_clicada)
            for tid in _HIERARQUIA[idx_nivel:]:
                filtros.pop(tid, None)
        else:
            # Coleta valores selecionados
            valores = []
            for idx in sel_rows:
                if idx < len(tab_data):
                    v = tab_data[idx].get("dimensao")
                    if v:
                        valores.append(str(v))

            if not valores:
                raise PreventUpdate

            # Atualiza esse nível; limpa os downstream
            idx_nivel = _HIERARQUIA.index(tabela_clicada)
            for tid in _HIERARQUIA[idx_nivel + 1:]:
                filtros.pop(tid, None)

            filtros[tabela_clicada] = {
                "coluna": coluna,
                "valores": valores,
                "sel_rows": sel_rows,
            }

        # Reconstrói selected_rows de cada tabela a partir dos filtros
        sels = {tid: filtros.get(tid, {}).get("sel_rows", []) for tid in _HIERARQUIA}

        return (
            filtros,
            sels["tab-departamento"],
            sels["tab-grupo"],
            sels["tab-subgrupo"],
            sels["tab-marca"],
            sels["tab-grade"],
        )

    # ── 9. Aplica filtros acumulados nas tabelas downstream ───────────────
    _DOWNSTREAM = {
        "tab-departamento": ["tab-grupo", "tab-subgrupo", "tab-marca", "tab-grade", "tab-produto"],
        "tab-grupo":        ["tab-subgrupo", "tab-marca", "tab-grade", "tab-produto"],
        "tab-subgrupo":     ["tab-marca", "tab-grade", "tab-produto"],
        "tab-marca":        ["tab-grade", "tab-produto"],
        "tab-grade":        ["tab-produto"],
    }

    _ALL_TAB_IDS = ["tab-departamento", "tab-grupo", "tab-subgrupo",
                    "tab-marca", "tab-grade", "tab-produto"]

    @app.callback(
        *[Output(tid, "data", allow_duplicate=True) for tid in _ALL_TAB_IDS],
        Input("store-drilldown", "data"),
        State("store-dados",      "data"),
        State("fil-grupo-loja",   "value"),
        State("fil-loja",         "value"),
        State("fil-grupo",        "value"),
        State("fil-subgrupo",     "value"),
        State("fil-departamento", "value"),
        State("fil-marca",        "value"),
        State("fil-grade",        "value"),
        State("fil-produto",      "value"),
        prevent_initial_call=True,
    )
    def aplicar_drilldown(filtros, data, gl, lj, gr, sg, dp, mk, grd, prd):
        if filtros is None:
            raise PreventUpdate

        df_base = _aplicar_filtros_ui(data, gl, lj, gr, sg, dp, mk, grd, prd)

        # Sem nenhum filtro ativo — deixa o callback principal cuidar
        tabelas_com_filtro = [tid for tid in _HIERARQUIA if tid in filtros]
        if not tabelas_com_filtro:
            raise PreventUpdate

        resultados = []
        for tid in _ALL_TAB_IDS:
            _, col_grupo, col_desc = next(t for t in _TAB_CONFIG if t[0] == tid)

            # Descobre até qual nível aplicar filtros para essa tabela
            # Ex: para tab-subgrupo, aplica dep + grupo (tudo acima na hierarquia)
            idx_tid = _ALL_TAB_IDS.index(tid) if tid in _ALL_TAB_IDS else 99

            # Constrói df filtrado com todos os níveis acima desta tabela
            df_drill = df_base.copy()
            for nivel_tid in _HIERARQUIA:
                idx_nivel = _HIERARQUIA.index(nivel_tid)
                # Só aplica filtros de níveis acima desta tabela na hierarquia
                tid_hierarquia_idx = _HIERARQUIA.index(tid) if tid in _HIERARQUIA else 99
                if idx_nivel >= tid_hierarquia_idx:
                    break
                nivel = filtros.get(nivel_tid)
                if nivel:
                    coluna  = nivel["coluna"]
                    valores = nivel["valores"]
                    if coluna in df_drill.columns and valores:
                        df_drill = df_drill[df_drill[coluna].astype(str).isin(valores)]

            # Tabelas sem nenhum filtro acima → não precisa atualizar
            # a menos que seja downstream do primeiro nível ativo
            primeiro_nivel = tabelas_com_filtro[0]
            downstream_primeiro = _DOWNSTREAM.get(primeiro_nivel, [])

            if tid not in downstream_primeiro and tid != primeiro_nivel:
                resultados.append(no_update)
                continue

            registros = _resumo_para_tabela(df_drill, col_grupo, col_desc)
            if col_grupo == "cod_produto":
                registros = registros[:50]
            resultados.append(registros)

        return tuple(resultados)

    # ── 10. Exportar Excel ────────────────────────────────────────────────
    @app.callback(
        Output("download-excel", "data"),
        Input("btn-exportar",    "n_clicks"),
        State("store-dados",      "data"),
        State("fil-grupo-loja",   "value"),
        State("fil-loja",         "value"),
        State("fil-grupo",        "value"),
        State("fil-subgrupo",     "value"),
        State("fil-departamento", "value"),
        State("fil-marca",        "value"),
        State("fil-grade",        "value"),
        State("fil-produto",      "value"),
        prevent_initial_call=True,
    )
    def exportar_excel(n, data, gl, lj, gr, sg, dp, mk, grd, prd):
        if not n:
            raise PreventUpdate

        df = _aplicar_filtros_ui(data, gl, lj, gr, sg, dp, mk, grd, prd)
        if df.empty:
            raise PreventUpdate

        buffer = io.BytesIO()

        # Resumos por dimensão
        resumos = {}
        for nome, col, _ in [
            ("Por Departamento", "cod_departamento", None),
            ("Por Marca",        "cod_marca",        None),
            ("Por Grupo",        "cod_grupo",        None),
            ("Por Subgrupo",     "cod_subgrupo",     None),
            ("Por Grade",        "cod_tam",          None),
        ]:
            if col in df.columns:
                resumos[nome] = pd.DataFrame(_resumo_para_tabela(df, col))

        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="Detalhe SKU", index=False)
            for nome_aba, df_res in resumos.items():
                df_res.to_excel(writer, sheet_name=nome_aba[:31], index=False)

        buffer.seek(0)
        nome_arquivo = f"necessidade_compra_{date.today()}.xlsx"
        return dcc.send_bytes(buffer.read(), nome_arquivo)

        buffer.seek(0)
        nome_arquivo = f"necessidade_compra_{date.today()}.xlsx"
        return dcc.send_bytes(buffer.read(), nome_arquivo)
