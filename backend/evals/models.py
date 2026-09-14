"""评测领域模型与数据校验。"""

from dataclasses import dataclass
from typing import Any


def _required_text(data: dict[str, Any], key: str) -> str:
    value = str(data.get(key, "")).strip()
    if not value:
        raise ValueError(f"{key} 不能为空")
    return value


@dataclass(frozen=True)
class ScoringCase:
    case_id: str
    role_code: str
    target_role: str
    difficulty: str
    question: str
    rubric: tuple[str, ...]
    standard_answer: str
    candidate_answer: str
    expected_score_min: int
    expected_score_max: int
    interviewer_instruction: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScoringCase":
        raw_rubric = data.get("rubric")
        if not isinstance(raw_rubric, list) or not raw_rubric:
            raise ValueError("rubric 必须是非空数组")
        score_min = int(data.get("expected_score_min", -1))
        score_max = int(data.get("expected_score_max", -1))
        if not 0 <= score_min <= score_max <= 100:
            raise ValueError("预期分数区间必须满足 0 <= min <= max <= 100")
        return cls(
            case_id=_required_text(data, "case_id"),
            role_code=_required_text(data, "role_code"),
            target_role=_required_text(data, "target_role"),
            difficulty=_required_text(data, "difficulty"),
            question=_required_text(data, "question"),
            rubric=tuple(_required_text({"item": item}, "item") for item in raw_rubric),
            standard_answer=_required_text(data, "standard_answer"),
            candidate_answer=_required_text(data, "candidate_answer"),
            expected_score_min=score_min,
            expected_score_max=score_max,
            interviewer_instruction=str(
                data.get("interviewer_instruction", "客观评分并依据评分点给出证据")
            ).strip(),
        )

    @property
    def rubric_text(self) -> str:
        return "；".join(self.rubric)


@dataclass(frozen=True)
class QuestionScenario:
    scenario_id: str
    role_code: str
    target_role: str
    difficulty: str
    sequence_no: int
    focus: str
    resume_context: str
    previous_answers: str
    interviewer_instruction: str
    mock_question: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "QuestionScenario":
        sequence_no = int(data.get("sequence_no", 1))
        if sequence_no < 1:
            raise ValueError("sequence_no 必须大于 0")
        return cls(
            scenario_id=_required_text(data, "scenario_id"),
            role_code=_required_text(data, "role_code"),
            target_role=_required_text(data, "target_role"),
            difficulty=_required_text(data, "difficulty"),
            sequence_no=sequence_no,
            focus=_required_text(data, "focus"),
            resume_context=str(data.get("resume_context", "")).strip(),
            previous_answers=str(data.get("previous_answers", "")).strip(),
            interviewer_instruction=_required_text(data, "interviewer_instruction"),
            mock_question=_required_text(data, "mock_question"),
        )


@dataclass(frozen=True)
class ScoreAttempt:
    case_id: str
    run_index: int
    score: int | None
    error_type: str | None = None


@dataclass(frozen=True)
class QuestionAttempt:
    scenario_id: str
    role_code: str
    target_role: str
    question: str | None
    error_type: str | None = None
