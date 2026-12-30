"""Load and validate the two inputs of a bake-off: the prompts (JSONL) and the models (YAML)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator


class ConfigError(ValueError):
    """An input file is missing or invalid. The CLI turns it into exit code 2."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Rubric(_Strict):
    must_mention: list[str] = Field(default_factory=list)
    must_not_mention: list[str] = Field(default_factory=list)
    max_words: int | None = Field(default=None, ge=1)


class Prompt(_Strict):
    id: str = Field(pattern=r"^[A-Za-z0-9_.-]+$")
    category: str = Field(min_length=1)
    prompt: str = Field(min_length=1)
    rubric: Rubric = Field(default_factory=Rubric)


class Prices(_Strict):
    """USD per million tokens. For a self-hosted model, your estimated cost per million tokens."""

    input: float = Field(ge=0)
    output: float = Field(ge=0)


class ModelConfig(_Strict):
    id: str = Field(pattern=r"^[A-Za-z0-9_.-]+$")
    kind: Literal["api", "open_weight"]
    model: str = Field(min_length=1)
    base_url: str | None = None
    api_key_env: str = "OPENAI_API_KEY"
    prices_usd_per_mtok: Prices
    headers: dict[str, str] = Field(default_factory=dict)
    params: dict[str, Any] = Field(default_factory=dict)


class RunDefaults(_Strict):
    timeout_s: float = Field(default=30.0, gt=0)
    max_attempts: int = Field(default=4, ge=1, le=10)
    params: dict[str, Any] = Field(default_factory=lambda: {"temperature": 0})


class BakeoffConfig(_Strict):
    defaults: RunDefaults = Field(default_factory=RunDefaults)
    models: list[ModelConfig] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_ids(self) -> BakeoffConfig:
        ids = [m.id for m in self.models]
        if len(ids) != len(set(ids)):
            raise ValueError("model ids must be unique")
        return self


def load_prompts(path: Path) -> list[Prompt]:
    """One JSON object per line; blank lines are ignored; ids must be unique."""
    if not path.is_file():
        raise ConfigError(f"prompts file not found: {path}")
    prompts: list[Prompt] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            prompts.append(Prompt.model_validate(json.loads(line)))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ConfigError(f"{path}:{number}: invalid prompt: {exc}") from exc
    if not prompts:
        raise ConfigError(f"{path}: no prompts")
    ids = [p.id for p in prompts]
    if len(ids) != len(set(ids)):
        raise ConfigError(f"{path}: duplicate prompt ids")
    return prompts


def load_models(path: Path) -> BakeoffConfig:
    if not path.is_file():
        raise ConfigError(f"models file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return BakeoffConfig.model_validate(data)
    except (yaml.YAMLError, ValidationError) as exc:
        raise ConfigError(f"{path}: invalid models file: {exc}") from exc


def resolve_base_url(model: ModelConfig) -> str:
    """The model's ``base_url``, else ``FAKE_LLM_BASE_URL``, else ``OPENAI_BASE_URL``."""
    url = model.base_url or os.environ.get("FAKE_LLM_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
    if not url:
        raise ConfigError(
            f"model {model.id}: no base_url and neither FAKE_LLM_BASE_URL nor OPENAI_BASE_URL is set"
        )
    return url


def resolve_api_key(model: ModelConfig) -> str:
    """The key from ``api_key_env``; local servers (fake-llm, Ollama) accept any non-empty string."""
    return os.environ.get(model.api_key_env) or "not-needed"
