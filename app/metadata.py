from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List

import yaml


@dataclass(frozen=True)
class TableColumn:
    name: str
    type: str
    role: str
    meaning: str = ""
    note: str = ""
    examples: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class TableMetadata:
    logical_table_name: str
    physical_table_name: str
    display_name: str
    grain: str
    primary_metric: str
    query_guidance: List[str]
    columns: List[TableColumn]
    primary_metric_note: str = ""

    @property
    def column_names(self) -> List[str]:
        return [column.name for column in self.columns]

    def to_prompt_context(self) -> str:
        guidance = "\n".join(f"- {item}" for item in self.query_guidance)
        columns = "\n".join(
            f"- {column.name}: type={column.type}, role={column.role}"
            + (f", meaning={column.meaning}" if column.meaning else "")
            + (f", note={column.note}" if column.note else "")
            for column in self.columns
        )
        return (
            f"数据集：{self.display_name}\n"
            f"逻辑表名：{self.logical_table_name}\n"
            f"真实可查询表名：{self.physical_table_name}\n"
            f"数据粒度：{self.grain}\n"
            f"核心指标：{self.primary_metric}\n"
            f"核心指标说明：{self.primary_metric_note}\n"
            "关键口径：\n"
            f"{guidance}\n"
            "字段清单：\n"
            f"{columns}"
        )


def load_table_metadata(
    path: Path,
    *,
    physical_table_name: str,
) -> TableMetadata:
    raw = _read_yaml(path)
    primary_metric = raw.get("primary_metric", {}).get("name", "规模")
    primary_metric_note = raw.get("primary_metric", {}).get("note", "")
    columns = [
        TableColumn(
            name=str(column["name"]),
            type=str(column.get("type", "")),
            role=str(column.get("role", "")),
            meaning=str(column.get("meaning", "")),
            note=str(column.get("note", "")),
            examples=[str(example) for example in column.get("examples", [])],
        )
        for column in raw.get("columns", [])
        if str(column.get("name", "")).strip()
    ]
    return TableMetadata(
        logical_table_name=str(raw["table_name"]),
        physical_table_name=physical_table_name,
        display_name=str(raw.get("display_name", raw["table_name"])),
        grain=str(raw.get("grain", "")),
        primary_metric=str(primary_metric),
        primary_metric_note=str(primary_metric_note),
        query_guidance=list(raw.get("query_guidance", [])),
        columns=columns,
    )


def _read_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)
    if not isinstance(data, dict):
        raise ValueError(f"元数据文件格式无效：{path}")
    return data
