"""AI 固定评测集、指标和报告测试。"""

import json
import shutil
import tempfile
from pathlib import Path
from uuid import uuid4

import pytest

from evals.dataset import load_question_scenarios, load_scoring_cases
from evals.metrics import (
    calculate_question_metrics,
    calculate_scoring_metrics,
    question_similarity,
)
from evals.models import QuestionAttempt, ScoreAttempt
from evals.runner import DEFAULT_QUESTION_DATASET, DEFAULT_SCORING_DATASET, run_evaluation


def test_fixed_datasets_are_valid_and_cover_multiple_roles() -> None:
    scoring_cases = load_scoring_cases(DEFAULT_SCORING_DATASET)
    scenarios = load_question_scenarios(DEFAULT_QUESTION_DATASET)

    assert len(scoring_cases) == 12
    assert len(scenarios) == 8
    assert len({case.role_code for case in scoring_cases}) >= 6
    assert all(case.standard_answer for case in scoring_cases)
    assert all(case.expected_score_min <= case.expected_score_max for case in scoring_cases)


def test_scoring_metrics_measure_bias_interval_and_consistency() -> None:
    case = load_scoring_cases(DEFAULT_SCORING_DATASET)[0]
    attempts = [
        ScoreAttempt(case.case_id, 1, 80),
        ScoreAttempt(case.case_id, 2, 90),
    ]

    summary, details = calculate_scoring_metrics([case], attempts)

    assert summary["case_interval_hit_rate"] == 1.0
    assert summary["attempt_interval_hit_rate"] == 0.5
    assert summary["mean_signed_bias"] == pytest.approx(-4.0)
    assert summary["mean_score_stddev"] == pytest.approx(5.0)
    assert details[0]["score_spread"] == 10


def test_question_duplicate_rate_uses_same_role_and_similarity_threshold() -> None:
    attempts = [
        QuestionAttempt("a", "python", "Python", "FastAPI 如何使用依赖注入管理数据库会话？"),
        QuestionAttempt("b", "python", "Python", "FastAPI 如何使用依赖注入管理数据库会话？"),
        QuestionAttempt("c", "java", "Java", "FastAPI 如何使用依赖注入管理数据库会话？"),
    ]

    summary, pairs = calculate_question_metrics(attempts, duplicate_threshold=0.82)

    assert question_similarity(attempts[0].question or "", attempts[1].question or "") == 1
    assert summary["duplicate_question_count"] == 1
    assert summary["question_duplicate_rate"] == pytest.approx(1 / 3, abs=0.0001)
    assert len(pairs) == 1


def _temporary_output_dir() -> Path:
    return Path(tempfile.gettempdir()) / f"interview_compass_eval_{uuid4().hex}"


def test_mock_evaluation_generates_json_and_html_reports() -> None:
    output_dir = _temporary_output_dir()
    try:
        report, paths = run_evaluation(
            mode="mock",
            output_dir=output_dir,
            runs=3,
            progress=False,
        )

        assert report["summary"]["scoring_case_count"] == 12
        assert report["summary"]["model_failure_rate"] == 0
        assert report["summary"]["question_duplicate_rate"] == 0.125
        assert report["quality_gate_passed"] is True
        assert all(path.exists() for path in paths.values())
        stored = json.loads(paths["latest_json"].read_text(encoding="utf-8"))
        assert stored["datasets"]["scoring"]["sha256"]
        assert "AI 质量评测" in paths["latest_html"].read_text(encoding="utf-8")
    finally:
        shutil.rmtree(output_dir, ignore_errors=True)


def test_model_failures_are_counted_without_leaking_exception_messages() -> None:
    class FailingBackend:
        metadata = {"backend": "failing-test"}

        @staticmethod
        def score(*_: object) -> int:
            raise TimeoutError("sensitive provider detail")

        @staticmethod
        def generate_question(*_: object) -> str:
            raise ConnectionError("sensitive provider detail")

    output_dir = _temporary_output_dir()
    try:
        report, _ = run_evaluation(
            mode="mock",
            output_dir=output_dir,
            runs=2,
            limit=1,
            backend=FailingBackend(),
            progress=False,
        )

        assert report["summary"]["model_call_count"] == 3
        assert report["summary"]["model_failure_rate"] == 1
        assert report["summary"]["model_failures_by_type"] == {
            "TimeoutError": 2,
            "ConnectionError": 1,
        }
        assert "sensitive provider detail" not in json.dumps(report, ensure_ascii=False)
    finally:
        shutil.rmtree(output_dir, ignore_errors=True)
