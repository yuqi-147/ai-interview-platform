"""AI 评分、稳定性、出题重复和模型失败指标。"""

import re
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from statistics import fmean, pstdev

from evals.models import QuestionAttempt, ScoreAttempt, ScoringCase


@dataclass(frozen=True)
class QualityThresholds:
    min_interval_hit_rate: float = 0.75
    max_mean_absolute_bias: float = 12.0
    max_consistency_stddev: float = 6.0
    max_question_duplicate_rate: float = 0.15
    max_model_failure_rate: float = 0.05


def _rounded(value: float | None, digits: int = 4) -> float | None:
    return None if value is None else round(value, digits)


def _rate(numerator: int, denominator: int) -> float:
    return 0.0 if denominator == 0 else numerator / denominator


def calculate_scoring_metrics(
    cases: list[ScoringCase], attempts: list[ScoreAttempt]
) -> tuple[dict, list[dict]]:
    attempts_by_case: dict[str, list[ScoreAttempt]] = {}
    for attempt in attempts:
        attempts_by_case.setdefault(attempt.case_id, []).append(attempt)

    details: list[dict] = []
    signed_biases: list[float] = []
    absolute_biases: list[float] = []
    outside_errors: list[float] = []
    deviations: list[float] = []
    spreads: list[float] = []
    case_hits = 0
    attempt_hits = 0
    successful_attempts = 0

    for case in cases:
        case_attempts = attempts_by_case.get(case.case_id, [])
        scores = [item.score for item in case_attempts if item.score is not None]
        mean_score = fmean(scores) if scores else None
        midpoint = (case.expected_score_min + case.expected_score_max) / 2
        interval_hit = bool(
            mean_score is not None
            and case.expected_score_min <= mean_score <= case.expected_score_max
        )
        case_hits += int(interval_hit)
        successful_attempts += len(scores)
        attempt_hits += sum(
            case.expected_score_min <= score <= case.expected_score_max for score in scores
        )

        signed_bias = None if mean_score is None else mean_score - midpoint
        absolute_bias = None if signed_bias is None else abs(signed_bias)
        if mean_score is None:
            outside_error = None
        elif mean_score < case.expected_score_min:
            outside_error = case.expected_score_min - mean_score
        elif mean_score > case.expected_score_max:
            outside_error = mean_score - case.expected_score_max
        else:
            outside_error = 0.0
        deviation = pstdev(scores) if len(scores) >= 2 else None
        spread = max(scores) - min(scores) if len(scores) >= 2 else None

        if signed_bias is not None:
            signed_biases.append(signed_bias)
            absolute_biases.append(absolute_bias or 0.0)
            outside_errors.append(outside_error or 0.0)
        if deviation is not None:
            deviations.append(deviation)
        if spread is not None:
            spreads.append(float(spread))

        details.append(
            {
                "case_id": case.case_id,
                "role_code": case.role_code,
                "difficulty": case.difficulty,
                "question": case.question,
                "expected_score_min": case.expected_score_min,
                "expected_score_max": case.expected_score_max,
                "scores": scores,
                "mean_score": _rounded(mean_score),
                "signed_bias": _rounded(signed_bias),
                "absolute_bias": _rounded(absolute_bias),
                "outside_interval_error": _rounded(outside_error),
                "interval_hit": interval_hit,
                "score_stddev": _rounded(deviation),
                "score_spread": _rounded(spread),
                "failure_count": sum(item.score is None for item in case_attempts),
            }
        )

    metrics = {
        "scoring_case_count": len(cases),
        "scoring_attempt_count": len(attempts),
        "scoring_success_count": successful_attempts,
        "case_interval_hit_rate": _rounded(_rate(case_hits, len(cases))),
        "attempt_interval_hit_rate": _rounded(_rate(attempt_hits, len(attempts))),
        "mean_signed_bias": _rounded(fmean(signed_biases) if signed_biases else None),
        "mean_absolute_bias": _rounded(fmean(absolute_biases) if absolute_biases else None),
        "mean_outside_interval_error": _rounded(
            fmean(outside_errors) if outside_errors else None
        ),
        "consistency_case_count": len(deviations),
        "mean_score_stddev": _rounded(fmean(deviations) if deviations else None),
        "max_score_spread": _rounded(max(spreads) if spreads else None),
    }
    return metrics, details


