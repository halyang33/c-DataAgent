# 项目记忆：c-data-agent

## 1. 项目定位

本项目要做一个数据问答 Agent 的第一版 MVP。

第一版 MVP 的范围已经确定为：用户在网页聊天框中用中文提问，Agent 只基于当前固定数据表生成 SQL，后端执行 SQL，并返回：

- 生成的 SQL
- SQL 查询结果表格
- 必要的中文解释

第一版先不做 Excel 上传、多表管理、权限、登录、复杂可视化或生产部署。先验证“自然语言问题 -> SQL -> 查询结果 -> 解释”的闭环。

## 2. 当前目录资产

当前目录不是 Git 仓库。项目已经包含一个本地 Web MVP 应用，围绕固定 DuckDB 单表做问数。

主要文件：

- `lpm_hjkhfx_202604.duckdb`
  - DuckDB 数据库文件，约 44 MB。
  - 本地 Python 可通过 `duckdb` 包打开，已确认 `duckdb` Python 包版本为 `1.4.5`。
  - 本机没有 `duckdb` CLI，但不影响用 Python 后端读取。
- `metadata/tables/lpm_hjkhfx.yaml`
  - 当前主元数据文件。
  - 记录逻辑表名、业务口径、字段说明和示例值。
- `outputs/lpm_hjkhfx_metadata_draft.yaml`
  - 元数据草稿文件。
  - 当前内容与 `metadata/tables/lpm_hjkhfx.yaml` 基本一致。
- `work/`
  - 当前为空目录。
- `AGENTS.md`
  - 本文件，用于保存项目记忆和后续开发约定。
- `pyproject.toml`
  - Python 项目依赖和测试配置。
- `app/`
  - FastAPI 后端、问数 Agent、DuckDB 查询服务和静态前端。
- `tests/`
  - 覆盖元数据读取、SQL 安全校验、DuckDB 查询、Agent 兜底逻辑和 API。
- `README.md`
  - 本地启动、测试和 API Key 配置说明。
- `reference_project/`
  - 用户放入的网上相似问数项目，仅作为架构参考，不直接作为运行代码入口。
  - 其中 `app/agent/graph.py`、`app/agent/state.py`、`app/agent/nodes/` 和 `prompts/` 对当前项目的问数管线改造最有参考价值。

## 3. 数据表信息

业务展示名：升档客户分析表。

元数据中的逻辑表名是：

- `lpm_hjkhfx`

DuckDB 文件中的实际表名是：

- `lpm_hjkhfx_202604`

这个差异很重要。后续实现 SQL 生成和执行时，应优先使用 DuckDB 中真实存在的表名 `lpm_hjkhfx_202604`，或者在后端显式建立逻辑表名到真实表名的映射。不要让 Agent 直接生成一个不存在的 `lpm_hjkhfx` 表名。

已确认的 DuckDB 数据：

- 行数：`1,103,907`
- 实际列数：`49`
- `SUM(规模)` 总规模：`9,024,039`
- `统计月份` 范围：`202510` 到 `202604`
- 共有 7 个统计月份：`202510`、`202511`、`202512`、`202601`、`202602`、`202603`、`202604`
- 地市去重数：`21`

各月份 `SUM(规模)`：

| 统计月份 | 客户数 |
|---:|---:|
| 202510 | 1,211,543 |
| 202511 | 1,233,043 |
| 202512 | 1,283,406 |
| 202601 | 1,448,987 |
| 202602 | 996,301 |
| 202603 | 1,588,055 |
| 202604 | 1,262,704 |

规模最大的前 5 个地市：

| 地市 | SUM(规模) |
|---|---:|
| SZ | 1,459,157 |
| GZ | 1,401,798 |
| DG | 949,682 |
| FS | 611,433 |
| HZ | 467,099 |

## 4. 实际字段清单

DuckDB 表 `lpm_hjkhfx_202604` 的实际字段如下，共 49 列：

