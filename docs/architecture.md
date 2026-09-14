# 面试罗盘工程架构

## 目录映射

本项目参考 `enterprise_agentic_rag` 的仓库模板，但将 RAG 业务边界替换为面试领域：

| 参考模块 | 面试罗盘模块 | 职责 |
| --- | --- | --- |
| `backend/app/api` | `backend/app/api` | HTTP 路由、依赖和总路由 |
| `repositories` | `repositories` | 用户、权益、简历、面试数据访问 |
| `services` | `services` | 认证、简历、面试、评分、报告业务 |
| `agent` | `agent` | LangGraph 的生成、答题、报告图 |
| `llm` | `llm` | 通义千问与备用模型适配器 |
| `tasks/workers` | `tasks/workers` | 文件解析、面试生成、报告、补偿任务 |
| `rag` | 后续 `knowledge` | 可选岗位题库/RAG/GraphRAG，不阻塞核心面试闭环 |

## 后续 Agent 模块

```text
agent/
  state.py
  graphs/
    interview_generation.py
    answer_evaluation.py
    report_generation.py
  nodes/
    resume_analyst.py
    interview_planner.py
    question_generator.py
    answer_evaluator.py
    round_evaluator.py
    report_writer.py
```

首版先完成单 Agent 面试，之后按上述边界拆分多 Agent。
