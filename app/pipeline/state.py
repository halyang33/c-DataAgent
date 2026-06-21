from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


QuestionType = Literal["simple_query", "analysis", "attribution"]


@dataclass(frozen=True)
class RetrievedItem:
    name: str
    kind: str
    score: float
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentState:
    question: str
    normalized_question: str = ""
    keywords: list[str] = field(default_factory=list)
    expanded_keywords: list[str] = field(default_factory=list)
    retrieved_columns: list[RetrievedItem] = field(default_factory=list)
    retrieved_metrics: list[RetrievedItem] = field(default_factory=list)
    retrieved_values: list[RetrievedItem] = field(default_factory=list)
    selected_columns: list[RetrievedItem] = field(default_factory=list)
    selected_metrics: list[RetrievedItem] = field(default_factory=list)
    context: dict[str, Any] = field(default_factory=dict)
    question_type: QuestionType = "simple_query"


@dataclass(frozen=True)
class PipelineResult:
    question_type: QuestionType
    sql: str
    executed_sql: str
    columns: list[str]
    rows: list[list[Any]]
    explanation: str
    validation_passed: bool = False
    sub_queries: list[str] = field(default_factory=list)
    sub_query_results: list[dict[str, Any]] = field(default_factory=list)
    retrieved_context: dict[str, Any] = field(default_factory=dict)

