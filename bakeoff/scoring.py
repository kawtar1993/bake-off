"""Rubric scorer (provided): a cheap, transparent 1-5 quality score per answer, plus manual overrides.

This keyword rubric is deliberately simple, so you can explain every score. It is a *proxy*: it cannot
tell a correct answer from one that only mentions the right words. Module 5 replaces it with proper
evaluation (reference answers, LLM-as-judge, human review). Override any score with a manual scores file.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

from bakeoff.config import ConfigError, Rubric


def score_answer(answer: str, rubric: Rubric) -> int:
    """1-5: coverage of ``must_mention`` (case-insensitive), minus 1 per forbidden term, minus 1 if too long.

    ``base = 1 + floor(4 * hits / len(must_mention) + 0.5)`` (5 when the list is empty), clamped to [1, 5].
    """
    text = answer.casefold()
    if rubric.must_mention:
        hits = sum(1 for term in rubric.must_mention if term.casefold() in text)
        score = 1 + math.floor(4 * hits / len(rubric.must_mention) + 0.5)
    else:
        score = 5
    score -= sum(1 for term in rubric.must_not_mention if term.casefold() in text)
    if rubric.max_words is not None and len(answer.split()) > rubric.max_words:
        score -= 1
    return max(1, min(5, score))


def load_manual_scores(path: Path) -> dict[tuple[str, str], int]:
    """CSV with header ``prompt_id,model_id,quality_score``; scores are integers 1-5."""
    if not path.is_file():
        raise ConfigError(f"scores file not found: {path}")
    scores: dict[tuple[str, str], int] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or not {"prompt_id", "model_id", "quality_score"} <= set(
            reader.fieldnames
        ):
            raise ConfigError(f"{path}: header must be prompt_id,model_id,quality_score")
        for number, row in enumerate(reader, start=2):
            try:
                value = int(row["quality_score"])
            except ValueError as exc:
                raise ConfigError(f"{path}:{number}: quality_score must be an integer") from exc
            if not 1 <= value <= 5:
                raise ConfigError(f"{path}:{number}: quality_score must be between 1 and 5")
            scores[(row["prompt_id"], row["model_id"])] = value
    return scores
