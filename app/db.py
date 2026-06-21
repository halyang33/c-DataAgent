from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, List

import duckdb

from app.sql_guard import SQLValidationError, enforce_limit, validate_readonly_sql


@dataclass(frozen=True)
class QueryResult:
    columns: List[str]
    rows: List[List[Any]]
    executed_sql: str


class DuckDBQueryService:
    def __init__(self, db_path: Path, *, default_limit: int = 200) -> None:
        self.db_path = db_path
        self.default_limit = default_limit

    def execute(self, sql: str) -> QueryResult:
        try:
            safe_sql = validate_readonly_sql(sql)
        except SQLValidationError as exc:
            raise ValueError(str(exc)) from exc

        executed_sql = enforce_limit(safe_sql, limit=self.default_limit)
        with duckdb.connect(str(self.db_path), read_only=True) as connection:
            cursor = connection.execute(executed_sql)
            columns = [description[0] for description in cursor.description]
            rows = [list(row) for row in cursor.fetchall()]
        return QueryResult(columns=columns, rows=rows, executed_sql=executed_sql)

    def explain(self, sql: str) -> None:
        try:
            safe_sql = validate_readonly_sql(sql)
        except SQLValidationError as exc:
            raise ValueError(str(exc)) from exc
        with duckdb.connect(str(self.db_path), read_only=True) as connection:
            connection.execute(f"EXPLAIN {safe_sql}").fetchall()
