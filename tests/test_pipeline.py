from pathlib import Path

from app.db import DuckDBQueryService
from app.metadata import load_table_metadata
from app.pipeline import DataAgentPipeline
from app.pipeline.classifier import classify_question
from app.pipeline.retrieval import MetadataRetrievalPipeline


def make_metadata():
    return load_table_metadata(
        Path("metadata/tables/lpm_hjkhfx.yaml"),
        physical_table_name="lpm_hjkhfx_202604",
    )


def test_metadata_retrieval_finds_flag_column_and_scale_metric():
    metadata = make_metadata()
    state = MetadataRetrievalPipeline(metadata).run("同证单号客户有多少")

    assert "同证单号客户" in state.expanded_keywords
    assert any(item.name == "是否同证单号客户" for item in state.selected_columns)
    assert any(item.name == "规模" for item in state.selected_metrics)
    assert state.context["table_infos"][0]["name"] == "lpm_hjkhfx_202604"


def test_metadata_retrieval_uses_examples_for_value_recall():
    metadata = make_metadata()
    state = MetadataRetrievalPipeline(metadata).run("电子渠道客户数")

    assert any(item.name == "电子渠道" and item.payload["column"] == "主套餐办理渠道类型" for item in state.retrieved_values)
    assert any(item.name == "主套餐办理渠道类型" for item in state.selected_columns)


def test_classifier_routes_three_question_tiers():
    assert classify_question("同证单号客户有多少") == "simple_query"
    assert classify_question("按地市和渠道分析客户结构") == "analysis"
    assert classify_question("202604客户数为什么下降") == "attribution"


def test_pipeline_simple_query_uses_explain_validated_sql_for_flag_count():
    metadata = make_metadata()
    service = DuckDBQueryService(Path("lpm_hjkhfx_202604.duckdb"), default_limit=20)
    events = []
    result = DataAgentPipeline(metadata=metadata, query_service=service).run(
        "同证单号客户有多少",
        on_event=events.append,
    )

    assert result.question_type == "simple_query"
    assert result.validation_passed is True
    assert 'WHERE "是否同证单号客户" = 1' in result.sql
    assert result.columns == ["同证单号客户数"]
    assert result.rows == [[5184742]]
    assert [event["stage"] for event in events] == [
        "metadata_retrieval",
        "classify_question",
        "generate_sql",
        "explain_plan",
        "execute_sql",
        "final",
    ]


def test_pipeline_simple_query_filters_by_recalled_field_value():
    metadata = make_metadata()
    service = DuckDBQueryService(Path("lpm_hjkhfx_202604.duckdb"), default_limit=20)

    result = DataAgentPipeline(metadata=metadata, query_service=service).run("电子渠道客户数")

    assert result.question_type == "simple_query"
    assert '"主套餐办理渠道类型" = ' in result.sql
    assert "'电子渠道'" in result.sql
    assert result.columns == ["客户数"]
    assert result.rows[0][0] > 0


def test_pipeline_prefers_explicit_flag_over_unrelated_field_values():
    metadata = make_metadata()
    service = DuckDBQueryService(Path("lpm_hjkhfx_202604.duckdb"), default_limit=20)

    result = DataAgentPipeline(metadata=metadata, query_service=service).run("办理宽带的客户数")

    assert 'WHERE "是否融宽带" = 1' in result.sql


def test_pipeline_recalled_value_uses_exact_value_match_not_substring():
    metadata = make_metadata()
    service = DuckDBQueryService(Path("lpm_hjkhfx_202604.duckdb"), default_limit=20)

    result = DataAgentPipeline(metadata=metadata, query_service=service).run("异网主卡客户数")

    assert "'异网主卡'" in result.sql
    assert "非异网主副卡" not in result.sql


def test_downgrade_count_is_simple_query_not_attribution():
    metadata = make_metadata()
    service = DuckDBQueryService(Path("lpm_hjkhfx_202604.duckdb"), default_limit=20)

    result = DataAgentPipeline(metadata=metadata, query_service=service).run("T+3月办理降档的客户有多少")

    assert result.question_type == "simple_query"
    assert 'WHERE "T+3月是否办理降档" = 1' in result.sql


def test_pipeline_analysis_runs_multiple_sub_queries():
    metadata = make_metadata()
    service = DuckDBQueryService(Path("lpm_hjkhfx_202604.duckdb"), default_limit=5)
    result = DataAgentPipeline(metadata=metadata, query_service=service).run("按地市和渠道分析客户结构")

    assert result.question_type == "analysis"
    assert 2 <= len(result.sub_queries) <= 5
    assert len(result.sub_query_results) == len(result.sub_queries)
    assert all(item["rows"] for item in result.sub_query_results)
    assert "地市" in result.explanation or "渠道" in result.explanation


def test_pipeline_analysis_emits_sub_query_events():
    metadata = make_metadata()
    service = DuckDBQueryService(Path("lpm_hjkhfx_202604.duckdb"), default_limit=5)
    events = []

    DataAgentPipeline(metadata=metadata, query_service=service).run(
        "按地市和渠道分析客户结构",
        on_event=events.append,
    )

    stages = [event["stage"] for event in events]
    assert "plan_analysis" in stages
    assert stages.count("sub_query_execute") >= 2
    assert stages[-1] == "final"
