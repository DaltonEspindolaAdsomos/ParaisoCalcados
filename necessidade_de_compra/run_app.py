"""
run_app.py
Ponto de entrada do sistema de Necessidade de Compra.

Uso básico:
    python run_app.py --emi-de 2026-05-01 --emi-ate 2026-05-31

Exportar para Excel com resumos por Marca e Departamento:
    python run_app.py --emi-de 2026-05-01 --emi-ate 2026-05-31 \\
        --export resultado.xlsx --resumo marca departamento

Filtrar por loja e exportar CSV:
    python run_app.py --emi-de 2026-05-01 --emi-ate 2026-05-31 \\
        --loja 1,2,3 --export resultado.csv
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from config import load_settings
from database import Database
from src.services.necessidade_service import NecessidadeService
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Mapa: argumento CLI → coluna do DataFrame para agrupamento de resumo
RESUMOS_DISPONIVEIS: dict[str, str] = {
    "marca":        "cod_marca",
    "departamento": "cod_departamento",
    "grupo":        "cod_grupo",
    "subgrupo":     "cod_subgrupo",
    "loja":         "cod_loja",
    "produto":      "cod_produto",
}


def _parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Data inválida '{value}'. Use o formato YYYY-MM-DD."
        ) from exc


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sistema de Necessidade de Compra (estoque x vendas).",
        formatter_class=argparse.RawTextHelpFormatter,
    )

    # Período
    parser.add_argument("--emi-de",  required=True, type=_parse_date,
                        help="Data inicial de emissão (YYYY-MM-DD).")
    parser.add_argument("--emi-ate", required=True, type=_parse_date,
                        help="Data final de emissão (YYYY-MM-DD).")
    parser.add_argument("--dias-cobertura", type=int, default=30,
                        help="Dias de cobertura desejada (default: 30).")

    # Filtros opcionais (aceita lista separada por vírgula)
    parser.add_argument("--grupo-loja",   type=str, default=None)
    parser.add_argument("--loja",         type=str, default=None)
    parser.add_argument("--produto",      type=str, default=None)
    parser.add_argument("--grupo",        type=str, default=None)
    parser.add_argument("--subgrupo",     type=str, default=None)
    parser.add_argument("--departamento", type=str, default=None)
    parser.add_argument("--marca",        type=str, default=None)
    parser.add_argument("--grade",        type=str, default=None,
                        help="Grade / tamanho (ex: 34,35,36).")

    # Saída
    parser.add_argument(
        "--export", type=str, default=None,
        help="Caminho para exportar o resultado (.csv ou .xlsx).",
    )
    parser.add_argument(
        "--resumo",
        nargs="*",
        choices=list(RESUMOS_DISPONIVEIS.keys()),
        metavar=f"({' | '.join(RESUMOS_DISPONIVEIS)})",
        help=(
            "Dimensões para gerar abas de resumo no Excel.\n"
            "Exemplo: --resumo marca departamento"
        ),
    )
    parser.add_argument(
        "--top", type=int, default=20,
        help="Quantidade de produtos no ranking exibido no terminal (default: 20).",
    )

    return parser.parse_args(argv)


def _split_csv(value: str | None) -> list[str] | None:
    """Converte '1,2,3' em ['1','2','3']. Retorna None se vazio."""
    if not value:
        return None
    return [v.strip() for v in value.split(",") if v.strip()]


def _exibir_resumo_terminal(
    df: pd.DataFrame,
    coluna: str,
    titulo: str,
    top_n: int = 10,
) -> None:
    """Imprime um resumo agrupado formatado no terminal."""
    if coluna not in df.columns:
        logger.debug("Coluna '%s' não encontrada no DataFrame; resumo omitido.", coluna)
        return

    resumo = NecessidadeService.agrupar(df, [coluna], top_n=top_n)
    print(f"\n{'='*60}")
    print(f"  Resumo por {titulo} (Top {top_n})")
    print(f"{'='*60}")
    print(resumo.to_string(index=False))


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if args.emi_ate < args.emi_de:
        logger.error("--emi-ate (%s) é anterior a --emi-de (%s).",
                     args.emi_ate, args.emi_de)
        return 2

    # Carrega configurações e conecta ao banco
    settings = load_settings()
    db = Database(settings.database_url)

    try:
        db.test_connection()
    except Exception as exc:  # noqa: BLE001
        logger.exception("Falha ao conectar no banco: %s", exc)
        return 1

    # Monta dicionário de filtros
    filtros = {
        "grupo_loja":   _split_csv(args.grupo_loja),
        "loja":         _split_csv(args.loja),
        "produto":      _split_csv(args.produto),
        "grupo":        _split_csv(args.grupo),
        "subgrupo":     _split_csv(args.subgrupo),
        "departamento": _split_csv(args.departamento),
        "marca":        _split_csv(args.marca),
        "grade":        _split_csv(args.grade),
    }

    service = NecessidadeService(db=db, dias_cobertura_desejada=args.dias_cobertura)

    # ── Cálculo principal ─────────────────────────────────────────────────
    try:
        df = service.calcular(
            emi_de=args.emi_de,
            emi_ate=args.emi_ate,
            filtros=filtros,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Erro ao executar análise: %s", exc)
        return 1

    if df.empty:
        logger.warning("Nenhum dado encontrado para os filtros informados.")
        return 0

    logger.info("Total de SKUs analisados: %d", len(df))

    # ── Exibe ranking no terminal ─────────────────────────────────────────
    pd.set_option("display.max_rows", None)
    pd.set_option("display.width", 220)
    pd.set_option("display.float_format", "{:,.2f}".format)

    top = (
        df.sort_values("necessidade_compra", ascending=False)
        .head(args.top)
        .reset_index(drop=True)
    )
    print(f"\n{'='*60}")
    print(f"  Top {args.top} produtos com maior necessidade de compra")
    print(f"  Período: {args.emi_de} a {args.emi_ate} | Cobertura: {args.dias_cobertura} dias")
    print(f"{'='*60}")
    print(top.to_string(index=False))

    # ── Resumos no terminal ───────────────────────────────────────────────
    # Sempre exibe resumo por Marca e Departamento se as colunas existirem
    _exibir_resumo_terminal(df, "cod_marca",        "Marca",        top_n=10)
    _exibir_resumo_terminal(df, "cod_departamento", "Departamento", top_n=10)

    # ── Exportação ────────────────────────────────────────────────────────
    if args.export:
        export_path = Path(args.export)
        resumos: dict[str, pd.DataFrame] = {}

        # Monta abas de resumo para Excel se solicitadas via --resumo
        if args.resumo and export_path.suffix.lower() in {".xlsx", ".xlsm"}:
            for dim in args.resumo:
                coluna = RESUMOS_DISPONIVEIS[dim]
                if coluna in df.columns:
                    nome_aba = f"Por {dim.capitalize()}"
                    resumos[nome_aba] = NecessidadeService.agrupar(df, [coluna])
                else:
                    logger.warning(
                        "Coluna '%s' não encontrada; aba '%s' omitida.",
                        coluna, dim,
                    )

        service.exportar(df, export_path, resumos=resumos or None)
        logger.info("Resultado exportado para: %s", export_path.resolve())

    db.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
