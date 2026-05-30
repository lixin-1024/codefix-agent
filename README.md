# CodeFix Agent

基于 Agent Harness 的 GitHub Issue 自动修复 Coding Agent。

CodeFix Agent 是一个面向 Agent 应用开发实习岗位的个人项目。它参考 Claude Code、CoreCoder、learn-claude-code 一类 Coding Agent 的核心思想，但不复制任何开源实现代码，而是从工程角度实现一个轻量级、可运行、可演示、可扩展的代码仓库理解与自动修复智能体。

用户输入本地仓库路径和自然语言任务后，系统会扫描仓库、检索相关代码、生成修改计划、等待人工确认、在隔离 workspace 中修改代码、运行测试、自我调试，并输出最终 git diff、commit message 与 PR 描述草稿。

## 为什么做这个项目

很多 Agent demo 停留在“调用一次 LLM 生成代码”的层面，而真实 Coding Agent 更重要的是工程约束：工具权限、上下文检索、计划审批、隔离修改、测试反馈、日志回放和可审计 diff。CodeFix Agent 把这些能力拆成清晰模块，形成一个小而完整的 Agent Harness，适合面试中讲解架构设计与落地细节。

## 参考项目与致谢

本项目参考 Claude Code / CoreCoder / learn-claude-code 的设计思想：让模型通过受控工具理解仓库、编辑文件、运行测试并基于反馈迭代。但 CodeFix Agent 面向 GitHub Issue 自动修复场景重新设计了工作区隔离、安全策略、Human-in-the-loop 审批和文件日志，不直接复制任何项目代码。

## 核心功能

- 仓库结构扫描：识别 README、pyproject.toml、requirements.txt、tests 等关键文件。
- 上下文检索：关键词搜索、文件树扫描、关键文件片段读取。
- Agent 工作流：Planner → Executor → Verifier → Reporter，并支持测试失败后的 self-debug retry。
- Human-in-the-loop：先输出修改计划，用户 approve 后才允许写文件。
- 安全工具系统：list_dir、read_file、edit_file、write_file、grep_search、run_shell、run_tests、git_diff。
- Workspace 隔离：优先 git worktree，失败时复制仓库并初始化 baseline commit。
- 本地可跑：没有 `DASHSCOPE_API_KEY` / `OPENAI_API_KEY` 时自动使用 MockLLM，仍可完成示例修复。
- 双入口：FastAPI + Swagger，以及交互式 CLI。
- 可审计日志：state.json、tool_calls.jsonl、final.diff、final.patch、report.md。

## 系统架构

```mermaid
flowchart LR
  User["User / CLI / API"] --> Runner["CodeFixAgentRunner"]
  Runner --> Graph["LangGraph Workflow"]
  Graph --> LLM["LLMClient<br/>OpenAI-compatible / MockLLM"]
  Graph --> Tools["Tool System"]
  Tools --> FS["File Tools"]
  Tools --> Search["Search Tools"]
  Tools --> Shell["Shell Tools"]
  Tools --> Git["Git Tools"]
  Runner --> Store["TaskStore<br/>.codefix/tasks"]
  Runner --> Workspace["WorkspaceManager<br/>git worktree / copy fallback"]
  Workspace --> Repo["Isolated Workspace"]
  Tools --> Repo
```

## Agent 工作流

```mermaid
flowchart TD
  A["initialize"] --> B["repo_scan"]
  B --> C["context_retrieval"]
  C --> D["planning"]
  D --> E["human_approval"]
  E -->|approve| F["execution"]
  E -->|reject| I["reporter"]
  E -->|revise| D
  F --> G["verification"]
  G -->|success| I
  G -->|failure and retry_count < max_retries| H["self_debug"]
  H --> F
  G -->|failure and retry_count >= max_retries| I
```

## 工具系统说明

所有工具都接收 `ToolContext`，包含 workspace 路径、task_id、approval 状态和 task_dir。工具只允许访问 workspace 内路径，并将调用记录写入 `tool_calls.jsonl`。

