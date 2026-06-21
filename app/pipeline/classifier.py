from __future__ import annotations

from app.pipeline.state import QuestionType


def classify_question(question: str) -> QuestionType:
    if "降档" in question and any(word in question for word in ["多少", "有多少", "客户数", "人数", "规模"]):
        return "simple_query"
    if any(word in question for word in ["为什么", "原因", "归因", "导致", "下降", "上升", "波动", "涨", "降"]):
        return "attribution"
    if any(word in question for word in ["分析", "结构", "分布", "占比", "趋势", "对比"]):
        if not any(word in question for word in ["多少", "有多少", "是多少"]):
            return "analysis"
    return "simple_query"
