from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from app.db import DuckDBQueryService
from app.eval_harness.analyzer import categorize_failure
from app.eval_harness.models import EvalCase, EvalCaseResult
from app.eval_harness.scorer import score_case, summarize_results
from app.metadata import load_table_metadata
from app.pipeline import DataAgentPipeline


PHYSICAL_TABLE_NAME = "lpm_hjkhfx_202604"


class EvaluationHarness:
    def __init__(
        self,
        *,
        db_path: Path,
        metadata_path: Path,
        default_limit: int = 200,
    ) -> None:
        self.query_service = DuckDBQueryService(db_path, default_limit=default_limit)
        self.metadata = load_table_metadata(metadata_path, physical_table_name=PHYSICAL_TABLE_NAME)
        self.pipeline = DataAgentPipeline(metadata=self.metadata, query_service=self.query_service)

    def run_cases(self, cases: list[EvalCase]) -> list[EvalCaseResult]:
        return [self.run_case(case) for case in cases]

    def run_case(self, case: EvalCase) -> EvalCaseResult:
        result = EvalCaseResult(
            case_id=case.id,
            query=case.query,
            expected_type=case.expected_type,
            gold_sql=case.gold_sql,
        )
        events: list[dict[str, Any]] = []
        started = time.perf_counter()
        try:
            pipeline_result = self.pipeline.run(case.query, on_event=events.append)
            result.predicted_type = pipeline_result.question_type
            result.predicted_sql = pipeline_result.sql
            result.predicted_result = _rows_to_dicts(pipeline_result.columns, pipeline_result.rows)
            result.sub_queries = pipeline_result.sub_queries
            result.sub_query_results = pipeline_result.sub_query_results
            result.summary = pipeline_result.explanation
            result.node_trace = [event["stage"] for event in events]
            result.retrieval_hit = _retrieval_hit(events)
            if case.gold_sql:
                gold = self.query_service.execute(case.gold_sql)
                result.gold_result = _rows_to_dicts(gold.columns, gold.rows)
        except Exception as exc:
            result.error = str(exc)
        result.latency_ms = (time.perf_counter() - started) * 1000
        score_case(result, case)
        result.failure_category = categorize_failure(result.to_dict())
        return result


def load_dataset(path: Path) -> list[EvalCase]:
    raw_cases = json.loads(path.read_text(encoding="utf-8"))
    cases = []
    for raw in raw_cases:
        expected_range = raw.get("expected_sub_query_count") or [2, 5]
        cases.append(
            EvalCase(
                id=raw["id"],
                query=raw["query"],
                expected_type=raw["expected_type"],
                gold_sql=raw.get("gold_sql"),
                expected_sub_query_count=(int(expected_range[0]), int(expected_range[1])),
                tags=list(raw.get("tags", [])),
                difficulty=str(raw.get("difficulty", "")),
            )
        )
    return cases


def run_cli() -> None:
    parser = argparse.ArgumentParser(description="Run local data-agent evaluation harness.")
    parser.add_argument("--dataset", default="eval_harness/sample_dataset.json")
    parser.add_argument("--output", default="eval_harness/results.json")
    parser.add_argument("--db", default="lpm_hjkhfx_202604.duckdb")
    parser.add_argument("--metadata", default="metadata/tables/lpm_hjkhfx.yaml")
    args = parser.parse_args()

    harness = EvaluationHarness(db_path=Path(args.db), metadata_path=Path(args.metadata))
    results = harness.run_cases(load_dataset(Path(args.dataset)))
    summary = summarize_results(results)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(
            {"summary": summary, "results": [result.to_dict() for result in results]},
            ensure_ascii=False,
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Saved results to {output_path}")


def _rows_to_dicts(columns: list[str], rows: list[list[Any]]) -> list[dict[str, Any]]:
    return [dict(zip(columns, row)) for row in rows]


def _retrieval_hit(events: list[dict[str, Any]]) -> bool:
    for event in events:
        if event.get("stage") == "metadata_retrieval":
            payload = event.get("payload", {})
            return bool(payload.get("columns")) and bool(payload.get("metrics"))
    return False


if __name__ == "__main__":
    run_cli()

