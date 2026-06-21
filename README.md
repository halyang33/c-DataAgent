# c-data-agent

本项目是一个本地数据问答 Agent MVP。用户在网页里用中文提问，后端基于固定 DuckDB 单表生成 SQL，执行只读查询，并返回 SQL、结果表格和解释。

## 当前 MVP 范围

- 数据源固定为 `lpm_hjkhfx_202604.duckdb`
- 可查询表名固定为 `lpm_hjkhfx_202604`
- 元数据来自 `metadata/tables/lpm_hjkhfx.yaml`
- 客户数、用户数、人数、规模默认使用 `SUM(规模)`
- 未配置 `OPENAI_API_KEY` 时使用规则兜底生成 SQL
- 配置 `OPENAI_API_KEY` 后使用 OpenAI 生成更灵活的 DuckDB SQL
- 当前后端已按“元数据定位管线 -> 问题分类 -> 分层执行路径”组织，支持 simple_query 和 analysis/attribution 的多子查询框架
- 页面通过 `/api/chat/stream` 流式展示工作流阶段，方便观察元数据定位、分类、SQL 生成、EXPLAIN 校验、执行和汇总过程

## 启动

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

打开：

```text
http://127.0.0.1:8000
```

## 可选环境变量

推荐复制 `.env.example` 为 `.env`，然后只改 `.env`：

```bash
cp .env.example .env
```

`.env` 内容示例：

```text
OPENAI_API_KEY="你的 OpenAI API Key"
DATA_AGENT_MODEL="gpt-4.1-mini"
```

`.env` 已加入 `.gitignore`，不要把真实 Key 写进 README 或其它项目文档。

不设置 `OPENAI_API_KEY` 时，系统仍可回答内置常见问题，例如：

- 按月份看客户数
- 各地市客户数排名前10
- T+1月各地市降档客户数排名前10

## 测试

```bash
.venv/bin/python -m pytest
```

## 评测 Harness

运行本地样例评测集：

```bash
.venv/bin/python -m app.eval_harness.runner \
  --dataset eval_harness/sample_dataset.json \
  --output eval_harness/results.json
```

评测维度：

- 分类准确率：`question_type` 是否等于标注
- SQL 可执行率：生成 SQL 是否通过 DuckDB `EXPLAIN`
- 执行准确率 EX：仅 Tier 1，对比生成 SQL 与 gold SQL 的执行结果集
- 子查询合理率：仅 Tier 2/3，检查子查询数量、SQL 可执行和是否产出分析结论
- 流水线成功率：检查端到端是否产出对应字段

Bad Case 自动归因为：分类错误、SQL 语法错误、SQL 语义错误、召回缺失、子查询拆解不合理、超时、未知错误。

## 流式接口

```bash
curl -N -X POST http://127.0.0.1:8000/api/chat/stream \
  -H 'Content-Type: application/json' \
  -d '{"question":"同证单号客户有多少"}'
```
