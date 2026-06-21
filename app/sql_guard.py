from __future__ import annotations

import re


class SQLValidationError(ValueError):
    """Raised when generated SQL is unsafe to execute."""


_BLOCKED_KEYWORDS = {
    "alter",
    "attach",
    "copy",
    "create",
    "delete",
    "detach",
    "drop",
    "export",
    "import",
    "insert",
    "install",
    "load",
    "pragma",
    "replace",
    "truncate",
    "update",
    "vacuum",
}


def validate_readonly_sql(sql: str) -> str:
    normalized = _strip_single_trailing_semicolon(sql)
    lowered = normalized.lower()
    if not normalized:
        raise SQLValidationError("SQL 不能为空。")
    if ";" in normalized:
        raise SQLValidationError("禁止执行多语句 SQL。")
    if not re.match(r"^\s*(select|with)\b", lowered):
        raise SQLValidationError("只允许执行只读 SELECT 查询。")
    tokens = set(re.findall(r"[a-z_]+", lowered))
    blocked = sorted(tokens & _BLOCKED_KEYWORDS)
    if blocked:
        raise SQLValidationError(f"SQL 包含禁止关键字：{', '.join(blocked)}。")
    return normalized


def enforce_limit(sql: str, *, limit: int) -> str:
    normalized = _strip_single_trailing_semicolon(sql)
    if re.search(r"\blimit\s+\d+\s*$", normalized, flags=re.IGNORECASE):
        return normalized
    return f"SELECT * FROM ({normalized}) AS data_agent_limited LIMIT {limit}"


def _strip_single_trailing_semicolon(sql: str) -> str:
    stripped = sql.strip()
    if stripped.endswith(";"):
        stripped = stripped[:-1].strip()
    return stripped