| 序号 | 字段名 | DuckDB 类型 | 角色 |
|---:|---|---|---|
| 1 | 统计月份 | BIGINT | 时间维度 |
| 2 | 地市 | VARCHAR | 维度 |
| 3 | 主套餐办理渠道类型 | VARCHAR | 维度 |
| 4 | 话费方案类型 | VARCHAR | 维度 |
| 5 | 是否融宽带 | BIGINT | 标志位 |
| 6 | 是否融终端 | BIGINT | 标志位 |
| 7 | 是否融流量 | BIGINT | 标志位 |
| 8 | 是否办理话费方案类型 | VARCHAR | 标志/分类字段 |
| 9 | 升档前套餐区间 | VARCHAR | 维度 |
| 10 | 升档后套餐区间 | VARCHAR | 维度 |
| 11 | T月是否生效升档后套餐 | BIGINT | 标志位 |
| 12 | 是否同证单号客户 | BIGINT | 标志位 |
| 13 | T-1月卡槽情况 | VARCHAR | 维度 |
| 14 | T月卡槽情况 | VARCHAR | 维度 |
| 15 | T+1月卡槽情况 | VARCHAR | 维度 |
| 16 | T+2月卡槽情况 | VARCHAR | 维度 |
| 17 | T+3月卡槽情况 | VARCHAR | 维度 |
| 18 | T+4月卡槽情况 | VARCHAR | 维度 |
| 19 | T+5月卡槽情况 | VARCHAR | 维度 |
| 20 | T+6月卡槽情况 | VARCHAR | 维度 |
| 21 | T-3~T-1月月均套包六项 | DOUBLE | 均值类指标 |
| 22 | T月套包六项 | DOUBLE | 均值类指标 |
| 23 | T+1月套包六项 | DOUBLE | 均值类指标 |
| 24 | T+2月套包六项 | DOUBLE | 均值类指标 |
| 25 | T+3月套包六项 | DOUBLE | 均值类指标 |
| 26 | T+4月套包六项 | DOUBLE | 均值类指标 |
| 27 | T+5月套包六项 | DOUBLE | 均值类指标 |
| 28 | T+6月套包六项 | DOUBLE | 均值类指标 |
| 29 | T+7月套包六项 | BIGINT | 均值类指标 |
| 30 | 是否持平 | BIGINT | 标志位 |
| 31 | 是否提升 | BIGINT | 标志位 |
| 32 | 是否下降 | BIGINT | 标志位 |
| 33 | T-3~T-1月月均DOU | DOUBLE | 均值类指标 |
| 34 | T月DOU | DOUBLE | 均值类指标 |
| 35 | T+1月DOU | DOUBLE | 均值类指标 |
| 36 | T+2月DOU | DOUBLE | 均值类指标 |
| 37 | T+3月DOU | DOUBLE | 均值类指标 |
| 38 | T+4月DOU | DOUBLE | 均值类指标 |
| 39 | T+5月DOU | DOUBLE | 均值类指标 |
| 40 | T+6月DOU | DOUBLE | 均值类指标 |
| 41 | T+7月DOU | DOUBLE | 均值类指标 |
| 42 | T+1月是否办理降档 | BIGINT | 标志位 |
| 43 | T+2月是否办理降档 | BIGINT | 标志位 |
| 44 | T+3月是否办理降档 | BIGINT | 标志位 |
| 45 | T+4月是否办理降档 | BIGINT | 标志位 |
| 46 | T+5月是否办理降档 | BIGINT | 标志位 |
| 47 | T+6月是否办理降档 | BIGINT | 标志位 |
| 48 | T+7月是否办理降档 | BIGINT | 标志位 |
| 49 | 规模 | BIGINT | 核心指标 |

注意：YAML 元数据里写了 `column_count: 50`，并且末尾有一个空字段名 `name: ""`。DuckDB 实际表只有 49 列，后续开发时不要把空字段名暴露给 Agent，也不要让 SQL 使用这个空字段。

## 5. 关键业务口径

核心指标是 `规模`。

`规模` 的含义：

- 当月累计客户数

默认聚合：

- 统计客户规模、客户数、用户数、人数时，必须使用 `SUM(规模)`。
- 不要使用 `COUNT(*)` 来回答客户数、用户数、规模、人数类问题。

标志位字段统计口径：

- 对 `是否融宽带`、`是否融终端`、`是否融流量`、`T月是否生效升档后套餐`、`是否同证单号客户`、`是否持平`、`是否提升`、`是否下降`、`T+N月是否办理降档` 等 0/1 字段，统计满足条件的客户数时，通常应筛选该字段等于 `1`，再 `SUM(规模)`。

