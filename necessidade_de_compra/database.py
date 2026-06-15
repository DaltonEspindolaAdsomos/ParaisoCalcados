"""
database.py
Centraliza a conexão com o PostgreSQL via SQLAlchemy.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator, Mapping

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from src.utils.logger import get_logger

logger = get_logger(__name__)


class Database:
    """Wrapper simples sobre um Engine SQLAlchemy."""

    def __init__(self, url: str, *, pool_pre_ping: bool = True, echo: bool = False):
        self._engine: Engine = create_engine(
            url, pool_pre_ping=pool_pre_ping, echo=echo, future=True
        )

    @property
    def engine(self) -> Engine:
        return self._engine

    def test_connection(self) -> None:
        with self._engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        logger.info("Conexão com o banco verificada com sucesso.")

    @contextmanager
    def connect(self) -> Iterator[Any]:
        conn = self._engine.connect()
        try:
            yield conn
        finally:
            conn.close()

    def read_sql(
        self,
        sql: str,
        params: Mapping[str, Any] | None = None,
    ) -> pd.DataFrame:
        """Executa SQL e retorna DataFrame."""
        try:
            with self._engine.connect() as conn:
                df = pd.read_sql(text(sql), conn, params=dict(params or {}))
            logger.debug("Consulta executada (%d linhas).", len(df))
            return df
        except SQLAlchemyError as exc:
            logger.exception("Erro SQL: %s", exc)
            raise

    def dispose(self) -> None:
        self._engine.dispose()
