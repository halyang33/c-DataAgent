from __future__ import annotations

from pathlib import Path
import json
import queue
import threading
from typing import Any, List

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import load_settings
from app.db import DuckDBQueryService
from app.metadata import load_table_metadata
from app.pipeline import DataAgentPipeline


DEFAULT_DB_PATH = Path("lpm_hjkhfx_202604.duckdb")
DEFAULT_METADATA_PATH = Path("metadata/tables/lpm_hjkhfx.yaml")
PHYSICAL_TABLE_NAME = "lpm_hjkhfx_202604"


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class ChatResponse(BaseModel):
    question_type: str
    sql: str
    executed_sql: str
    columns: List[str]
    rows: List[List[Any]]
    explanation: str
    validation_passed: bool
    sub_queries: List[str] = []
    sub_query_results: List[dict[str, Any]] = []
    retrieved_context: dict[str, Any] = {}


def create_app(
    *,
    db_path: Path = DEFAULT_DB_PATH,
    metadata_path: Path = DEFAULT_METADATA_PATH,
    default_limit: int = 200,
    force_rule_based_agent: bool = False,
) -> FastAPI:
    settings = load_settings()
    metadata = load_table_metadata(
        metadata_path,
        physical_table_name=PHYSICAL_TABLE_NAME,
    )
    query_service = DuckDBQueryService(db_path, default_limit=default_limit)
    pipeline = DataAgentPipeline(metadata=metadata, query_service=query_service)

    app = FastAPI(title="升档客户分析问数智能体")
    static_dir = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(static_dir / "index.html")

    @app.get("/api/metadata")
    def get_metadata() -> dict[str, Any]:
        return {
            "display_name": metadata.display_name,
            "logical_table_name": metadata.logical_table_name,
            "physical_table_name": metadata.physical_table_name,
            "columns": metadata.column_names,
            "guidance": metadata.query_guidance,
            "agent_mode": "rule_based" if force_rule_based_agent else settings.agent_mode,
            "model": settings.model,
        }

    @app.post("/api/chat", response_model=ChatResponse)
    def chat(request: ChatRequest) -> ChatResponse:
        try:
            result = pipeline.run(request.question)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return ChatResponse(
            question_type=result.question_type,
            sql=result.sql,
            executed_sql=result.executed_sql,
            columns=result.columns,
            rows=result.rows,
            explanation=result.explanation,
            validation_passed=result.validation_passed,
            sub_queries=result.sub_queries,
            sub_query_results=result.sub_query_results,
            retrieved_context=result.retrieved_context,
        )

    @app.post("/api/chat/stream")
    def chat_stream(request: ChatRequest) -> StreamingResponse:
        def event_stream():
            event_queue: queue.Queue[tuple[str, dict[str, Any]] | None] = queue.Queue()

            def worker() -> None:
                try:
                    pipeline.run(
                        request.question,
                        on_event=lambda event: event_queue.put(("workflow", event)),
                    )
                except Exception as exc:
                    event_queue.put(("error", {"stage": "error", "message": str(exc), "payload": {}}))
                finally:
                    event_queue.put(None)

            threading.Thread(target=worker, daemon=True).start()

            while True:
                item = event_queue.get()
                if item is None:
                    break
                event_name, payload = item
                yield _sse(event_name, payload)

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    return app


app = create_app()


def _sse(event_name: str, payload: dict[str, Any]) -> str:
    data = json.dumps(payload, ensure_ascii=False, default=str)
    return f"event: {event_name}\ndata: {data}\n\n"