降档客户数口径：

- 用户提到降档客户数时，应筛选对应月份的 `T+N月是否办理降档 = 1`，再 `SUM(规模)`。
- 如果用户没有明确 T+几月，需要让 Agent 选择合理字段并在解释中说明，或者提示用户补充月份。第一版 MVP 可以优先让 Agent 生成最合理查询并解释假设。

均值类指标口径：

- DOU 和套包六项字段疑似为人均/均值类指标。
- 跨维度汇总时，元数据提示可能需要按 `规模` 加权平均。
- 当前业务口径尚未确认，默认不要直接 `AVG(DOU字段)` 或 `AVG(套包六项字段)`。
- 如果必须回答均值类问题，建议优先生成类似 `SUM(指标 * 规模) / NULLIF(SUM(规模), 0)` 的加权均值，并在解释中说明这是按规模加权的临时口径。

## 6. 第一版 MVP 技术方案

当前已用 Python/FastAPI 实现一个本地 Web MVP，并开始按参考项目的问数 Agent 架构改造成模块化 pipeline：

- 后端：FastAPI
- 数据库：DuckDB，通过 Python `duckdb` 包连接 `lpm_hjkhfx_202604.duckdb`
- 元数据：读取 `metadata/tables/lpm_hjkhfx.yaml`
- 前端：一个静态网页聊天界面
- LLM：通过环境变量中的 OpenAI API Key 调用模型生成 SQL 和解释
- 兜底：当前 pipeline 先使用本地可测的召回、分类、SQL 生成和分析规划，避免简单问题被大模型超时拖垮。

当前核心流程：

1. 用户在网页输入中文问题。
2. 后端进入共享元数据定位管线：jieba 分词、关键词扩展、字段/指标/字段值召回、rerank、上下文合并。
3. 后端做问题分类：`simple_query`、`analysis`、`attribution`。
4. `simple_query` 路径生成单条 SQL，经 DuckDB `EXPLAIN` 校验通过后执行。
5. `analysis` / `attribution` 路径拆解为 2-5 个子查询，并行生成、EXPLAIN 校验和执行，再汇总解释。
6. 前端通过 `/api/chat/stream` 读取 SSE 流，实时展示问题类型、SQL、EXPLAIN、执行结果、子查询结果和解释。

当前代码结构：

- `pyproject.toml`
- `app/main.py`：FastAPI 应用、`/api/metadata`、`/api/chat`、静态页面服务。
- `app/main.py`：另提供 `/api/chat/stream`，以 Server-Sent Events 推送 workflow 事件，页面用它观察每个执行环节。
- `app/agent.py`：`DataAgent`、OpenAI SQL 生成器、规则兜底 SQL 生成器。
- `app/db.py`：DuckDB 只读查询服务。
- `app/metadata.py`：读取 YAML 元数据，过滤空字段名，生成 prompt context。
- `app/sql_guard.py`：只读 SQL 校验和默认 `LIMIT` 包装。
- `app/pipeline/state.py`：问数管线状态和返回结果数据结构。
- `app/pipeline/retrieval.py`：共享元数据定位管线，本地实现 jieba 分词、关键词扩展、三路召回、rerank、上下文合并。
- `app/pipeline/classifier.py`：三档问题分类。
- `app/pipeline/sql_builder.py`：本地 SQL 生成和复杂问题子查询规划。
- `app/pipeline/__init__.py`：`DataAgentPipeline` 编排 simple_query 与 analysis/attribution 路径。
- `app/static/index.html`、`app/static/app.js`、`app/static/styles.css`：网页聊天 UI。
- `app/eval_harness/`：本地评测 Harness，包含数据结构、runner、scorer 和 bad case analyzer。
- `eval_harness/sample_dataset.json`：当前本地样例评测集，正式扩充时按 600/400/200 三档用例补充。
- `tests/`

当前暂未直接引入参考项目的 LangGraph、Postgres 向量库、Oracle 数据仓库和外部 reranker，原因是这些依赖会显著加重当前本地 MVP。当前做法是保留相同节点边界，先用本地实现跑通行为，后续可以逐步替换为真正的 embedding/reranker/LLM filter。

