from app.agent import AgentResponse, DataAgent, RuleBasedSQLGenerator
from app.metadata import TableColumn, TableMetadata


def make_metadata() -> TableMetadata:
    return TableMetadata(
        logical_table_name="lpm_hjkhfx",
        physical_table_name="lpm_hjkhfx_202604",
        display_name="升档客户分析表",
        grain="按统计月份、地市等维度聚合的一行",
        primary_metric="规模",
        query_guidance=["客户数使用 SUM(规模)"],
        columns=[
            TableColumn(name="统计月份", type="integer", role="time_dimension"),
            TableColumn(name="地市", type="string", role="dimension"),
            TableColumn(name="是否同证单号客户", type="integer", role="flag"),
            TableColumn(name="规模", type="integer", role="metric"),
        ],
    )


def test_rule_based_generator_handles_top_city_question_without_api_key():
    generator = RuleBasedSQLGenerator()

    response = generator.generate("各地市客户数排名前3", make_metadata())

    assert isinstance(response, AgentResponse)
    assert "lpm_hjkhfx_202604" in response.sql
    assert "SUM(规模)" in response.sql
    assert "GROUP BY 地市" in response.sql
    assert "LIMIT 3" in response.sql
    assert "规则兜底" in response.explanation


def test_data_agent_uses_rule_based_generator_when_no_openai_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    agent = DataAgent(metadata=make_metadata())

    response = agent.answer("按月份看客户数")

    assert "统计月份" in response.sql
    assert "SUM(规模)" in response.sql
    assert response.explanation


def test_rule_based_generator_handles_numeric_flag_customer_count():
    generator = RuleBasedSQLGenerator()

    response = generator.generate("同证单号客户有多少", make_metadata())

    assert 'WHERE "是否同证单号客户" = 1' in response.sql
    assert "SUM(规模) AS 同证单号客户数" in response.sql
    assert "lpm_hjkhfx_202604" in response.sql


def test_data_agent_answers_deterministic_flag_question_before_llm_timeout(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "present")

    class TimeoutGenerator:
        def generate(self, question, metadata):
            raise TimeoutError("Request timed out.")

    agent = DataAgent(metadata=make_metadata(), generator=TimeoutGenerator())

    response = agent.answer("同证单号客户有多少")

    assert 'WHERE "是否同证单号客户" = 1' in response.sql
    assert "Request timed out" not in response.explanation