| 工具 | 说明 |
| --- | --- |
| `list_dir(path)` | 列出目录，忽略 `.git`、`.venv`、`node_modules`、`__pycache__` 等目录 |
| `read_file(path, start_line, end_line)` | 读取文本文件，返回带行号内容，限制最大行数和文件大小 |
| `write_file(path, content)` | 写入文件，必须已审批，写入前备份 |
| `edit_file(path, old_text, new_text)` | 精确字符串替换，匹配不到或多处匹配会拒绝 |
| `grep_search(query, include_glob)` | 在 workspace 中搜索关键词，返回文件、行号和上下文 |
| `run_shell(command)` | 只允许安全白名单命令，危险命令拒绝 |
| `run_tests(test_command)` | 默认执行 `pytest`，保存测试日志 |
| `git_diff()` | 输出当前 workspace diff，并保存完整 diff |
| `generate_patch_file()` | 生成 `.patch` 文件 |

## 安全机制

- 路径访问必须经过 `resolve_workspace_path`，阻止 `../../.ssh/id_rsa` 等 path traversal。
- 默认拒绝读取 `.env`、`*.pem`、`*.key`、`id_rsa`、`credentials`、`token`、`secret` 等敏感路径。
- 二进制文件和超大文件默认拒绝读取。
- 写文件和编辑文件必须在 plan approval 后才能执行。
- Shell 命令采用白名单和黑名单双重策略。
- 默认允许：`pytest`、`python -m pytest`、`python`、`pip show`、`pip list`、`ls`、`cat`、`grep`、`find`、`git status`、`git diff`。
- 默认拒绝：`rm -rf`、`sudo`、`curl | sh`、`wget | sh`、`chmod -R`、`chown`、`mkfs`、`dd`、`shutdown`、`reboot`，以及访问 `.ssh`、`.env`、credentials、token、secret 的命令。
- diff 输出前会对常见 key、token、secret 片段做脱敏。

## Human-in-the-loop

CodeFix Agent 不会在规划阶段修改任何文件。CLI 和 API 都会先进入 `waiting_approval` 状态。用户可以：

- `approve`：进入 execution，允许文件修改和测试。
- `reject`：停止任务并生成报告。
- `revise`：带反馈回到 planning，重新生成计划。

## Workspace 隔离

Agent 不直接修改用户原始仓库。`WorkspaceManager` 会：

1. 校验 `repo_path` 存在。
2. 如果是独立 Git 仓库，优先使用 `git worktree add --detach` 创建隔离工作区。
3. 如果不是 Git 仓库或 worktree 失败，则复制仓库到 `.codefix/workspaces/{task_id}`。
4. copy fallback 会在隔离目录中初始化 Git baseline commit，保证后续可以生成 diff。
5. 任务结束后保留 workspace，用户可以手动检查，也可以执行 cleanup。

## 快速开始

本项目推荐使用 `uv` 建立 Python 3.11 虚拟环境。

```bash
uv venv --python 3.11
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
uv pip install -e .
```

macOS / Linux:

```bash
source .venv/bin/activate
uv pip install -e .
```

## 环境变量配置

复制 `.env.example` 为 `.env`。

```bash
cp .env.example .env
```

没有真实 API Key 时可以留空：

```env
DASHSCOPE_API_KEY=
QWEN_MODEL_NAME=qwen-max
QWEN_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
CODEFIX_HOME=.codefix
```

如果配置 DashScope / Qwen OpenAI-compatible API：

```env
DASHSCOPE_API_KEY=your_dashscope_key
QWEN_MODEL_NAME=qwen-max
QWEN_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
```

也兼容原来的 OpenAI-style 变量：`OPENAI_API_KEY`、`OPENAI_BASE_URL`、`MODEL_NAME`。当两组变量同时存在时，DashScope/Qwen 变量优先生效。

## CLI 使用示例

MockLLM dry-run demo：

```bash
python -m codefix_agent run --repo examples/buggy_fastapi_app --task "修复注册接口重复邮箱时没有返回 409 的问题" --test "pytest" --max-retries 2
```

自动审批演示：

```bash
python -m codefix_agent run --repo examples/buggy_fastapi_app --task "修复注册接口重复邮箱时没有返回 409 的问题" --test "pytest" --max-retries 2 -y
```

查看状态：

```bash
python -m codefix_agent status --task-id <task_id>
```

查看 diff：

```bash
python -m codefix_agent diff --task-id <task_id>
```

清理 workspace：

```bash
python -m codefix_agent cleanup --task-id <task_id>
```

## FastAPI 使用示例

启动服务：

```bash
uvicorn codefix_agent.main:app --reload --host 0.0.0.0 --port 8000
```

