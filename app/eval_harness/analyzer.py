from __future__ import annotations

from typing import Any


ERROR_CATEGORIES = {
    "classification_error": "分类错误",
    "sql_syntax_error": "SQL 语法错误",
    "sql_semantic_error": "SQL 语义错误",
    "retrieval_missing": "召回缺失",
    "bad_sub_query_plan": "子查询拆解不合理",
    "timeout": "超时",
    "unknown": "未知错误",
}


def categorize_failure(result: dict[str, Any]) -> str:
    error = str(result.get("error") or "")
    if "timeout" in error.lower() or "timed out" in error.lower() or "超时" in error:
        return "timeout"
    if result.get("classify_correct") is False:
        return "classification_error"
    if result.get("retrieval_hit") is False:
        return "retrieval_missing"
    if result.get("sub_query_reasonable") is False:
        return "bad_sub_query_plan"
    if result.get("sql_executable") is False:
        return "sql_syntax_error"
    if (
        result.get("expected_type") == "simple_query"
        and result.get("sql_executable") is True
        and result.get("execution_match") is False
    ):
        return "sql_semantic_error"
    if result.get("pipeline_success") is False:
        return "unknown"
    return ""
