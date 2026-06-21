import pytest

from app.sql_guard import SQLValidationError, enforce_limit, validate_readonly_sql


def test_validate_readonly_sql_accepts_select_and_with_queries():
    validate_readonly_sql("select 地市, sum(规模) from lpm_hjkhfx_202604 group by 地市")
    validate_readonly_sql(
        "with t as (select * from lpm_hjkhfx_202604) select count(*) from t"
    )


@pytest.mark.parametrize(
    "sql",
    [
        "delete from lpm_hjkhfx_202604",
        "drop table lpm_hjkhfx_202604",
        "select * from lpm_hjkhfx_202604; select 1",
        "copy lpm_hjkhfx_202604 to '/tmp/a.csv'",
        "pragma show_tables",
        "install httpfs",
        "load httpfs",
    ],
)
def test_validate_readonly_sql_rejects_dangerous_or_multi_statement_sql(sql):
    with pytest.raises(SQLValidationError):
        validate_readonly_sql(sql)


def test_enforce_limit_wraps_query_without_limit():
    sql = enforce_limit("select * from lpm_hjkhfx_202604", limit=100)

    assert sql == "SELECT * FROM (select * from lpm_hjkhfx_202604) AS data_agent_limited LIMIT 100"


def test_enforce_limit_keeps_query_with_limit():
    sql = enforce_limit("select * from lpm_hjkhfx_202604 limit 10", limit=100)

    assert sql == "select * from lpm_hjkhfx_202604 limit 10"

