from pathlib import Path

from app.metadata import load_table_metadata


def test_load_table_metadata_filters_empty_columns_and_maps_real_table_name():
    metadata = load_table_metadata(
        Path("metadata/tables/lpm_hjkhfx.yaml"),
        physical_table_name="lpm_hjkhfx_202604",
    )

    assert metadata.logical_table_name == "lpm_hjkhfx"
    assert metadata.physical_table_name == "lpm_hjkhfx_202604"
    assert metadata.display_name == "升档客户分析表"
    assert metadata.primary_metric == "规模"
    assert len(metadata.columns) == 49
    assert all(column.name for column in metadata.columns)
    assert metadata.column_names[0] == "统计月份"
    assert metadata.column_names[-1] == "规模"
    channel = next(column for column in metadata.columns if column.name == "主套餐办理渠道类型")
    assert "电子渠道" in channel.examples
    card_slot = next(column for column in metadata.columns if column.name == "T月卡槽情况")
    assert "异网主卡" in card_slot.examples


def test_prompt_context_contains_business_rules_and_real_table_name():
    metadata = load_table_metadata(
        Path("metadata/tables/lpm_hjkhfx.yaml"),
        physical_table_name="lpm_hjkhfx_202604",
    )

    context = metadata.to_prompt_context()

    assert "真实可查询表名：lpm_hjkhfx_202604" in context
    assert "逻辑表名：lpm_hjkhfx" in context
    assert "统计客户规模、客户数、用户数时必须使用 SUM(规模)" in context
    assert "name: \"\"" not in context
