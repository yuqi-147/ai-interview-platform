"""评测 JSON 与自包含 HTML 报告。"""

import html
import json
from pathlib import Path


def _display(value: object, *, percent: bool = False) -> str:
    if value is None:
        return "N/A"
    if percent and isinstance(value, int | float):
        return f"{value * 100:.2f}%"
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def _gate_rows(gates: list[dict]) -> str:
    rows = []
    for gate in gates:
        status = gate["status"]
        rows.append(
            "<tr>"
            f"<td>{html.escape(gate['name'])}</td>"
            f"<td>{html.escape(gate['metric'])}</td>"
            f"<td>{html.escape(gate['operator'])} {_display(gate['expected'])}</td>"
            f"<td>{_display(gate['actual'])}</td>"
            f"<td><span class='status {status}'>{status}</span></td>"
            "</tr>"
        )
    return "".join(rows)


def _case_rows(cases: list[dict]) -> str:
    rows = []
    for case in cases:
        status = "passed" if case["interval_hit"] else "failed"
        scores = ", ".join(str(score) for score in case["scores"]) or "无成功结果"
        rows.append(
            "<tr>"
            f"<td>{html.escape(case['case_id'])}</td>"
            f"<td>{html.escape(case['role_code'])}</td>"
            f"<td>{html.escape(case['difficulty'])}</td>"
            f"<td class='question'>{html.escape(case['question'])}</td>"
            f"<td>{case['expected_score_min']}–{case['expected_score_max']}</td>"
            f"<td>{html.escape(scores)}</td>"
            f"<td>{_display(case['mean_score'])}</td>"
            f"<td>{_display(case['signed_bias'])}</td>"
            f"<td>{_display(case['score_stddev'])}</td>"
            f"<td><span class='status {status}'>{status}</span></td>"
            "</tr>"
        )
    return "".join(rows)


def _duplicate_rows(pairs: list[dict]) -> str:
    if not pairs:
        return "<tr><td colspan='5'>没有发现超过阈值的重复问题</td></tr>"
    return "".join(
        "<tr>"
        f"<td>{html.escape(pair['role_code'])}</td>"
        f"<td>{html.escape(pair['first_scenario_id'])}</td>"
        f"<td>{html.escape(pair['second_scenario_id'])}</td>"
        f"<td>{pair['similarity']:.4f}</td>"
        f"<td class='question'>{html.escape(pair['first_question'] or '')}<br>↔<br>"
        f"{html.escape(pair['second_question'] or '')}</td>"
        "</tr>"
        for pair in pairs
    )


def render_html(report: dict) -> str:
    summary = report["summary"]
    overall = "passed" if report["quality_gate_passed"] else "failed"
    cards = [
        ("评分区间命中率", _display(summary["case_interval_hit_rate"], percent=True)),
        ("平均绝对偏差", _display(summary["mean_absolute_bias"])),
        ("平均评分标准差", _display(summary["mean_score_stddev"])),
        ("题目重复率", _display(summary["question_duplicate_rate"], percent=True)),
        ("模型失败率", _display(summary["model_failure_rate"], percent=True)),
        ("模型调用次数", _display(summary["model_call_count"])),
    ]
    card_html = "".join(
        f"<div class='card'><span>{html.escape(label)}</span><strong>{value}</strong></div>"
        for label, value in cards
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Interview Compass AI 质量评测</title>
  <style>
    body {{
      margin: 0; background: #f5f7fb; color: #172033;
      font: 14px/1.55 system-ui, sans-serif;
    }}
    main {{ max-width: 1440px; margin: auto; padding: 32px; }}
    h1 {{ margin-bottom: 4px; }} h2 {{ margin-top: 32px; }}
    .meta {{ color: #687287; }}
    .cards {{
      display: grid; grid-template-columns: repeat(auto-fit,minmax(180px,1fr));
      gap: 12px; margin: 24px 0;
    }}
    .card {{ background: white; border: 1px solid #e4e8f0; border-radius: 12px; padding: 16px; }}
    .card span {{ display: block; color: #687287; }} .card strong {{ font-size: 26px; }}
    .status {{ border-radius: 999px; padding: 3px 9px; font-weight: 700; }}
    .passed {{ background: #dff7e8; color: #126b37; }}
    .failed {{ background: #ffe4e4; color: #a51f1f; }}
    .skipped {{ background: #edf0f5; color: #586174; }}
    table {{
      width: 100%; border-collapse: collapse; background: white;
      border-radius: 12px; overflow: hidden;
    }}
    th, td {{
      border-bottom: 1px solid #e8ebf1; padding: 10px;
      text-align: left; vertical-align: top;
    }}
    th {{ background: #edf2fa; white-space: nowrap; }} .question {{ min-width: 260px; }}
    .overall {{ display: inline-block; margin-left: 8px; }}
  </style>
</head>
<body><main>
  <h1>Interview Compass AI 质量评测
    <span class="status {overall} overall">{overall}</span>
  </h1>
  <div class="meta">
    模式：{html.escape(report['mode'])}　生成时间：{html.escape(report['generated_at'])}
   　报告版本：{html.escape(report['report_version'])}
  </div>
  <div class="cards">{card_html}</div>
  <h2>质量门槛</h2>
  <table><thead><tr><th>门槛</th><th>指标</th><th>要求</th><th>实际</th><th>状态</th></tr></thead>
  <tbody>{_gate_rows(report['quality_gates'])}</tbody></table>
  <h2>评分案例</h2>
  <table><thead><tr><th>案例</th><th>岗位</th><th>难度</th><th>题目</th><th>预期</th><th>多次评分</th><th>均分</th><th>偏差</th><th>标准差</th><th>命中</th></tr></thead>
  <tbody>{_case_rows(report['scoring_cases'])}</tbody></table>
  <h2>疑似重复题目</h2>
  <table><thead><tr><th>岗位</th><th>场景 A</th><th>场景 B</th>
  <th>相似度</th><th>题目对</th></tr></thead>
  <tbody>{_duplicate_rows(report['duplicate_pairs'])}</tbody></table>
</main></body></html>"""


def write_reports(report: dict, output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    history_dir = output_dir / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    stamp = report["generated_at"].replace(":", "").replace("-", "").replace("+", "_")
    stamp = stamp.replace("T", "-").split(".")[0]
    json_text = json.dumps(report, ensure_ascii=False, indent=2)
    html_text = render_html(report)
    paths = {
        "latest_json": output_dir / "latest.json",
        "latest_html": output_dir / "latest.html",
        "history_json": history_dir / f"eval-{stamp}.json",
        "history_html": history_dir / f"eval-{stamp}.html",
    }
    paths["latest_json"].write_text(json_text, encoding="utf-8")
    paths["latest_html"].write_text(html_text, encoding="utf-8")
    paths["history_json"].write_text(json_text, encoding="utf-8")
    paths["history_html"].write_text(html_text, encoding="utf-8")
    return paths
