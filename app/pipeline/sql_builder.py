from __future__ import annotations

import re

from app.metadata import TableMetadata
from app.pipeline.state import AgentState


def build_simple_sql(question: str, metadata: TableMetadata, state: AgentState) -> tuple[str, str]:
    flag_column = _selected_flag_column(question, state)
    if flag_column:
        label = f"{flag_column.removeprefix('是否')}数"
        return (
            f'SELECT SUM(规模) AS "{label}" FROM {metadata.physical_table_name} WHERE "{flag_column}" = 1',
            f"识别到 0/1 标志字段「{flag_column}」，筛选为 1 后按 SUM(规模) 统计。",
        )
    value_filter = _selected_value_filter(state)
    if value_filter is not None:
        column, value = value_filter
        return (
            f'SELECT SUM(规模) AS 客户数 FROM {metadata.physical_table_name} WHERE "{column}" = {_quote_sql_string(value)}',
            f"识别到字段值「{value}」属于字段「{column}」，按该字段值过滤后使用 SUM(规模) 统计客户数。",
        )
    if "地市" in question:
        limit = _extract_limit(question, default=20)
        return (
            f"SELECT 地市, SUM(规模) AS 客户数 FROM {metadata.physical_table_name} GROUP BY 地市 ORDER BY 客户数 DESC LIMIT {limit}",
            "按地市分组，并使用 SUM(规模) 统计客户数。",
        )
    if any(word in question for word in ["月份", "月度", "趋势"]):
        return (
            f"SELECT 统计月份, SUM(规模) AS 客户数 FROM {metadata.physical_table_name} GROUP BY 统计月份 ORDER BY 统计月份",
            "按统计月份分组，并使用 SUM(规模) 统计客户数。",
        )
    return (
        f"SELECT SUM(规模) AS 客户数 FROM {metadata.physical_table_name}",
        "未识别到更细维度，使用 SUM(规模) 返回总客户数。",
    )


def plan_sub_queries(question: str) -> list[str]:
    sub_queries = []
    if "地市" in question or "区域" in question or "各" in question:
        sub_queries.append("按地市统计客户数")
    if "渠道" in question:
        sub_queries.append("按主套餐办理渠道类型统计客户数")
    if "套餐" in question:
        sub_queries.append("按升档后套餐区间统计客户数")
    if "话费" in question:
        sub_queries.append("按话费方案类型统计客户数")
    if "趋势" in question or "月份" in question:
        sub_queries.append("按统计月份统计客户数")
    if len(sub_queries) < 2:
        sub_queries.extend(["按地市统计客户数", "按主套餐办理渠道类型统计客户数"])
    return _dedupe(sub_queries)[:5]


def build_sub_query_sql(sub_query: str, metadata: TableMetadata) -> str:
    mapping = {
        "地市": "地市",
        "主套餐办理渠道类型": "主套餐办理渠道类型",
        "升档后套餐区间": "升档后套餐区间",
        "话费方案类型": "话费方案类型",
        "统计月份": "统计月份",
    }
    dimension = "地市"
    for key, value in mapping.items():
        if key in sub_query:
            dimension = value
            break
    return (
        f'SELECT "{dimension}", SUM(规模) AS 客户数 '
        f"FROM {metadata.physical_table_name} "
        f'GROUP BY "{dimension}" '
        "ORDER BY 客户数 DESC"
    )


def _selected_flag_column(question: str, state: AgentState) -> str | None:
    compact_question = _compact(question)
    for item in state.selected_columns:
        if item.payload.get("role") == "flag" and item.name.startswith("是否"):
            compact_name = _compact(item.name)
            compact_short_name = _compact(item.name.removeprefix("是否"))
            compact_meaning = _compact(str(item.payload.get("meaning", "")))
            if (
                compact_name in compact_question
                or compact_short_name in compact_question
                or (compact_meaning and compact_meaning in compact_question)
                or (compact_short_name and compact_short_name in compact_meaning and compact_short_name in compact_question)
                or any(term and term in compact_question for term in _flag_candidate_terms(item.name, str(item.payload.get("meaning", ""))))
            ):
                return item.name
    downgrade = _downgrade_column_from_question(question)
    if downgrade:
        return downgrade
    return None


def _downgrade_column_from_question(question: str) -> str | None:
    if "降档" not in question:
        return None
    match = re.search(r"T\+([1-7])", question, flags=re.IGNORECASE)
    month = match.group(1) if match else "1"
    return f"T+{month}月是否办理降档"


def _selected_value_filter(state: AgentState) -> tuple[str, str] | None:
    if not state.retrieved_values:
        return None
    value = sorted(state.retrieved_values, key=lambda item: item.score, reverse=True)[0]
    column = value.payload.get("column")
    if not column:
        return None
    return str(column), value.name


def _quote_sql_string(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _extract_limit(question: str, *, default: int) -> int:
    match = re.search(r"(前|top\s*)(\d+)", question, flags=re.IGNORECASE)
    if match:
        return max(1, min(int(match.group(2)), 100))
    return default


def _dedupe(values: list[str]) -> list[str]:
    result = []
    for value in values:
        if value not in result:
            result.append(value)
    return result


def _compact(text: str) -> str:
    return re.sub(r"[\s，。！？、,.!?：:；;的了有多少几个人数客户用户规模]", "", text)


def _flag_candidate_terms(name: str, meaning: str) -> list[str]:
    terms = [
        name.removeprefix("是否"),
        name.removeprefix("是否").removeprefix("融"),
        meaning.removeprefix("是否"),
        meaning.removeprefix("是否").removeprefix("同办"),
    ]
    return [_compact(term) for term in terms if len(_compact(term)) >= 2]
