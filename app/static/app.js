const root = document.querySelector("#app");

root.innerHTML = `
  <section class="shell">
    <header class="topbar">
      <div>
        <h1>升档客户分析问数智能体</h1>
        <p>固定读取当前 DuckDB 单表，返回 SQL、结果表格和解释。</p>
      </div>
      <span id="status" class="status">本地模式</span>
    </header>

    <section class="workspace">
      <aside class="side">
        <h2>数据集</h2>
        <div id="dataset" class="dataset">读取中...</div>
        <h2>示例问题</h2>
        <button class="example" data-question="按月份看客户数">按月份看客户数</button>
        <button class="example" data-question="各地市客户数排名前10">各地市客户数排名前10</button>
        <button class="example" data-question="T+1月各地市降档客户数排名前10">T+1月各地市降档客户数排名前10</button>
      </aside>

      <section class="main">
        <form id="chatForm" class="composer">
          <textarea id="question" placeholder="输入你的数据问题，例如：各地市客户数排名前10"></textarea>
          <button type="submit">发送</button>
        </form>

        <div id="answer" class="answer empty">等待提问</div>
      </section>
    </section>
  </section>
`;

async function loadMetadata() {
  const response = await fetch("/api/metadata");
  const data = await response.json();
  document.querySelector("#dataset").innerHTML = `
    <strong>${escapeHtml(data.display_name)}</strong>
    <dl>
      <dt>物理表</dt><dd>${escapeHtml(data.physical_table_name)}</dd>
      <dt>字段数</dt><dd>${data.columns.length}</dd>
      <dt>模式</dt><dd>${data.agent_mode === "llm" ? "大模型" : "规则兜底"}</dd>
      <dt>模型</dt><dd>${escapeHtml(data.model)}</dd>
    </dl>
  `;
  setStatus(data.agent_mode === "llm" ? "大模型模式" : "规则兜底模式");
}

document.querySelectorAll(".example").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelector("#question").value = button.dataset.question;
    document.querySelector("#chatForm").requestSubmit();
  });
});

document.querySelector("#chatForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = document.querySelector("#question").value.trim();
  if (!question) return;

  setStatus("查询中");
  renderLoading(question);
  try {
    await streamAnswer(question);
    setStatus("就绪");
  } catch (error) {
    renderError(question, error);
    setStatus("错误");
  }
});

function renderLoading(question) {
  document.querySelector("#answer").className = "answer";
  document.querySelector("#answer").innerHTML = `
    <div class="question">${escapeHtml(question)}</div>
    <section>
      <h2>工作流</h2>
      <ol id="workflow" class="workflow"></ol>
    </section>
    <div class="loading">正在执行问数流程...</div>
  `;
}

async function streamAnswer(question) {
  const response = await fetch("/api/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  if (!response.ok || !response.body) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.detail || "流式查询失败");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let finalPayload = null;

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() || "";
    for (const part of parts) {
      const event = parseSseEvent(part);
      if (!event) continue;
      if (event.name === "error") throw new Error(event.data.message || "查询失败");
      appendWorkflowEvent(event.data);
      if (event.data.stage === "final") {
        finalPayload = event.data.payload;
      }
    }
  }

  if (!finalPayload) throw new Error("流程没有返回最终结果");
  renderAnswer(question, finalPayload);
}

function parseSseEvent(chunk) {
  const lines = chunk.split("\n");
  const eventLine = lines.find((line) => line.startsWith("event:"));
  const dataLine = lines.find((line) => line.startsWith("data:"));
  if (!dataLine) return null;
  return {
    name: eventLine ? eventLine.slice(6).trim() : "message",
    data: JSON.parse(dataLine.slice(5).trim()),
  };
}

function appendWorkflowEvent(event) {
  const list = document.querySelector("#workflow");
  if (!list) return;
  const item = document.createElement("li");
  item.className = "workflowItem";
  item.innerHTML = `
    <div class="workflowStage">${escapeHtml(stageLabel(event.stage))}</div>
    <div class="workflowMessage">${escapeHtml(event.message || "")}</div>
    ${renderWorkflowPayload(event)}
  `;
  list.appendChild(item);
  item.scrollIntoView({ block: "nearest" });
}