打开 Swagger：

```text
http://127.0.0.1:8000/docs
```

创建任务：

```bash
curl -X POST http://127.0.0.1:8000/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "repo_path": "examples/buggy_fastapi_app",
    "user_request": "修复注册接口重复邮箱时没有返回 409 的问题",
    "test_command": "pytest",
    "max_retries": 2
  }'
```

审批任务：

```bash
curl -X POST http://127.0.0.1:8000/api/tasks/<task_id>/approve \
  -H "Content-Type: application/json" \
  -d '{"action": "approve"}'
```

查看 diff：

```bash
curl http://127.0.0.1:8000/api/tasks/<task_id>/diff
```

## 示例 demo

`examples/buggy_fastapi_app` 是一个有意带 bug 的 FastAPI 小项目：

- `/register` 正常注册用户。
- 重复邮箱本应返回 HTTP 409。
- 当前路由没有捕获 domain 层的 `ValueError`，导致测试失败。

运行 CodeFix Agent 后，MockLLM 会生成固定计划，并在审批后修改 `app/main.py`，将重复邮箱错误转换为 `HTTPException(status_code=409)`。

## 项目目录结构

```text
codefix-agent/
  README.md
  pyproject.toml
  .env.example
  .gitignore
  docker-compose.yml
  Makefile
  codefix_agent/
    main.py
    cli.py
    config.py
    api/
    agent/
    llm/
    tools/
    workspace/
    storage/
    utils/
  tests/
  examples/
    buggy_fastapi_app/
```

## 技术亮点

- Agent Harness：将 LLM 与工具系统、状态机、审批、日志、测试反馈解耦。
- LangGraph 工作流：提供 Planner → Executor → Verifier → Reporter 的显式流程结构。
- 安全工具调用：路径隔离、敏感文件拦截、shell 命令策略、写操作审批。
- Git worktree / copy fallback：保证 Agent 修改发生在隔离工作区。
- MockLLM dry-run：没有 API Key 也能跑通端到端 demo。
- 可审计执行：记录 state、tool calls、测试日志、diff、patch、report。
- CLI + API 双入口：既适合本地演示，也适合扩展到 Web UI 或 GitHub Issue bot。

## 后续优化方向

- Chroma / FAISS 向量检索。
- tree-sitter 或 Python AST 解析函数和类结构。
- Web UI 展示计划、工具调用轨迹、最终 diff。
- SSE 流式返回执行过程。
- Langfuse / OpenTelemetry tracing。
- PostgreSQL / Redis 持久化。
- GitHub Issue API / PR API 集成。
- MCP 工具接入。
- 更强的多文件补丁规划和冲突恢复能力。

## 测试

```bash
pytest
```

当前测试覆盖：

- workspace 路径隔离。
- path traversal 防护。
- 敏感文件拒绝读取。
- `list_dir` 忽略噪音目录。
- `read_file` 行号读取。
- `edit_file` 单点替换成功。
- `edit_file` 多处匹配拒绝。
- `run_shell` 危险命令拒绝。
- `run_shell` 安全命令执行。
- `grep_search` 返回行号和上下文。
- `git_diff` 返回修改。
- `task_store` 保存和读取状态。

## 简历描述参考

基于 Agent Harness 的代码仓库理解与自动修复智能体  
个人项目 | Agent 应用开发 | Python / FastAPI / LangGraph / GitPython / pytest

- 面向 GitHub Issue 自动修复场景，参考 Claude Code 类 Coding Agent 的 Agent Harness 思想，构建支持仓库理解、任务规划、代码编辑、测试执行和 diff 生成的轻量级 Coding Agent。
- 设计 read_file、edit_file、grep_search、run_shell、run_tests、git_diff 等工具集合，使 Agent 能够在受控权限下读取仓库、定位问题、修改代码并验证结果。
- 基于 Planner → Executor → Verifier → Reporter 流程组织长任务执行，先生成修改计划并进行人工确认，再进入代码修改与测试闭环，降低 Agent 误改文件和危险命令执行风险。
- 引入 Git worktree / 临时目录隔离机制，将 Agent 生成的代码修改限制在独立工作区内，最终通过 diff 展示变更内容，用户确认后再合并。
- 记录每轮工具调用、shell 输出、测试结果、失败重试次数和最终 diff，为调试、回放和效果评估提供依据。
