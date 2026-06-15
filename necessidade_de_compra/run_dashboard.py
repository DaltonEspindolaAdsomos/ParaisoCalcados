"""
run_dashboard.py
Inicia o painel visual de Necessidade de Compra (Dash / Plotly).

Uso:
    python run_dashboard.py
    python run_dashboard.py --port 8051 --debug

Acesse em: http://localhost:8050
"""
from __future__ import annotations

import argparse
import sys

import dash
import dash_bootstrap_components as dbc

from config import load_settings
from database import Database
from src.dashboard.callbacks import registrar
from src.dashboard.layout import criar_layout
from src.services.necessidade_service import NecessidadeService
from src.utils.logger import get_logger

logger = get_logger(__name__)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Painel visual de Necessidade de Compra.")
    p.add_argument("--port",  type=int, default=8050, help="Porta HTTP (default: 8050).")
    p.add_argument("--host",  type=str, default="127.0.0.1",
                   help="Host de escuta (default: 127.0.0.1).")
    p.add_argument("--debug", action="store_true",
                   help="Ativa modo debug com hot-reload.")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    # ── Conecta ao banco ──────────────────────────────────────────────────
    settings = load_settings()
    db = Database(settings.database_url)
    try:
        db.test_connection()
        logger.info("Banco conectado com sucesso.")
    except Exception as exc:
        logger.exception("Não foi possível conectar ao banco: %s", exc)
        return 1

    service = NecessidadeService(db=db)

    # ── Cria app Dash ──────────────────────────────────────────────────────
    app = dash.Dash(
        __name__,
        external_stylesheets=[
            dbc.themes.BOOTSTRAP,
            dbc.icons.BOOTSTRAP,         # ícones (bi-*)
        ],
        title="Necessidade de Compra · Paraíso dos Calçados",
        suppress_callback_exceptions=True,
        meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
    )

    app.layout = criar_layout()
    registrar(app, service)

    logger.info("Painel disponível em http://%s:%d", args.host, args.port)
    app.run(
        host=args.host,
        port=args.port,
        debug=args.debug,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