function renderWorkflowPayload(event) {
  const payload = event.payload || {};
  if (event.stage === "metadata_retrieval") {
    return `<p class="workflowMeta">字段：${escapeHtml((payload.columns || []).join("、"))}</p>`;
  }
  if (event.stage === "classify_question") {
    return `<p class="workflowMeta">类型：${escapeHtml(payload.question_type || "")}</p>`;
  }
  if (event.stage.includes("generate_sql") || event.stage === "generate_sql") {
    return `<pre class="workflowSql"><code>${escapeHtml(payload.sql || "")}</code></pre>`;
  }
  if (event.stage.includes("execute") || event.stage === "execute_sql") {
    const count = Array.isArray(payload.rows) ? payload.rows.length : 0;
    return `<p class="workflowMeta">返回 ${count} 行</p>`;
  }
  return "";
}

function stageLabel(stage) {
  const labels = {
    metadata_retrieval: "元数据定位",
    classify_question: "问题分类",
    generate_sql: "生成 SQL",
    explain_plan: "EXPLAIN 校验",
    execute_sql: "执行 SQL",
    plan_analysis: "问题拆解",
    sub_query_generate_sql: "子查询生成 SQL",
    sub_query_explain_plan: "子查询 EXPLAIN",
    sub_query_execute: "子查询执行",
    summarize: "汇总分析",
    final: "完成",
  };
  return labels[stage] || stage;
}

function renderAnswer(question, data) {
  if (data.sub_query_results && data.sub_query_results.length > 0) {
    renderAnalysisAnswer(question, data);
    return;
  }
  const rows = data.rows
    .map((row) => `<tr>${row.map((cell) => `<td>${escapeHtml(String(cell ?? ""))}</td>`).join("")}</tr>`)
    .join("");
  const headers = data.columns.map((column) => `<th>${escapeHtml(column)}</th>`).join("");
  document.querySelector("#answer").innerHTML = `
    <div class="question">${escapeHtml(question)}</div>
    <section>
      <h2>问题类型</h2>
      <p>${escapeHtml(data.question_type || "simple_query")}</p>
    </section>
    <section>
      <h2>解释</h2>
      <p>${escapeHtml(data.explanation)}</p>
    </section>
    <section>
      <h2>生成 SQL</h2>
      <pre><code>${escapeHtml(data.sql)}</code></pre>
    </section>
    <section>
      <h2>结果表格</h2>
      <div class="tableWrap">
        <table>
          <thead><tr>${headers}</tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    </section>
  `;
}

function renderAnalysisAnswer(question, data) {
  const blocks = data.sub_query_results
    .map((item, index) => {
      const headers = item.columns.map((column) => `<th>${escapeHtml(column)}</th>`).join("");
      const rows = item.rows
        .map((row) => `<tr>${row.map((cell) => `<td>${escapeHtml(String(cell ?? ""))}</td>`).join("")}</tr>`)
        .join("");
      return `
        <section>
          <h2>${index + 1}. ${escapeHtml(item.sub_query)}</h2>
          <pre><code>${escapeHtml(item.sql)}</code></pre>
          <div class="tableWrap">
            <table>
              <thead><tr>${headers}</tr></thead>
              <tbody>${rows}</tbody>
            </table>
          </div>
        </section>
      `;
    })
    .join("");

  document.querySelector("#answer").innerHTML = `
    <div class="question">${escapeHtml(question)}</div>
    <section>
      <h2>问题类型</h2>
      <p>${escapeHtml(data.question_type)}</p>
    </section>
    <section>
      <h2>分析结论</h2>
      <p>${escapeHtml(data.explanation)}</p>
    </section>
    ${blocks}
  `;
}

function renderError(question, error) {
  document.querySelector("#answer").className = "answer error";
  document.querySelector("#answer").innerHTML = `
    <div class="question">${escapeHtml(question)}</div>
    <h2>查询失败</h2>
    <p>${escapeHtml(error.message)}</p>
  `;
}

function setStatus(text) {
  document.querySelector("#status").textContent = text;
}

function escapeHtml(value) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

loadMetadata().catch(() => setStatus("元数据错误"));
