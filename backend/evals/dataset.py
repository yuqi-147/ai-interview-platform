"""JSONL 固定评测集读取与版本指纹。"""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from evals.models import QuestionScenario, ScoringCase

T = TypeVar("T")


def _load_jsonl(path: Path, factory: Callable[[dict], T]) -> list[T]:
    if not path.exists():
        raise FileNotFoundError(f"评测数据集不存在：{path}")
    rows: list[T] = []
    seen_ids: set[str] = set()
    for line_no, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            payload = json.loads(line)
            if not isinstance(payload, dict):
                raise ValueError("每行必须是 JSON 对象")
            row = factory(payload)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise ValueError(f"{path.name} 第 {line_no} 行无效：{exc}") from exc
        row_id = str(getattr(row, "case_id", getattr(row, "scenario_id", "")))
        if row_id in seen_ids:
            raise ValueError(f"{path.name} 存在重复 ID：{row_id}")
        seen_ids.add(row_id)
        rows.append(row)
    if not rows:
        raise ValueError(f"评测数据集为空：{path}")
    return rows


def load_scoring_cases(path: Path) -> list[ScoringCase]:
    return _load_jsonl(path, ScoringCase.from_dict)


def load_question_scenarios(path: Path) -> list[QuestionScenario]:
    return _load_jsonl(path, QuestionScenario.from_dict)


def dataset_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

