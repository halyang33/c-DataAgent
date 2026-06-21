from pathlib import Path

from app.db import DuckDBQueryService


def test_query_service_returns_columns_rows_and_executed_sql():
    service = DuckDBQueryService(Path("lpm_hjkhfx_202604.duckdb"), default_limit=5)

    result = service.execute(
        "select 统计月份, sum(规模) as 客户数 "
        "from lpm_hjkhfx_202604 group by 统计月份 order by 统计月份"
    )

    assert result.columns == ["统计月份", "客户数"]
    assert result.rows[0] == [202510, 1211543]
    assert len(result.rows) == 5
    assert "LIMIT 5" in result.executed_sql


def test_query_service_rejects_write_sql():
    service = DuckDBQueryService(Path("lpm_hjkhfx_202604.duckdb"), default_limit=5)

    try:
        service.execute("drop table lpm_hjkhfx_202604")
    except ValueError as exc:
        assert "只允许执行只读 SELECT 查询" in str(exc)
    else:
        raise AssertionError("expected ValueError")

