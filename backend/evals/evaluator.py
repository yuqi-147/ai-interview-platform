"""真实与 Mock 评测执行器。"""

import hashlib
from typing import Protocol

from app.agent.interviewer_agents import InterviewAgentSuite
from app.core.config import get_settings
from evals.models import QuestionScenario, ScoringCase


class EvaluationBackend(Protocol):
    metadata: dict[str, str]

    def score(self, case: ScoringCase, run_index: int) -> int: ...

    def generate_question(self, scenario: QuestionScenario) -> str: ...


class MockEvaluationBackend:
    """不调用模型的确定性执行器，用于验证数据、指标和报告链路。"""

    metadata = {
        "backend": "mock",
        "evaluation_model": "deterministic-mock",
        "question_model": "deterministic-mock",
        "prompt_version": "eval-v1",
    }

    def score(self, case: ScoringCase, run_index: int) -> int:
        midpoint = (case.expected_score_min + case.expected_score_max) / 2
        digest = hashlib.sha256(f"{case.case_id}:{run_index}".encode()).digest()
        offset = (digest[0] % 5) - 2
        return max(0, min(100, round(midpoint + offset)))

    def generate_question(self, scenario: QuestionScenario) -> str:
        return scenario.mock_question


class RealEvaluationBackend:
    """直接复用项目 Agent；不会创建业务会话、扣权益或写数据库。"""

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.qwen_api_key:
            raise RuntimeError("真实评测需要在 backend/.env 配置 QWEN_API_KEY")
        self._suite = InterviewAgentSuite()
        self.metadata = {
            "backend": "qwen",
            "evaluation_model": settings.qwen_evaluation_model or settings.qwen_model,
            "question_model": settings.qwen_question_model or settings.qwen_model,
            "prompt_version": "eval-v1",
        }

    def score(self, case: ScoringCase, run_index: int) -> int:
        del run_index
        result = self._suite.evaluate_answer(
            question=case.question,
            rubric=case.rubric_text,
            answer=case.candidate_answer,
            interviewer_instruction=case.interviewer_instruction,
        )
        return result.score

    def generate_question(self, scenario: QuestionScenario) -> str:
        result = self._suite.generate_question(
            target_role=scenario.target_role,
            difficulty=scenario.difficulty,
            sequence_no=scenario.sequence_no,
            resume_context=scenario.resume_context,
            previous_answers=scenario.previous_answers,
            interviewer_instruction=(
                f"{scenario.interviewer_instruction}；本场景重点考察：{scenario.focus}"
            ),
        )
        return result.content

