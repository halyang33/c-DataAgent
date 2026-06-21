from pathlib import Path

from app.eval_harness.analyzer import categorize_failure
from app.eval_harness.runner import EvaluationHarness, load_dataset
from app.eval_harness.scorer import compare_result_sets, summarize_results


def test_compare_result_sets_is_order_insensitive():
    left = [{"地市": "GZ", "客户数": 2}, {"地市": "SZ", "客户数": 3}]
    right = [{"客户数": 3, "地市": "SZ"}, {"客户数": 2, "地市": "GZ"}]

    assert compare_result_sets(left, right) is True


def test_harness_scores_tier1_execution_accuracy_with_gold_sql(tmp_path):
    dataset_path = tmp_path / "dataset.json"
    dataset_path.write_text(
        """
        [
          {
            "id": "sq-001",
            "query": "同证单号客户有多少",
            "expected_type": "simple_query",
            "gold_sql": "SELECT SUM(规模) AS 同证单号客户数 FROM lpm_hjkhfx_202604 WHERE \\"是否同证单号客户\\" = 1"
          }
        ]
        """,
        encoding="utf-8",
    )
    harness = EvaluationHarness(
        db_path=Path("lpm_hjkhfx_202604.duckdb"),
        metadata_path=Path("metadata/tables/lpm_hjkhfx.yaml"),
        default_limit=200,
    )

    results = harness.run_cases(load_dataset(dataset_path))

    assert len(results) == 1
    result = results[0]
    assert result.classify_correct is True
    assert result.sql_executable is True
    assert result.execution_match is True
    assert result.pipeline_success is True


def test_harness_scores_analysis_sub_query_quality(tmp_path):
    dataset_path = tmp_path / "dataset.json"
    dataset_path.write_text(
        """
        [
          {
            "id": "an-001",
            "query": "按地市和渠道分析客户结构",
            "expected_type": "analysis",
            "expected_sub_query_count": [2, 5]
          }
        ]
        """,
        encoding="utf-8",
    )
    harness = EvaluationHarness(
        db_path=Path("lpm_hjkhfx_202604.duckdb"),
        metadata_path=Path("metadata/tables/lpm_hjkhfx.yaml"),
        default_limit=5,
    )

    result = harness.run_cases(load_dataset(dataset_path))[0]

    assert result.classify_correct is True
    assert result.sub_query_reasonable is True
    assert result.sql_executable is True
    assert result.pipeline_success is True
    assert result.summary


def test_summarize_results_reports_five_dimensions(tmp_path):
    dataset_path = Path("eval_harness/sample_dataset.json")
    harness = EvaluationHarness(
        db_path=Path("lpm_hjkhfx_202604.duckdb"),
        metadata_path=Path("metadata/tables/lpm_hjkhfx.yaml"),
        default_limit=5,
    )

    summary = summarize_results(harness.run_cases(load_dataset(dataset_path)))

    assert set(summary["metrics"]) == {
        "classification_accuracy",
        "sql_executable_rate",
        "execution_accuracy",
        "sub_query_reasonable_rate",
        "pipeline_success_rate",
    }
    assert summary["total"] >= 3


def test_bad_case_categorizer_covers_failure_modes():
    assert categorize_failure({"classify_correct": False}) == "classification_error"
    assert categorize_failure({"sql_executable": False, "error": "syntax error"}) == "sql_syntax_error"
    assert categorize_failure({"expected_type": "simple_query", "sql_executable": True, "execution_match": False}) == "sql_semantic_error"
    assert categorize_failure({"expected_type": "analysis", "sql_executable": True, "execution_match": False}) == ""
    assert categorize_failure({"retrieval_hit": False}) == "retrieval_missing"
    assert categorize_failure({"sub_query_reasonable": False}) == "bad_sub_query_plan"
    assert categorize_failure({"error": "Request timed out."}) == "timeout"
