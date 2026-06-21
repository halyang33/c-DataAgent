from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def test_chat_endpoint_returns_sql_result_table_and_explanation():
    client = TestClient(
        create_app(
            db_path=Path("lpm_hjkhfx_202604.duckdb"),
            metadata_path=Path("metadata/tables/lpm_hjkhfx.yaml"),
            default_limit=10,
            force_rule_based_agent=True,
        )
    )

    response = client.post("/api/chat", json={"question": "按月份看客户数"})

    assert response.status_code == 200
    body = response.json()
    assert "SUM(规模)" in body["sql"]
    assert body["columns"] == ["统计月份", "客户数"]
    assert body["rows"][0] == [202510, 1211543]
    assert body["explanation"]
    assert body["question_type"] == "simple_query"


def test_metadata_endpoint_reports_rule_based_mode():
    client = TestClient(
        create_app(
            db_path=Path("lpm_hjkhfx_202604.duckdb"),
            metadata_path=Path("metadata/tables/lpm_hjkhfx.yaml"),
            force_rule_based_agent=True,
        )
    )

    response = client.get("/api/metadata")

    assert response.status_code == 200
    body = response.json()
    assert body["agent_mode"] == "rule_based"


def test_chat_endpoint_answers_same_certificate_customer_count_without_llm():
    client = TestClient(
        create_app(
            db_path=Path("lpm_hjkhfx_202604.duckdb"),
            metadata_path=Path("metadata/tables/lpm_hjkhfx.yaml"),
            default_limit=10,
            force_rule_based_agent=True,
        )
    )

    response = client.post("/api/chat", json={"question": "同证单号客户有多少"})

    assert response.status_code == 200
    body = response.json()
    assert 'WHERE "是否同证单号客户" = 1' in body["sql"]
    assert body["columns"] == ["同证单号客户数"]
    assert body["rows"][0][0] > 0


def test_chat_endpoint_returns_analysis_sub_query_results():
    client = TestClient(
        create_app(
            db_path=Path("lpm_hjkhfx_202604.duckdb"),
            metadata_path=Path("metadata/tables/lpm_hjkhfx.yaml"),
            default_limit=5,
            force_rule_based_agent=True,
        )
    )

    response = client.post("/api/chat", json={"question": "按地市和渠道分析客户结构"})

    assert response.status_code == 200
    body = response.json()
    assert body["question_type"] == "analysis"
    assert len(body["sub_query_results"]) >= 2
    assert body["sub_query_results"][0]["sql"]


def test_chat_stream_endpoint_returns_workflow_events():
    client = TestClient(
        create_app(
            db_path=Path("lpm_hjkhfx_202604.duckdb"),
            metadata_path=Path("metadata/tables/lpm_hjkhfx.yaml"),
            default_limit=10,
            force_rule_based_agent=True,
        )
    )

    response = client.post("/api/chat/stream", json={"question": "同证单号客户有多少"})

    assert response.status_code == 200
    body = response.text
    assert "event: workflow" in body
    assert '"stage": "metadata_retrieval"' in body
    assert '"stage": "explain_plan"' in body
    assert '"stage": "final"' in body
