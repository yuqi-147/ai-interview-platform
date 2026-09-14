# 面试罗盘 Interview Compass

面试罗盘是一个基于 **FastAPI + React + TypeScript + Vite** 的 AI 智能面试训练平台。后端以 LangGraph 编排出题、评分、复核、追问和报告等专业角色，并通过 Celery 承载可恢复的异步任务。

## 当前能力

- 注册、登录、JWT 鉴权与用户会话
- 6 类预置专业面试官：Python、Java、前端、测试、数据分析、产品经理
- AI 多轮面试：出题、单题评分、异常分复核、难度自适应、追问决策与最终报告
- 面试与报告异步化、SSE 实时任务状态、失败重试及刷新恢复
- 低分错题专项重练、原题溯源、练习幂等和掌握状态跟踪
- Qwen OpenAI 兼容调用、角色模型分流与模型故障 503 响应
- PDF、DOCX、TXT 与图片简历上传，支持本地/MinIO/阿里云 OSS 私有存储、离线 OCR 降级、后台解析、AI 结构化画像、优化建议、岗位推荐与定制出题
- 用户面试历史、报告回看、体验次数扣减与模型失败补偿
- React 前端：登录、岗位选择、简历挂载、面试房间、报告、历史工作台
- LangGraph 出题、评分、追问、报告子图，以及 Alembic 数据库迁移
- Docker/Nginx 前端部署配置
- 跨 FastAPI、Celery、LLM 与 Outbox 的请求 ID；JSON 结构化日志与敏感信息过滤
- Prometheus API/LLM/Celery/Outbox 指标、Grafana 预置看板和基础告警规则
- 可选 Sentry 异常追踪；未配置 DSN 时保持关闭
- GitHub Actions 后端 lint/测试/迁移、前端检查/构建与 Docker 构建门禁
- 固定 AI 质量评测集：评分区间偏差、一致性、出题重复率和模型失败率，支持 Mock/真实模型报告
- 简历分析采用用户主动触发，上传与文本解析本身不调用模型、不消耗模型额度

## 仓库结构

```text
backend/     FastAPI、Agent、数据库迁移、测试与开发脚本
frontend/    React + TypeScript + Vite 前端
deploy/      Docker Compose 本地依赖配置
docs/        架构与实施文档
```

## 本地开发

首次安装、启动顺序、Redis/Celery、演示模式和常见故障，请先看 [启动指南](启动指南.md)。

启动后端：

```powershell
Set-Location E:\workspace\ai-interview-platform\backend
..\.venv\Scripts\uvicorn.exe app.main:app --reload
```

启动前端：

```powershell
Set-Location E:\workspace\ai-interview-platform\frontend
npm install
npm run dev
```

打开 `http://127.0.0.1:5173`。Vite 会将 `/api` 自动代理到后端 `http://127.0.0.1:8000`。

## 模型分流配置

在 `backend/.env` 中配置角色模型；未填写的角色将回退到 `QWEN_MODEL`：

```dotenv
QWEN_QUESTION_MODEL=qwen3.7-flash-2026-07-15
QWEN_EVALUATION_MODEL=qwen3.7-plus
QWEN_REVIEW_MODEL=qwen3.7-plus
QWEN_REPORT_MODEL=qwen3.6-plus
```

修改 `.env` 后重启后端服务。扫描件使用本地 RapidOCR 识别，不进入每轮面试大模型主链路。

## 数据库迁移

对全新的空数据库执行：

```powershell
Set-Location E:\workspace\ai-interview-platform\backend
..\.venv\Scripts\alembic.exe upgrade head
```

当前旧版本地 SQLite 库可能由开发模式的 `create_all` 创建。不要对该库直接重复运行首个迁移；确认表结构一致并完成备份后，可用以下命令仅写入迁移版本标记：

```powershell
..\.venv\Scripts\alembic.exe stamp head
```

生产环境使用 PostgreSQL，并应只通过 Alembic 管理表结构，不应依赖 `create_all`。

## 质量检查

Windows 本地可在项目根目录执行统一脚本：

```powershell
.\scripts\quality-check.ps1
.\scripts\docker-validate.ps1
```

也可以分别执行：

```powershell
Set-Location E:\workspace\ai-interview-platform\backend
..\.venv\Scripts\ruff.exe check app tests
..\.venv\Scripts\pytest.exe

Set-Location E:\workspace\ai-interview-platform\frontend
npm run check
npm run lint
npm run build
```

## 本地可观测性

本机不需要 Docker。直接启动 FastAPI 后即可验证：

- JSON 结构化日志与 `X-Request-ID`
- API 指标：`http://127.0.0.1:8000/metrics`

Prometheus、Grafana、PostgreSQL、Redis、MinIO 和 Celery 的 Docker 编排用于后续服务器更新。
复制到具备 Docker 的服务器并启动开发或生产 Compose 后，可访问：

- Prometheus：`http://127.0.0.1:9090`
- Grafana：`http://127.0.0.1:3000`，本地默认账号密码均为 `admin`
- Celery Worker 指标：`http://127.0.0.1:9809/metrics`

Grafana 会自动加载 `Interview Compass Overview` 看板。日志默认输出 JSON，API 响应头
`X-Request-ID` 可用于串联 HTTP、异步任务和大模型调用。生产环境的 Prometheus 与 Grafana
仅绑定服务器回环地址，建议通过 SSH 隧道或内网访问。

## AI 质量评测

评测完全独立于业务数据库，本机没有 Docker 也可以运行。先执行不产生 Token 消耗的 Mock 评测：

```powershell
Set-Location E:\workspace\ai-interview-platform\backend
..\.venv\Scripts\python.exe -m evals.runner --mode mock --strict
```

确认流程后，可使用 `backend/.env` 中配置的通义千问执行少量真实案例：

```powershell
..\.venv\Scripts\python.exe -m evals.runner --mode real --limit 5 --runs 1
```

正式评测使用 `--runs 3` 计算同一回答多次评分的稳定性。JSON 和 HTML 报告生成在
`artifacts/evals/`；固定数据集及指标定义见 [backend/evals/README.md](backend/evals/README.md)。

## 后续方向

- 接入真实支付网关回调与退款补偿
- 增加 OpenTelemetry 分布式 Trace 与集中日志存储
- 建立模型评测集、Prompt 版本管理与线上质量看板
