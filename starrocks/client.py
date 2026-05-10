"""
StarRocks connection factory.
Uses mysql-connector-python (StarRocks is MySQL-wire compatible).
"""

from __future__ import annotations
from contextlib import contextmanager
from typing import Generator
import pandas as pd
import mysql.connector
from config.settings import STARROCKS


@contextmanager
def get_connection() -> Generator[mysql.connector.MySQLConnection, None, None]:
    """Yield a StarRocks connection and close it when done."""
    conn = mysql.connector.connect(
        host=STARROCKS.host,
        port=STARROCKS.port,
        user=STARROCKS.user,
        password=STARROCKS.password,
        database=STARROCKS.database,
        connect_timeout=30,
    )
    try:
        yield conn
    finally:
        conn.close()


def query_to_df(sql: str, params: tuple | None = None) -> pd.DataFrame:
    """Run a parameterized SQL query and return the results as a DataFrame."""
    with get_connection() as conn:
        return pd.read_sql(sql, conn, params=params)
