"""Write the three artefacts: results.csv, results.json and report.md.

TODO: implement the four functions. The formats are defined in subject.md and evidence_schema.json.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Sequence
from pathlib import Path

from bakeoff.config import BakeoffConfig
from bakeoff.metrics import Aggregate, ResultRow

SCHEMA_VERSION = "1.0"
CSV_COLUMNS = [
    "prompt_id",
    "category",
    "model_id",
    "status",
    "latency_ms",
    "input_tokens",
    "output_tokens",
    "cost_usd",
    "quality_score",
    "attempts",
]
ANSWER_CHARS = 2000


def write_csv(path: Path, rows: Sequence[ResultRow]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(CSV_COLUMNS)
        for row in rows:
            writer.writerow([
                row.prompt_id,
                row.category,
                row.model_id,
                row.status,
                row.latency_ms,
                row.input_tokens,
                row.output_tokens,
                row.cost_usd,
                row.quality_score,
                row.attempts
            ])


def build_json(
    rows: Sequence[ResultRow], aggregates: Sequence[Aggregate], config: BakeoffConfig, prompts_file: str
) -> dict[str, object]:
    models = config.models
    models_list = []
    results_list = []
    for model in models:
        prices = model.prices_usd_per_mtok
        models_list.append({
            "id": model.id,
            "kind": model.kind,
            "model": model.model,
            "prices_usd_per_mtok": {
                "input": prices.input,
                "output": prices.output
            }
        })
    for row in rows:
        results_list.append({
            "prompt_id": row.prompt_id,
            "category": row.category,
            "model_id": row.model_id,
            "status": row.status,
            "latency_ms": row.latency_ms,
            "input_tokes": row.input_tokens,
            "output_tokens": row.output_tokens,
            "cost_usd": row.cost_usd,
            "quality_score": row.quality_score,
            "attempts": row.attempts,
            "answer": row.answer[:ANSWER_CHARS],
            "error": row.error
        })
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now().astimezone().isoformat(),
        "prompts_file": prompts_file,
        "n_prompts": len({row.prompt_id for row in rows}),
        "models": models_list,
        "results": results_list,
        "aggregates": [asdict(agg) for agg in aggregates]
    }


def write_json(path: Path, document: dict[str, object]) -> None:
    with path.open("w", encoding="utf-8") as file:
        json.dump(
            document,
            file,
            indent=4,
            ensure_ascii=False
        )


def write_markdown(
    path: Path, rows: Sequence[ResultRow], aggregates: Sequence[Aggregate], config: BakeoffConfig
) -> None:
    """Write the model bake-off report in Markdown."""

    lines = []

    # Title
    lines.append("# Model bake-off report")
    lines.append("")

    # Setup
    lines.append("## Setup")
    lines.append("")

    lines.append("### Models")
    for model in config.models:
        lines.append(f"- {model.id}")

    lines.append("")
    lines.append("### Prices")
    # Add model prices here
    for model in config.models:
        lines.append(f"- {model.id}: input = ${model.prices_usd_per_mtok.input}/1M tokens, output = ${model.prices_usd_per_mtok.output}/1M tokens")

    lines.append("")
    lines.append("### Settings")
    # Add configuration settings here
    lines.append(f"- Timeout: {config.defaults.timeout_s} seconds")
    lines.append(f"- Max attempts: {config.defaults.max_attempts}")

    # Results
    lines.append("")
    lines.append("## Results")
    lines.append("")

    lines.append("| Model ID | p50 | p95 | Cost per task | Mean quality |")
    lines.append("|---|---:|---:|---:|---:|")

    for aggregate in aggregates:
        lines.append(
            f"| {aggregate.model_id} "
            f"| {aggregate.latency_p50_ms} "
            f"| {aggregate.latency_p95_ms} "
            f"| {aggregate.cost_per_task_usd} "
            f"| {aggregate.mean_quality} |"
        )

    # Recommendation
    lines.append("")
    lines.append("## Recommendation")
    lines.append("")

    # Add recommendation here

    # Write report
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
