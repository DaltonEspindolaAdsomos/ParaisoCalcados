"""
src/services/necessidade_service.py
Regras de negócio da Necessidade de Compra.

Lógica central:
    necessidade_compra = max(0, estoque_desejado - saldo)
    onde estoque_desejado = media_diaria_vendas * dias_cobertura_desejada

Toda a lógica vetorial usa np.where / operações Pandas diretas —
sem apply() linha a linha — para máxima performance.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from database import Database
from src.utils.logger import get_logger

logger = get_logger(__name__)

QUERY_PATH = Path(__file__).resolve().parents[1] / "queries" / "necessidade_compra.sql"

# ---------------------------------------------------------------------------
# Mapeamento de filtros -> (coluna SQL, parâmetro nomeado)
# ---------------------------------------------------------------------------
FILTROS_DISPONIVEIS: dict[str, tuple[str, str]] = {
    "loja":         ("inf.notloj",              "lojas"),
    "grupo_loja":   ("gloj.glocod",             "grupos_loja"),
    "produto":      ("TRIM(inf.procod)",        "produtos"),
    "grade":        ("TRIM(inf.itvtam)",        "grades"),
    "grupo":        ("TRIM(prod.grucod)",       "grupos"),
    "subgrupo":     ("prod.sgrcod",             "subgrupos"),
    "departamento": ("prod.dptcod",             "departamentos"),
    "marca":        ("prod.marcod",             "marcas"),
}

# Chaves de granularidade mínima do resultado
GROUP_KEYS = ("cod_loja", "cod_produto", "cod_cor", "cod_tam")

# ---------------------------------------------------------------------------
# Colunas de resumo disponíveis para agrupamento analítico
# ---------------------------------------------------------------------------
COLUNAS_RESUMO = {
    "departamento": "cod_departamento",
    "marca":        "cod_marca",
    "grupo":        "cod_grupo",
    "subgrupo":     "cod_subgrupo",
    "loja":         "cod_loja",
    "produto":      "cod_produto",
}


@dataclass
class NecessidadeService:
    db: Database
    dias_cobertura_desejada: int = 30
    query_path: Path = field(default=QUERY_PATH)

    # ------------------------------------------------------------------ SQL
    def _carregar_query(self) -> str:
        if not self.query_path.exists():
            raise FileNotFoundError(f"SQL não encontrado: {self.query_path}")
        return self.query_path.read_text(encoding="utf-8")

    @staticmethod
    def _aplicar_filtros(
        sql: str,
        filtros: Mapping[str, Sequence[str] | None] | None,
    ) -> tuple[str, dict[str, Any]]:
        """
        Injeta dinamicamente cláusulas AND ... = ANY(:param) antes do GROUP BY.
        Apenas filtros com valores não-vazios são inseridos.
        """
        params: dict[str, Any] = {}
        if not filtros:
            return sql, params

        clausulas: list[str] = []
        for nome, valores in filtros.items():
            if not valores:
                continue
            if nome not in FILTROS_DISPONIVEIS:
                logger.warning("Filtro desconhecido ignorado: %s", nome)
                continue
            coluna, param = FILTROS_DISPONIVEIS[nome]
            clausulas.append(f"AND {coluna} = ANY(:{param})")
            params[param] = list(valores)

        if not clausulas:
            return sql, params

        marcador = "GROUP BY"
        idx = sql.rfind(marcador)
        injecao = "\n  " + "\n  ".join(clausulas) + "\n"
        if idx == -1:
            return sql + "\n" + "\n".join(clausulas), params
        return sql[:idx] + injecao + sql[idx:], params

    # ----------------------------------------------------------------- core
    def calcular(
        self,
        emi_de: date,
        emi_ate: date,
        filtros: Mapping[str, Sequence[str] | None] | None = None,
        *,
        dias_cobertura_desejada: int | None = None,
    ) -> pd.DataFrame:
        """
        Executa a consulta e calcula as métricas de necessidade de compra.

        Etapas:
          1. Carrega SQL e injeta filtros dinâmicos.
          2. Lê dados do PostgreSQL → DataFrame.
          3. Deduplica saldo (caso o JOIN traga múltiplas linhas por SKU).
          4. Calcula métricas com lógica totalmente vetorizada (np.where).

        Retorna um DataFrame com colunas:
          cod_loja, cod_produto, cod_cor, cod_tam,
          saldo, quantidade_faturada,
          media_diaria, cobertura_dias, necessidade_compra
        """
        cobertura = dias_cobertura_desejada or self.dias_cobertura_desejada
        if cobertura <= 0:
            raise ValueError("dias_cobertura_desejada deve ser > 0")

        dias_periodo = (emi_ate - emi_de).days + 1
        if dias_periodo <= 0:
            raise ValueError("Período inválido: emi_ate deve ser >= emi_de")

        sql_base = self._carregar_query()
        sql, extra_params = self._aplicar_filtros(sql_base, filtros)
        params: dict[str, Any] = {
            "emi_de": emi_de.isoformat() if emi_de else "",
            "emi_ate": emi_ate.isoformat() if emi_ate else "",
            **extra_params
        }

        logger.info(
            "Executando análise: %s a %s (%d dias) | cobertura desejada=%d",
            emi_de, emi_ate, dias_periodo, cobertura,
        )
        df = self.db.read_sql(sql, params=params)

        if df.empty:
            logger.warning("Consulta retornou 0 linhas.")
            return df

        # Deduplica antes de calcular para garantir 1 linha por SKU
        df = self._deduplicar_saldo(df)
        df = self._calcular_metricas(
            df, dias_periodo=dias_periodo, dias_cobertura=cobertura
        )
        return df

    # ---------------------------------------------------------- deduplicação
    @staticmethod
    def _deduplicar_saldo(df: pd.DataFrame) -> pd.DataFrame:
        """
        Garante uma única linha por combinação (cod_loja, cod_produto, cod_cor, cod_tam).

        Por que isso é necessário?
        ---------------------------
        O LEFT JOIN entre estoque_extrato e analise_vendas pode gerar múltiplas
        linhas de saldo para o mesmo SKU quando há mais de um registro de estoque
        cadastrado (ex.: lotes diferentes, movimentações ainda abertas).
        Sem esse tratamento, somar o saldo depois geraria duplicidade e inflaria
        a necessidade de compra.

        Estratégia:
          - saldo             → soma (todo o estoque físico do SKU conta)
          - quantidade_faturada → max (vendas já estão consolidadas no CTE;
                                       múltiplas linhas repetiriam o mesmo valor)
          - demais colunas descritivas → first (são iguais em todas as linhas duplicadas)
        """
        chaves = [c for c in GROUP_KEYS if c in df.columns]
        if not chaves:
            return df

        # Identifica colunas numéricas e descritivas dinamicamente
        cols_numericas_soma = ["saldo", "quantidade_faturada"]
        cols_descritivas    = [
            c for c in df.columns
            if c not in chaves + cols_numericas_soma
        ]

        agg_dict: dict[str, str] = {}
        for c in cols_numericas_soma:
            if c in df.columns:
                agg_dict[c] = "sum"
        for c in cols_descritivas:
            agg_dict[c] = "first"

        df_dedup = (
            df.groupby(chaves, dropna=False, as_index=False)
            .agg(agg_dict)
        )
        duplicatas = len(df) - len(df_dedup)
        if duplicatas > 0:
            logger.debug("Deduplicação removeu %d linha(s) duplicada(s).", duplicatas)
        return df_dedup

    # ------------------------------------------------------------ métricas
    @staticmethod
    def _calcular_metricas(
        df: pd.DataFrame,
        *,
        dias_periodo: int,
        dias_cobertura: int,
    ) -> pd.DataFrame:
        """
        Calcula as métricas de necessidade de compra de forma 100% vetorizada.

        Lógica:
          media_diaria        = quantidade_faturada / dias_periodo
          estoque_desejado    = media_diaria * dias_cobertura
          necessidade_compra  = max(0, estoque_desejado - saldo)   ← np.where

          cobertura_dias      = saldo / media_diaria
                                (NaN quando media_diaria == 0, i.e., produto sem venda)

        Uso de np.where (vetorizado):
          Evita loop linha a linha; equivale a um IF vetorial aplicado sobre
          o array inteiro de uma vez, muito mais rápido que df.apply().
        """
        df = df.copy()

        # 1. Garantia de tipos numéricos
        df["saldo"] = pd.to_numeric(df["saldo"], errors="coerce").fillna(0)
        df["quantidade_faturada"] = pd.to_numeric(
            df["quantidade_faturada"], errors="coerce"
        ).fillna(0)

        # 2. Média diária de vendas
        df["media_diaria"] = df["quantidade_faturada"] / dias_periodo

        # 3. Cobertura atual em dias
        #    np.where(condição, valor_se_verdadeiro, valor_se_falso)
        #    → quando media_diaria == 0 não há sentido dividir; resulta em NaN
        df["cobertura_dias"] = np.where(
            df["media_diaria"] > 0,
            df["saldo"] / df["media_diaria"],
            np.nan,                          # sem vendas → cobertura indefinida
        )

        # 4. Estoque desejado para cobrir N dias de vendas
        estoque_desejado = df["media_diaria"] * dias_cobertura

        # 5. Necessidade de compra — nova regra solicitada:
        #    necessidade_compra = saldo - quantidade_faturada
        #    (mantemos comportamento vetorizado; resultado pode ser
        #     negativo se quantidade_faturada for maior que saldo)
        df["necessidade_compra"] = df["saldo"] - df["quantidade_faturada"]

        # 6. Arredondamentos para apresentação
        df["media_diaria"]       = df["media_diaria"].round(4)
        df["cobertura_dias"]     = df["cobertura_dias"].round(1)
        df["necessidade_compra"] = df["necessidade_compra"].round(2)

        # 7. Retorna somente as colunas relevantes (preservando descritivas se existirem)
        colunas_fixas = [
            "cod_loja", "cod_produto", "cod_cor", "cod_tam",
            "saldo", "quantidade_faturada",
            "media_diaria", "cobertura_dias", "necessidade_compra",
        ]
        colunas_extras = [
            c for c in df.columns if c not in colunas_fixas
        ]
        colunas_saida = [c for c in colunas_fixas if c in df.columns] + colunas_extras
        return df[colunas_saida]

    # ----------------------------------------------------------- agregações
    @staticmethod
    def agrupar(
        df: pd.DataFrame,
        by: Sequence[str],
        *,
        top_n: int | None = None,
        ordenar_por: str = "necessidade_compra",
    ) -> pd.DataFrame:
        """
        Agrupa o resultado por colunas arbitrárias e recalcula os totais.

        Exemplo de uso:
            resumo_marca = service.agrupar(df, ["cod_marca"])
            resumo_depto = service.agrupar(df, ["cod_departamento", "cod_marca"])

        Parâmetros:
            by         – lista de colunas para agrupar (devem existir no df)
            top_n      – se informado, retorna apenas os N maiores por `ordenar_por`
            ordenar_por– coluna usada para ordenar (default: necessidade_compra)
        """
        if df.empty:
            return df

        faltantes = [c for c in by if c not in df.columns]
        if faltantes:
            logger.warning(
                "Colunas ausentes para agrupamento (serão ignoradas): %s", faltantes
            )
            by = [c for c in by if c in df.columns]
        if not by:
            return df

        resumo = (
            df.groupby(list(by), dropna=False, as_index=False)
            .agg(
                saldo               =("saldo",                "sum"),
                quantidade_faturada =("quantidade_faturada",  "sum"),
                necessidade_compra  =("necessidade_compra",   "sum"),
                qtd_skus            =("cod_produto",          "nunique"),
            )
            .sort_values(ordenar_por, ascending=False)
            .reset_index(drop=True)
        )

        # Recalcula cobertura consolidada para o grupo
        resumo["media_diaria_grupo"] = (
            resumo["quantidade_faturada"] / resumo["quantidade_faturada"].sum()
            * resumo["saldo"].sum()
            if resumo["quantidade_faturada"].sum() > 0 else np.nan
        )

        if top_n:
            resumo = resumo.head(top_n)

        return resumo

    # ------------------------------------------------------------ exportação
    @staticmethod
    def exportar(
        df: pd.DataFrame,
        caminho: Path,
        *,
        resumos: dict[str, pd.DataFrame] | None = None,
    ) -> Path:
        """
        Exporta o DataFrame principal para CSV ou Excel.

        Para Excel (.xlsx), aceita um dicionário `resumos` com DataFrames
        adicionais que serão gravados em abas separadas com formatação básica.

        Exemplo:
            service.exportar(
                df,
                Path("resultado.xlsx"),
                resumos={
                    "Por Marca":        resumo_marca,
                    "Por Departamento": resumo_depto,
                }
            )
        """
        caminho = Path(caminho)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        ext = caminho.suffix.lower()

        if ext == ".csv":
            df.to_csv(caminho, index=False, sep=";", decimal=",", encoding="utf-8-sig")
            logger.info("CSV exportado: %s (%d linhas)", caminho, len(df))

        elif ext in {".xlsx", ".xlsm"}:
            with pd.ExcelWriter(caminho, engine="openpyxl") as writer:
                # Aba principal com todos os detalhes
                df.to_excel(writer, sheet_name="Necessidade Compra", index=False)

                # Abas de resumo opcionais
                if resumos:
                    for nome_aba, df_resumo in resumos.items():
                        nome_aba = nome_aba[:31]  # Excel limita a 31 chars
                        df_resumo.to_excel(writer, sheet_name=nome_aba, index=False)

            # Pós-processamento: formatação visual das abas
            NecessidadeService._formatar_excel(caminho)
            logger.info("Excel exportado: %s (%d linhas)", caminho, len(df))

        else:
            raise ValueError(f"Extensão não suportada: {ext}. Use .csv ou .xlsx")

        return caminho

    @staticmethod
    def _formatar_excel(caminho: Path) -> None:
        """
        Aplica formatação visual ao arquivo Excel gerado:
          - Cabeçalho com fundo azul escuro e texto branco/negrito
          - Auto-ajuste de largura das colunas
          - Congelamento da primeira linha
          - Formatação numérica para colunas de quantidade e valor
        """
        HEADER_FILL  = PatternFill("solid", fgColor="1F4E79")  # azul escuro
        HEADER_FONT  = Font(color="FFFFFF", bold=True)
        NUMBER_FMT   = "#,##0.00"
        INTEGER_FMT  = "#,##0"

        colunas_inteiras = {"saldo", "quantidade_faturada", "qtd_skus",
                            "necessidade_compra"}
        colunas_decimal  = {"media_diaria", "cobertura_dias"}

        wb = load_workbook(caminho)
        for ws in wb.worksheets:
            # Cabeçalho
            for cell in ws[1]:
                cell.fill      = HEADER_FILL
                cell.font      = HEADER_FONT
                cell.alignment = Alignment(horizontal="center")

            # Congela linha do cabeçalho
            ws.freeze_panes = "A2"

            # Auto-filtro na primeira linha
            ws.auto_filter.ref = ws.dimensions

            # Formatação numérica e largura de colunas
            for col_idx, cell in enumerate(ws[1], start=1):
                col_name = (cell.value or "").lower().replace(" ", "_")
                col_letter = get_column_letter(col_idx)

                # Determina formato numérico
                if col_name in colunas_inteiras:
                    num_fmt = INTEGER_FMT
                elif col_name in colunas_decimal:
                    num_fmt = NUMBER_FMT
                else:
                    num_fmt = None

                # Calcula largura pelo maior valor da coluna
                max_len = max(
                    (len(str(c.value)) for c in ws[col_letter] if c.value is not None),
                    default=10,
                )
                ws.column_dimensions[col_letter].width = min(max_len + 4, 40)

                if num_fmt:
                    for row_cell in ws[col_letter][1:]:   # pula cabeçalho
                        row_cell.number_format = num_fmt

        wb.save(caminho)