def _normalize_question(value: str) -> str:
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", value.lower())


def _bigrams(value: str) -> set[str]:
    if len(value) < 2:
        return {value} if value else set()
    return {value[index : index + 2] for index in range(len(value) - 1)}


def question_similarity(left: str, right: str) -> float:
    normalized_left = _normalize_question(left)
    normalized_right = _normalize_question(right)
    if not normalized_left or not normalized_right:
        return 0.0
    sequence_ratio = SequenceMatcher(None, normalized_left, normalized_right).ratio()
    left_bigrams = _bigrams(normalized_left)
    right_bigrams = _bigrams(normalized_right)
    union = left_bigrams | right_bigrams
    jaccard = len(left_bigrams & right_bigrams) / len(union) if union else 0.0
    return round(max(sequence_ratio, jaccard), 4)


def calculate_question_metrics(
    attempts: list[QuestionAttempt], duplicate_threshold: float
) -> tuple[dict, list[dict]]:
    successful = [item for item in attempts if item.question]
    duplicate_pairs: list[dict] = []
    duplicate_scenarios: set[str] = set()
    for index, current in enumerate(successful):
        for previous in successful[:index]:
            if previous.role_code != current.role_code:
                continue
            similarity = question_similarity(previous.question or "", current.question or "")
            if similarity >= duplicate_threshold:
                duplicate_scenarios.add(current.scenario_id)
                duplicate_pairs.append(
                    {
                        "first_scenario_id": previous.scenario_id,
                        "second_scenario_id": current.scenario_id,
                        "role_code": current.role_code,
                        "similarity": similarity,
                        "first_question": previous.question,
                        "second_question": current.question,
                    }
                )
    metrics = {
        "question_attempt_count": len(attempts),
        "generated_question_count": len(successful),
        "duplicate_question_count": len(duplicate_scenarios),
        "question_duplicate_rate": _rounded(
            _rate(len(duplicate_scenarios), len(successful))
        ),
        "duplicate_threshold": duplicate_threshold,
    }
    return metrics, duplicate_pairs


def calculate_failure_metrics(
    scoring_attempts: list[ScoreAttempt], question_attempts: list[QuestionAttempt]
) -> dict:
    total = len(scoring_attempts) + len(question_attempts)
    failed = sum(item.error_type is not None for item in scoring_attempts) + sum(
        item.error_type is not None for item in question_attempts
    )
    by_type: dict[str, int] = {}
    for item in [*scoring_attempts, *question_attempts]:
        if item.error_type:
            by_type[item.error_type] = by_type.get(item.error_type, 0) + 1
    return {
        "model_call_count": total,
        "model_failure_count": failed,
        "model_failure_rate": _rounded(_rate(failed, total)),
        "model_failures_by_type": by_type,
    }


def evaluate_quality_gates(summary: dict, thresholds: QualityThresholds) -> list[dict]:
    definitions = [
        (
            "score_interval_hit_rate",
            "case_interval_hit_rate",
            ">=",
            thresholds.min_interval_hit_rate,
        ),
        ("score_absolute_bias", "mean_absolute_bias", "<=", thresholds.max_mean_absolute_bias),
        ("score_consistency", "mean_score_stddev", "<=", thresholds.max_consistency_stddev),
        (
            "question_duplicate_rate",
            "question_duplicate_rate",
            "<=",
            thresholds.max_question_duplicate_rate,
        ),
        ("model_failure_rate", "model_failure_rate", "<=", thresholds.max_model_failure_rate),
    ]
    gates: list[dict] = []
    for name, metric, operator, expected in definitions:
        actual = summary.get(metric)
        if actual is None:
            status = "skipped"
        elif operator == ">=":
            status = "passed" if actual >= expected else "failed"
        else:
            status = "passed" if actual <= expected else "failed"
        gates.append(
            {
                "name": name,
                "metric": metric,
                "operator": operator,
                "expected": expected,
                "actual": actual,
                "status": status,
            }
        )
    return gates


def thresholds_dict(thresholds: QualityThresholds) -> dict:
    return asdict(thresholds)
