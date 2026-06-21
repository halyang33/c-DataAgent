from __future__ import annotations

import re
from typing import Iterable

try:
    import jieba
except ImportError:  # pragma: no cover - dependency exists in normal install
    jieba = None

from app.metadata import TableColumn, TableMetadata
from app.pipeline.state import AgentState, RetrievedItem


_STOP_WORDS = {
    "的",
    "了",
    "有",
    "多少",
    "几",
    "个",
    "客户",
    "用户",
    "人数",
    "规模",
    "一下",
    "查询",
    "看",
    "按",
}


class MetadataRetrievalPipeline:
    def __init__(self, metadata: TableMetadata) -> None:
        self.metadata = metadata

    def run(self, question: str) -> AgentState:
        state = AgentState(question=question)
        state.normalized_question = _normalize(question)
        state.keywords = _tokenize(question)
        state.expanded_keywords = _expand_keywords(state.keywords, question)
        state.retrieved_columns = self._recall_columns(state.expanded_keywords, question)
        state.retrieved_metrics = self._recall_metrics(state.expanded_keywords, question)
        state.retrieved_values = self._recall_values(state.expanded_keywords, question)
        state.selected_columns = _rerank(state.retrieved_columns, limit=12)
        state.selected_metrics = _rerank(state.retrieved_metrics, limit=8)
        state.context = self._build_context(state)
        return state

    def _recall_columns(self, keywords: list[str], question: str) -> list[RetrievedItem]:
        items: list[RetrievedItem] = []
        for column in self.metadata.columns:
            score = _score_text(question, keywords, [column.name, column.role, column.meaning, column.note])
            if score > 0:
                items.append(
                    RetrievedItem(
                        name=column.name,
                        kind="column",
                        score=score,
                        payload={
                            "type": column.type,
                            "role": column.role,
                            "meaning": column.meaning,
                            "note": column.note,
                            "examples": column.examples or [],
                        },
                    )
                )
        return items

    def _recall_metrics(self, keywords: list[str], question: str) -> list[RetrievedItem]:
        metrics = [
            RetrievedItem(
                name="规模",
                kind="metric",
                score=_score_text(question, keywords, ["规模", "客户数", "用户数", "人数", "SUM(规模)"]) + 1,
                payload={"formula": "SUM(规模)", "description": "客户数、用户数、人数、规模默认口径"},
            )
        ]
        for column in self.metadata.columns:
            if column.role == "flag" and column.name.startswith("是否"):
                label = f"{column.name.removeprefix('是否')}数"
                score = _score_text(question, keywords, [column.name, label, column.note])
                if score > 0:
                    metrics.append(
                        RetrievedItem(
                            name=label,
                            kind="metric",
                            score=score + 0.5,
                            payload={"formula": f'SUM(规模) WHERE "{column.name}" = 1', "source_column": column.name},
                        )
                    )
        return metrics

    def _recall_values(self, keywords: list[str], question: str) -> list[RetrievedItem]:
        items: list[RetrievedItem] = []
        for column in self.metadata.columns:
            for value in column.examples or []:
                score = _score_value(question, str(value))
                if score > 0:
                    items.append(
                        RetrievedItem(
                            name=str(value),
                            kind="value",
                            score=score,
                            payload={"column": column.name},
                        )
                    )
        return items

    def _build_context(self, state: AgentState) -> dict:
        columns = [
            {
                "name": item.name,
                "type": item.payload.get("type", ""),
                "role": item.payload.get("role", ""),
                "description": item.payload.get("meaning", ""),
                "note": item.payload.get("note", ""),
            }
            for item in state.selected_columns
        ]
        if not any(column["name"] == "规模" for column in columns):
            scale = _find_column(self.metadata.columns, "规模")
            if scale is not None:
                columns.append({"name": "规模", "type": scale.type, "role": scale.role, "description": scale.meaning, "note": scale.note})
        return {
            "table_infos": [
                {
                    "name": self.metadata.physical_table_name,
                    "logical_name": self.metadata.logical_table_name,
                    "description": self.metadata.display_name,
                    "columns": columns,
                }
            ],
            "metric_infos": [
                {
                    "name": item.name,
                    "formula": item.payload.get("formula", ""),
                    "description": item.payload.get("description", ""),
                    "source_column": item.payload.get("source_column", ""),
                }
                for item in state.selected_metrics
            ],
            "values": [{"value": item.name, **item.payload} for item in state.retrieved_values],
        }


def _normalize(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _tokenize(text: str) -> list[str]:
    if jieba is not None:
        raw = jieba.lcut(text)
    else:
        raw = re.findall(r"[\u4e00-\u9fffA-Za-z0-9+~-]+", text)
    tokens = []
    for token in raw:
        token = token.strip()
        if not token or token in _STOP_WORDS or token.isdigit():
            continue
        tokens.append(token)
    return _dedupe(tokens + [text])


def _expand_keywords(tokens: list[str], question: str) -> list[str]:
    expanded = list(tokens)
    if "同证" in question:
        expanded += ["同证单号", "同证单号客户", "是否同证单号客户"]
    if any(word in question for word in ["客户", "用户", "人数", "规模", "多少"]):
        expanded += ["规模", "客户数", "用户数", "人数"]
    if "降档" in question:
        expanded += ["降档", "是否办理降档"]
    if "地市" in question:
        expanded += ["地市"]
    if "渠道" in question:
        expanded += ["主套餐办理渠道类型", "渠道"]
    return _dedupe(expanded)


def _score_text(question: str, keywords: Iterable[str], docs: Iterable[str]) -> float:
    joined = _normalize(" ".join(doc for doc in docs if doc))
    score = 0.0
    for keyword in keywords:
        compact = _normalize(keyword)
        if compact and compact in joined:
            score += len(compact) / 2
    return score


def _score_value(question: str, value: str) -> float:
    compact_question = _normalize(question)
    compact_value = _normalize(value)
    if not compact_value:
        return 0
    if compact_value in compact_question:
        return len(compact_value) + 10
    return 0


def _rerank(items: list[RetrievedItem], *, limit: int) -> list[RetrievedItem]:
    by_name: dict[str, RetrievedItem] = {}
    for item in items:
        current = by_name.get(item.name)
        if current is None or item.score > current.score:
            by_name[item.name] = item
    return sorted(by_name.values(), key=lambda item: item.score, reverse=True)[:limit]


def _find_column(columns: list[TableColumn], name: str) -> TableColumn | None:
    for column in columns:
        if column.name == name:
            return column
    return None


def _dedupe(values: list[str]) -> list[str]:
    result = []
    seen = set()
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result
