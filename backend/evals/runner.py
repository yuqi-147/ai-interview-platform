"""AI 质量评测 CLI。

示例：python -m evals.runner --mode mock
      python -m evals.runner --mode real --limit 5 --runs 1
"""

import argparse
from datetime import UTC, datetime
from pathlib import Path

from evals.dataset import (
    dataset_sha256,
    load_question_scenarios,
    load_scoring_cases,
)
from evals.evaluator import EvaluationBackend, MockEvaluationBackend, RealEvaluationBackend
from evals.metrics import (
    QualityThresholds,
    calculate_failure_metrics,
    calculate_question_metrics,
    calculate_scoring_metrics,
    evaluate_quality_gates,
    thresholds_dict,
)
from evals.models import QuestionAttempt, ScoreAttempt
from evals.report import write_reports

EVAL_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = EVAL_DIR.parents[1]
DEFAULT_SCORING_DATASET = EVAL_DIR / "datasets" / "scoring_v1.jsonl"
DEFAULT_QUESTION_DATASET = EVAL_DIR / "datasets" / "question_generation_v1.jsonl"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "artifacts" / "evals"


def _portable_dataset_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.name


def run_evaluation(
    *,
    mode: str,
    scoring_dataset: Path = DEFAULT_SCORING_DATASET,
    question_dataset: Path = DEFAULT_QUESTION_DATASET,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    runs: int = 3,
    limit: int | None = None,
    duplicate_threshold: float = 0.82,
    backend: EvaluationBackend | None = None,
    thresholds: QualityThresholds | None = None,
    progress: bool = True,
) -> tuple[dict, dict[str, Path]]:
    if mode not in {"mock", "real"}:
        raise ValueError("mode 必须是 mock 或 real")
    if runs < 1:
        raise ValueError("runs 必须大于 0")
    if limit is not None and limit < 1:
        raise ValueError("limit 必须大于 0")
    if not 0 <= duplicate_threshold <= 1:
        raise ValueError("duplicate_threshold 必须在 0 到 1 之间")

    scoring_cases = load_scoring_cases(scoring_dataset)
    question_scenarios = load_question_scenarios(question_dataset)
    if limit is not None:
        scoring_cases = scoring_cases[:limit]
        question_scenarios = question_scenarios[:limit]

    selected_backend = backend or (
        MockEvaluationBackend() if mode == "mock" else RealEvaluationBackend()
    )
    scoring_attempts: list[ScoreAttempt] = []
    for case_index, case in enumerate(scoring_cases, start=1):
        if progress:
            print(f"[score {case_index}/{len(scoring_cases)}] {case.case_id}")
        for run_index in range(1, runs + 1):
            try:
                score = selected_backend.score(case, run_index)
                if not 0 <= score <= 100:
                    raise ValueError("模型分数超出 0 到 100")
                scoring_attempts.append(ScoreAttempt(case.case_id, run_index, score))
            except Exception as exc:  # noqa: BLE001 - 评测必须统计所有模型失败
                scoring_attempts.append(
                    ScoreAttempt(case.case_id, run_index, None, type(exc).__name__)
                )

    question_attempts: list[QuestionAttempt] = []
    for index, scenario in enumerate(question_scenarios, start=1):
        if progress:
            print(f"[question {index}/{len(question_scenarios)}] {scenario.scenario_id}")
        try:
            question = selected_backend.generate_question(scenario).strip()
            if not question:
                raise ValueError("模型返回空题目")
            question_attempts.append(
                QuestionAttempt(
                    scenario.scenario_id,
                    scenario.role_code,
                    scenario.target_role,
                    question,
                )
            )
        except Exception as exc:  # noqa: BLE001 - 评测必须统计所有模型失败
            question_attempts.append(
                QuestionAttempt(
                    scenario.scenario_id,
                    scenario.role_code,
                    scenario.target_role,
                    None,
                    type(exc).__name__,
                )
            )

    scoring_summary, scoring_details = calculate_scoring_metrics(
        scoring_cases, scoring_attempts
    )
    question_summary, duplicate_pairs = calculate_question_metrics(
        question_attempts, duplicate_threshold
    )
    failure_summary = calculate_failure_metrics(scoring_attempts, question_attempts)
    summary = {**scoring_summary, **question_summary, **failure_summary}
    selected_thresholds = thresholds or QualityThresholds()
    gates = evaluate_quality_gates(summary, selected_thresholds)
    report = {
        "report_version": "1.0",
        "generated_at": datetime.now(UTC).isoformat(),
        "mode": mode,
        "runs_per_scoring_case": runs,
        "backend": selected_backend.metadata,
        "datasets": {
            "scoring": {
                "path": _portable_dataset_path(scoring_dataset),
                "sha256": dataset_sha256(scoring_dataset),
            },
            "question_generation": {
                "path": _portable_dataset_path(question_dataset),
                "sha256": dataset_sha256(question_dataset),
            },
        },
        "thresholds": thresholds_dict(selected_thresholds),
        "summary": summary,
        "quality_gates": gates,
        "quality_gate_passed": all(gate["status"] != "failed" for gate in gates),
        "scoring_cases": scoring_details,
        "generated_questions": [
            {
                "scenario_id": item.scenario_id,
                "role_code": item.role_code,
                "target_role": item.target_role,
                "question": item.question,
                "error_type": item.error_type,
            }
            for item in question_attempts
        ],
        "duplicate_pairs": duplicate_pairs,
    }
    paths = write_reports(report, output_dir)
    return report, paths


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Interview Compass offline AI evaluation")
    parser.add_argument("--mode", choices=("mock", "real"), default="mock")
    parser.add_argument("--scoring-dataset", type=Path, default=DEFAULT_SCORING_DATASET)
    parser.add_argument("--question-dataset", type=Path, default=DEFAULT_QUESTION_DATASET)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--duplicate-threshold", type=float, default=0.82)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="return a non-zero exit code when a quality gate fails",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    report, paths = run_evaluation(
        mode=args.mode,
        scoring_dataset=args.scoring_dataset,
        question_dataset=args.question_dataset,
        output_dir=args.output_dir,
        runs=args.runs,
        limit=args.limit,
        duplicate_threshold=args.duplicate_threshold,
    )
    summary = report["summary"]
    print("\nAI evaluation completed")
    print(f"score interval hit rate: {summary['case_interval_hit_rate'] * 100:.2f}%")
    print(f"mean absolute score bias: {summary['mean_absolute_bias']}")
    print(f"mean score standard deviation: {summary['mean_score_stddev']}")
    print(f"question duplicate rate: {summary['question_duplicate_rate'] * 100:.2f}%")
    print(f"model failure rate: {summary['model_failure_rate'] * 100:.2f}%")
    print(f"JSON report: {paths['latest_json']}")
    print(f"HTML report: {paths['latest_html']}")
    if args.strict and not report["quality_gate_passed"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