## 10. 评测 Harness 约定

评测系统目标：端到端结果出错时，能定位是分类、召回、SQL 生成/校验、执行准确率、子查询拆解还是基础设施问题。

当前实现路径：

- `app/eval_harness/models.py`：`EvalCase`、`EvalCaseResult`。
- `app/eval_harness/runner.py`：脱离 FastAPI 直接驱动 `DataAgentPipeline`。
- `app/eval_harness/scorer.py`：五维评分。
- `app/eval_harness/analyzer.py`：Bad Case 自动归因。

五维评分：

- 分类准确率：预测 `question_type` 是否等于标注。
- SQL 可执行率：本地用 DuckDB `EXPLAIN` 判断；后续接 Oracle 时替换为 Oracle `EXPLAIN PLAN`。
- 执行准确率 EX：仅 Tier 1，对比 gold SQL 和预测 SQL 的执行结果集，不比较 SQL 文本。
- 子查询合理率：仅 Tier 2/3，检查子查询数量在 `[2,5]`、每条 SQL 可执行、产出 summary。
- 流水线成功率：Tier 1 要有 SQL 和执行结果；Tier 2/3 要有 sub_queries、sub_query_results 和 summary。

Bad Case 分类：

- `classification_error`
- `sql_syntax_error`
- `sql_semantic_error`
- `retrieval_missing`
- `bad_sub_query_plan`
- `timeout`
- `unknown`

运行样例评测：

```bash
.venv/bin/python -m app.eval_harness.runner \
  --dataset eval_harness/sample_dataset.json \
  --output eval_harness/results.json
```

## 7. SQL 安全约束

第一版必须把 Agent 生成 SQL 当作不可信输入处理。

后端执行前至少要校验：

- 只允许 `SELECT` 或 `WITH` 开头的只读查询。
- 禁止 `INSERT`、`UPDATE`、`DELETE`、`CREATE`、`DROP`、`ALTER`、`COPY`、`EXPORT`、`ATTACH`、`DETACH`、`INSTALL`、`LOAD`、`PRAGMA` 等写入、DDL、文件或扩展相关语句。
- 禁止多语句执行。
- 默认限制结果行数，例如如果 SQL 没有 `LIMIT`，后端应包一层查询或追加限制。
- DuckDB 连接应尽量使用只读模式打开数据库。

## 8. 开发注意事项

- 当前目录还不是 Git 仓库。用户如要求初始化 Git，先用 `git rev-parse --is-inside-work-tree` 检查，再决定是否 `git init`。
- 不要删除或改写现有 DuckDB 数据文件。
- 不要把 `.DS_Store` 当作项目资产。
- 生成 SQL 时应使用 DuckDB 的中文列名，并注意需要时用双引号引用列名，例如 `"T+1月是否办理降档"`。
- 由于真实表名和 YAML 逻辑表名不一致，Agent 提示词里应明确告知真实可查询表名是 `lpm_hjkhfx_202604`。
- 第一版先固定当前单表，不要提前做 Excel 上传和多数据源管理。
- 如果后续需要支持多个 Excel，再增加上传、入库、表注册、元数据生成和表选择机制。

## 9. 可用于快速验证的本地命令

检查 Python 和 DuckDB 包：

```bash
python3 --version
python3 -c "import duckdb; print(duckdb.__version__)"
```

检查 DuckDB 表名：

```bash
python3 -c "import duckdb; con=duckdb.connect('lpm_hjkhfx_202604.duckdb', read_only=True); print(con.execute('show tables').fetchall())"
```

检查行数：

```bash
python3 -c "import duckdb; con=duckdb.connect('lpm_hjkhfx_202604.duckdb', read_only=True); print(con.execute('select count(*) from lpm_hjkhfx_202604').fetchone()[0])"
```

检查字段：

```bash
python3 -c "import duckdb; con=duckdb.connect('lpm_hjkhfx_202604.duckdb', read_only=True); print(con.execute(\"pragma table_info('lpm_hjkhfx_202604')\").fetchall())"
```

启动 Web 服务：

```bash
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

运行测试：

```bash
.venv/bin/python -m pytest
```

验证问数接口：

```bash
curl -sS -X POST http://127.0.0.1:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"question":"按月份看客户数"}'
```
