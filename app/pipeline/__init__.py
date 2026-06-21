from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from app.db import DuckDBQueryService
from app.metadata import TableMetadata
from app.pipeline.classifier import classify_question
from app.pipeline.retrieval import MetadataRetrievalPipeline
from app.pipeline.sql_builder import build_simple_sql, build_sub_query_sql, plan_sub_queries
from app.pipeline.state import PipelineResult

WorkflowEvent = dict[str, Any]
EventCallback = Callable[[WorkflowEvent], None]


class DataAgentPipeline:
    def __init__(self, *, metadata: TableMetadata, query_service: DuckDBQueryService) -> None:
        self.metadata = metadata
        self.query_service = query_service
        self.retrieval = MetadataRetrievalPipeline(metadata)

    def run(self, question: str, *, on_event: EventCallback | None = None) -> PipelineResult:
        state = self.retrieval.run(question)
        _emit(
            on_event,
            "metadata_retrieval",
            "元数据定位完成",
            {
                "keywords": state.expanded_keywords,
                "columns": [item.name for item in state.selected_columns],
                "metrics": [item.name for item in state.selected_metrics],
            },
        )
        state.question_type = classify_question(question)
        _emit(on_event, "classify_question", "问题分类完成", {"question_type": state.question_type})
        if state.question_type == "simple_query":
            result = self._run_simple(question, state, on_event=on_event)
        else:
            result = self._run_analysis(question, state, on_event=on_event)
        _emit(
            on_event,
            "final",
            "流程完成",
            {
                "question_type": result.question_type,
                "sql": result.sql,
                "columns": result.columns,
                "rows": result.rows,
                "explanation": result.explanation,
                "sub_queries": result.sub_queries,
                "sub_query_results": result.sub_query_results,
            },
        )
        return result

    def _run_simple(self, question: str, state, *, on_event: EventCallback | None) -> PipelineResult:
        sql, explanation = build_simple_sql(question, self.metadata, state)
        _emit(on_event, "generate_sql", "已生成单条 SQL", {"sql": sql})
        self.query_service.explain(sql)
        _emit(on_event, "explain_plan", "EXPLAIN PLAN 校验通过", {"sql": sql, "passed": True})
        query_result = self.query_service.execute(sql)
        _emit(
            on_event,
            "execute_sql",
            "SQL 执行完成",
            {"columns": query_result.columns, "rows": query_result.rows, "executed_sql": query_result.executed_sql},
        )
        return PipelineResult(
            question_type=state.question_type,
            sql=sql,
            executed_sql=query_result.executed_sql,
            columns=query_result.columns,
            rows=query_result.rows,
            explanation=explanation,
            validation_passed=True,
            retrieved_context=state.context,
        )

    def _run_analysis(self, question: str, state, *, on_event: EventCallback | None) -> PipelineResult:
        sub_queries = plan_sub_queries(question)
        _emit(on_event, "plan_analysis", "复杂问题已拆解为子查询", {"sub_queries": sub_queries})
        with ThreadPoolExecutor(max_workers=min(len(sub_queries), 5)) as executor:
            results = list(executor.map(lambda sub_query: self._execute_sub_query(sub_query, on_event=on_event), sub_queries))
        explanation = _summarize(state.question_type, results)
        _emit(on_event, "summarize", "分析汇总完成", {"explanation": explanation})
        return PipelineResult(
            question_type=state.question_type,
            sql="",
            executed_sql="",
            columns=[],
            rows=[],
            explanation=explanation,
            validation_passed=True,
            sub_queries=sub_queries,
            sub_query_results=results,
            retrieved_context=state.context,
        )

    def _execute_sub_query(self, sub_query: str, *, on_event: EventCallback | None) -> dict[str, Any]:
        sql = build_sub_query_sql(sub_query, self.metadata)
        _emit(on_event, "sub_query_generate_sql", f"子查询 SQL 已生成：{sub_query}", {"sub_query": sub_query, "sql": sql})
        self.query_service.explain(sql)
        _emit(on_event, "sub_query_explain_plan", f"子查询 EXPLAIN 通过：{sub_query}", {"sub_query": sub_query, "sql": sql})
        result = self.query_service.execute(sql)
        payload = {
            "sub_query": sub_query,
            "sql": sql,
            "executed_sql": result.executed_sql,
            "columns": result.columns,
            "rows": result.rows,
        }
        _emit(on_event, "sub_query_execute", f"子查询执行完成：{sub_query}", payload)
        return {
            "sub_query": sub_query,
            "sql": sql,
            "executed_sql": result.executed_sql,
            "columns": result.columns,
            "rows": result.rows,
        }


def _summarize(question_type: str, sub_query_results: list[dict[str, Any]]) -> str:
    labels = [item["sub_query"] for item in sub_query_results]
    if question_type == "attribution":
        return f"已按 {len(labels)} 个角度并行查询归因线索：" + "、".join(labels) + "。"
    return f"已按 {len(labels)} 个角度并行查询客户结构：" + "、".join(labels) + "。"


def _emit(
    on_event: EventCallback | None,
    stage: str,
    message: str,
    payload: dict[str, Any],
) -> None:
    if on_event is None:
        return
    on_event({"stage": stage, "message": message, "payload": payload})
