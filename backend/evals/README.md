# AI 质量评测

该模块是独立于业务数据库的离线评测工具。它直接复用面试 Agent，但不会创建面试、扣减权益或写入用户数据。

## 数据集

- `datasets/scoring_v1.jsonl`：题目、评分点、标准回答、被测回答和预期分数区间。
- `datasets/question_generation_v1.jsonl`：固定岗位、难度、上下文和考察重点，用于统计出题重复率。

标准答案用于人工审查和维护预期区间，不会发送给被测评分模型，避免答案泄漏。

## 运行

```powershell
Set-Location E:\workspace\ai-interview-platform\backend

# 不访问模型，验证完整评测程序
..\.venv\Scripts\python.exe -m evals.runner --mode mock --strict

# 低成本真实冒烟测试
..\.venv\Scripts\python.exe -m evals.runner --mode real --limit 5 --runs 1

# 正式评测：每个评分案例重复 3 次，用于计算一致性
..\.venv\Scripts\python.exe -m evals.runner --mode real --runs 3 --strict
```

真实模式需要 `backend/.env` 中存在 `QWEN_API_KEY`，会产生 Token 消耗。报告输出到项目根目录的
`artifacts/evals/latest.json` 和 `artifacts/evals/latest.html`，历史报告保存在 `history/`。

## 指标和默认门槛

| 指标 | 定义 | 默认门槛 |
|---|---|---|
| 评分区间命中率 | 每个案例多次评分均值落入人工区间的比例 | ≥ 75% |
| 平均绝对评分偏差 | 案例均分与预期区间中点的平均绝对差 | ≤ 12 分 |
| 评分一致性 | 同一回答多次评分的总体标准差均值 | ≤ 6 分 |
| 题目重复率 | 同岗位中与先前题目相似度超过阈值的题目比例 | ≤ 15% |
| 模型失败率 | 超时、连接失败、非法输出、空题目等失败调用占比 | ≤ 5% |

题目重复检测采用确定性的字符归一化、双字 Jaccard 与序列相似度，默认阈值为 `0.82`。它适合本地
回归和发现明显重复；需要识别深层语义改写时，可以在后续版本加入固定 Embedding 模型。

`--strict` 会在任一适用门槛失败时返回退出码 1，适合手动发布检查和 CI。只运行一次评分时，
一致性指标不可计算，对应门槛会显示为 `skipped`。
