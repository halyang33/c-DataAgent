from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.eval_harness.models import EvalCase, EvalCaseResult


def score_case(result: EvalCaseResult, case: EvalCase) -> EvalCaseResult:
    result.classify_correct = result.predicted_type == case.expected_type
    result.classification_score = 1 if result.classify_correct else 0

    if case.expected_type == "simple_query":
        result.sql_executable = bool(result.predicted_sql and not result.error)
        result.execution_match = compare_result_sets(result.gold_result, result.predicted_result)
        result.sub_query_reasonable = True
        result.pipeline_success = bool(result.predicted_sql and result.predicted_result is not None and not result.error)
    else:
        result.sql_executable = _all_sub_query_sql_executable(result)
        result.execution_match = False
        result.sub_query_reasonable = _sub_query_reasonable(result, case.expected_sub_query_count)
        result.pipeline_success = bool(result.sub_queries and result.sub_query_results and result.summary and not result.error)
    return result


def compare_result_sets(
    left: list[dict[str, Any]] | None,
    right: list[dict[str, Any]] | None,
    *,
    order_sensitive: bool = False,
) -> bool:
    if left is None or right is None:
        return False
    if len(left) != len(right):
        return False

    left_norm = [_normalize_row(row) for row in left]
    right_norm = [_normalize_row(row) for row in right]
    if order_sensitive:
        return left_norm == right_norm
    return sorted(left_norm) == sorted(right_norm)


def summarize_results(results: list[EvalCaseResult]) -> dict[str, Any]:
    total = len(results)
    simple = [result for result in results if result.expected_type == "simple_query"]
    analysis = [result for result in results if result.expected_type in {"analysis", "attribution"}]
    return {
        "total": total,
        "metrics": {
            "classification_accuracy": _rate(results, "classify_correct"),
            "sql_executable_rate": _rate(results, "sql_executable"),
            "execution_accuracy": _rate(simple, "execution_match"),
            "sub_query_reasonable_rate": _rate(analysis, "sub_query_reasonable"),
            "pipeline_success_rate": _rate(results, "pipeline_success"),
        },
        "by_type": _by_type(results),
        "failures": [result.to_dict() for result in results if result.failure_category],
    }


def _all_sub_query_sql_executable(result: EvalCaseResult) -> bool:
    if not result.sub_query_results:
        return False
    return all(item.get("sql") and not item.get("error") for item in result.sub_query_results)


def _sub_query_reasonable(result: EvalCaseResult, expected_range: tuple[int, int]) -> bool:
    count = len(result.sub_queries)
    if not (expected_range[0] <= count <= expected_range[1]):
        return False
    if not result.sub_query_results or not result.summary:
        return False
    return _all_sub_query_sql_executable(result)


def _normalize_row(row: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    return tuple(sorted((str(key), _normalize_value(value)) for key, value in row.items()))


def _normalize_value(value: Any) -> str:
    if isinstance(value, float):
        return str(Decimal(str(value)).quantize(Decimal("0.000001")).normalize())
    return str(value).strip()


def _rate(results: list[EvalCaseResult], attr: str) -> float:
    if not results:
        return 0.0
    return sum(1 for result in results if getattr(result, attr)) / len(results)


def _by_type(results: list[EvalCaseResult]) -> dict[str, dict[str, Any]]:
    by_type: dict[str, list[EvalCaseResult]] = {}
    for result in results:
        by_type.setdefault(result.expected_type, []).append(result)
    return {
        qtype: {
            "count": len(items),
            "classification_accuracy": _rate(items, "classify_correct"),
            "pipeline_success_rate": _rate(items, "pipeline_success"),
        }
        for qtype, items in by_type.items()
    }

