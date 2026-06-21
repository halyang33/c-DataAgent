from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Protocol

from openai import OpenAI

from app.metadata import TableMetadata


@dataclass(frozen=True)
class AgentResponse:
    sql: str
    explanation: str


class SQLGenerator(Protocol):
    def generate(self, question: str, metadata: TableMetadata) -> AgentResponse:
        ...


class DataAgent:
    def __init__(
        self,
        *,
        metadata: TableMetadata,
        generator: SQLGenerator | None = None,
        force_rule_based: bool = False,
    ) -> None:
        self.metadata = metadata
        if generator is not None:
            self.generator = generator
        elif force_rule_based or not os.getenv("OPENAI_API_KEY"):
            self.generator = RuleBasedSQLGenerator()
        else:
            self.generator = OpenAISQLGenerator()

    def answer(self, question: str) -> AgentResponse:
        deterministic = RuleBasedSQLGenerator().generate_if_confident(
            question=question,
            metadata=self.metadata,
        )
        if deterministic is not None:
            return deterministic
        try:
            return self.generator.generate(question=question, metadata=self.metadata)
        except Exception as exc:
            fallback = RuleBasedSQLGenerator().generate(question=question, metadata=self.metadata)
            return AgentResponse(
                sql=fallback.sql,
                explanation=f"大模型请求失败，已使用规则兜底回答。原始错误：{exc}",
            )


class RuleBasedSQLGenerator:
    """Small offline fallback for smoke tests and missing API keys."""

    def generate(self, question: str, metadata: TableMetadata) -> AgentResponse:
        confident = self.generate_if_confident(question=question, metadata=metadata)
        if confident is not None:
            return confident

        limit = _extract_limit(question, default=20)
        table = metadata.physical_table_name
        if any(word in question for word in ["月份", "月度", "趋势"]):
            sql = (
                "SELECT 统计月份, SUM(规模) AS 客户数 "
                f"FROM {table} "
                "GROUP BY 统计月份 "
                "ORDER BY 统计月份"
            )
        elif "降档" in question:
            month_field = _pick_downgrade_field(question)
            sql = (
                f"SELECT 地市, SUM(规模) AS 降档客户数 "
                f"FROM {table} "
                f"WHERE \"{month_field}\" = 1 "
                "GROUP BY 地市 "
                "ORDER BY 降档客户数 DESC "
                f"LIMIT {limit}"
            )
        elif "地市" in question or "城市" in question:
            sql = (
                "SELECT 地市, SUM(规模) AS 客户数 "
                f"FROM {table} "
                "GROUP BY 地市 "
                "ORDER BY 客户数 DESC "
                f"LIMIT {limit}"
            )
        else:
            sql = f"SELECT SUM(规模) AS 客户数 FROM {table}"
        return AgentResponse(
            sql=sql,
            explanation=(
                "规则兜底生成 SQL：客户数、用户数、规模类问题默认使用 SUM(规模)，"
                "并只查询当前固定单表。配置 OPENAI_API_KEY 后会使用大模型生成更灵活的 SQL。"
            ),
        )

    def generate_if_confident(
        self,
        *,
        question: str,
        metadata: TableMetadata,
    ) -> AgentResponse | None:
        flag_column = _match_numeric_flag_column(question, metadata)
        if flag_column is None:
            return None
        label = _metric_label_for_flag(flag_column.name)
        sql = (
            f"SELECT SUM(规模) AS {label} "
            f"FROM {metadata.physical_table_name} "
            f"WHERE \"{flag_column.name}\" = 1"
        )
        return AgentResponse(
            sql=sql,
            explanation=(
                f"识别到问题命中 0/1 标志字段「{flag_column.name}」。"
                f"按口径筛选该字段 = 1 后，对「规模」求和得到「{label}」。"
            ),
        )


class OpenAISQLGenerator:
    def __init__(self, *, model: str | None = None) -> None:
        self.client = OpenAI()
        self.model = model or os.getenv("DATA_AGENT_MODEL", "gpt-4.1-mini")

    def generate(self, question: str, metadata: TableMetadata) -> AgentResponse:
        prompt = _build_prompt(question=question, metadata=metadata)
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "你是一个企业问数智能体的 SQL 生成器。"
                        "你只能基于提供的表和字段生成 DuckDB 只读 SQL。"
                        "必须返回 JSON，不要返回 Markdown。"
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0,
        )
        content = response.choices[0].message.content or "{}"
        payload = json.loads(content)
        sql = str(payload.get("sql", "")).strip()
        explanation = str(payload.get("explanation", "")).strip()
        if not sql:
            raise ValueError("模型没有返回 SQL。")
        return AgentResponse(sql=sql, explanation=explanation)


def _build_prompt(*, question: str, metadata: TableMetadata) -> str:
    return (
        f"{metadata.to_prompt_context()}\n\n"
        "生成要求：\n"
        "- 只返回 JSON：{\"sql\": \"...\", \"explanation\": \"...\"}。\n"
        "- SQL 必须使用真实可查询表名，不要使用逻辑表名。\n"
        "- 只允许 SELECT 或 WITH 查询。\n"
        "- 客户数、用户数、人数、规模默认使用 SUM(规模)，不要使用 COUNT(*)。\n"
        "- 0/1 标志位统计客户数时，先筛选字段 = 1，再 SUM(规模)。\n"
        "- DOU、套包六项跨维度汇总默认使用 SUM(指标 * 规模) / NULLIF(SUM(规模), 0)。\n\n"
        f"用户问题：{question}"
    )


def _extract_limit(question: str, *, default: int) -> int:
    match = re.search(r"(前|top\s*)(\d+)", question, flags=re.IGNORECASE)
    if match:
        return max(1, min(int(match.group(2)), 100))
    return default


def _pick_downgrade_field(question: str) -> str:
    match = re.search(r"T\+([1-7])", question, flags=re.IGNORECASE)
    month = match.group(1) if match else "1"
    return f"T+{month}月是否办理降档"


def _match_numeric_flag_column(question: str, metadata: TableMetadata):
    compact_question = _compact_text(question)
    for column in metadata.columns:
        if column.role != "flag" or column.type not in {"integer", "BIGINT", "bigint"}:
            continue
        candidates = {
            _compact_text(column.name),
            _compact_text(column.name.removeprefix("是否")),
        }
        if any(candidate and candidate in compact_question for candidate in candidates):
            return column
    return None


def _metric_label_for_flag(column_name: str) -> str:
    return f"{column_name.removeprefix('是否')}数"


def _compact_text(text: str) -> str:
    return re.sub(r"[\s，。！？、,.!?：:；;的了有多少几个人数客户用户规模]", "", text)
