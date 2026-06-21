from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


QuestionType = Literal["simple_query", "analysis", "attribution"]


@dataclass(frozen=True)
class EvalCase:
    id: str
    query: str
    expected_type: QuestionType
    gold_sql: str | None = None
    expected_sub_query_count: tuple[int, int] = (2, 5)
    tags: list[str] = field(default_factory=list)
    difficulty: str = ""


@dataclass
class EvalCaseResult:
    case_id: str
    query: str
    expected_type: QuestionType
    predicted_type: str | None = None
    gold_sql: str | None = None
    predicted_sql: str = ""
    gold_result: list[dict[str, Any]] | None = None
    predicted_result: list[dict[str, Any]] | None = None
    sub_queries: list[str] = field(default_factory=list)
    sub_query_results: list[dict[str, Any]] = field(default_factory=list)
    summary: str = ""
    error: str = ""
    latency_ms: float = 0.0
    retrieval_hit: bool = True
    node_trace: list[str] = field(default_factory=list)

    classification_score: int = 0
    classify_correct: bool = False
    sql_executable: bool = False
    execution_match: bool = False
    sub_query_reasonable: bool = False
    pipeline_success: bool = False
    failure_category: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

