"""Write the three artefacts: results.csv, results.json and report.md.

TODO: implement the four functions. The formats are defined in subject.md and evidence_schema.json.
"""

from __future__ import annotations

import csv
import json
import os
import platform
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime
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
TICKETS_PER_MONTH = 1200
# Lesson 1.7: cached input is billed at about 0.1 of the normal input price.
CACHED_INPUT_PRICE_FRACTION = 0.1
# Lesson 1.7: a batch API is about half price for work that can wait.
BATCH_PRICE_FRACTION = 0.5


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
            "input_tokens": row.input_tokens,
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


def _host_description() -> str:
    cpu = platform.processor() or "unknown cpu"
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return f"{platform.node()}, {cpu}, {platform.system()} {platform.release()}"


def _recommendation_lines(
    aggregates: Sequence[Aggregate],
    category_means: Sequence[tuple[str, Sequence[tuple[str, float]]]],
) -> list[str]:
    """State only what this run's aggregates and category means support.

    Prompt readings and constraints such as residency stay out of here: a later run
    regenerates this file, and those sentences would still be printed if the rows changed.
    """
    scored = [item for item in aggregates if item.mean_quality is not None]
    if len(scored) < 2:
        return [
            "Fewer than two entries have a published mean on this run. "
            "The tables above are the result."
        ]

    paragraphs: list[str] = []
    top = max(item.mean_quality for item in scored if item.mean_quality is not None)
    leaders = [item for item in scored if item.mean_quality == top]
    if len(leaders) == len(scored):
        paragraphs.append(f"Published means are tied at {top}.")
    else:
        names = ", ".join(item.model_id for item in leaders)
        verb = "have" if len(leaders) > 1 else "has"
        rest = "; ".join(
            f"{item.model_id} at {item.mean_quality}"
            for item in scored
            if item.mean_quality != top
        )
        paragraphs.append(
            f"{names} {verb} the higher published mean on this run ({top}; {rest})."
        )

    parts: list[str] = []
    for category, means in category_means:
        if len(means) < 2:
            continue
        best = max(value for _, value in means)
        winners = [model_id for model_id, value in means if value == best]
        if len(winners) == len(means):
            parts.append(f"{category} is tied at {best}")
            continue
        others = " and ".join(
            f"{value} for {model_id}"
            for model_id, value in means
            if model_id not in winners
        )
        parts.append(f"{', '.join(winners)} leads {category} ({best} against {others})")
    if parts:
        paragraphs.append("By category, " + "; ".join(parts) + ".")

    def compare(attr: str, label: str, unit: str, *, lower: bool) -> None:
        present = [item for item in aggregates if getattr(item, attr) is not None]
        if len(present) < 2:
            return
        target = min(getattr(item, attr) for item in present) if lower else max(
            getattr(item, attr) for item in present
        )
        winners = [item for item in present if getattr(item, attr) == target]
        if len(winners) == len(present):
            paragraphs.append(f"{label} is tied at {target}{unit}.")
            return
        names = ", ".join(item.model_id for item in winners)
        verb = "have" if len(winners) > 1 else "has"
        rest = " and ".join(
            f"{getattr(item, attr)}{unit} for {item.model_id}"
            for item in present
            if item not in winners
        )
        paragraphs.append(f"{names} {verb} the {label} ({target}{unit} against {rest}).")

    compare("cost_per_task_usd", "lower cost per task", " USD", lower=True)
    compare("latency_p50_ms", "lower p50", " ms", lower=True)
    compare("latency_p95_ms", "lower p95", " ms", lower=True)
    return paragraphs


def write_markdown(
    path: Path,
    rows: Sequence[ResultRow],
    aggregates: Sequence[Aggregate],
    config: BakeoffConfig,
    *,
    generated_at: str | None = None,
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
    lines.append(
        "Both entries were answered by the fake-llm simulator. "
        "The names below select its scripted answers. They are not calls to those providers."
    )
    for model in config.models:
        lines.append(f"- {model.id} ({model.kind}): `{model.model}`")
    endpoint = os.environ.get("FAKE_LLM_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or "not set"
    stamp = generated_at or datetime.now().astimezone().isoformat()
    lines.append(f"- Endpoint: {endpoint}")
    lines.append(f"- Hardware: {_host_description()}")
    lines.append(f"- Run timestamp: {stamp}")
    failed = sum(1 for row in rows if row.status != "ok")
    lines.append(f"- Calls: {len(rows)}, failed after retries: {failed}.")

    lines.append("")
    lines.append("### Prices")
    # Add model prices here
    for model in config.models:
        prices = model.prices_usd_per_mtok
        lines.append(f"- {model.id}: input = ${prices.input}/1M tokens, output = ${prices.output}/1M tokens")
    lines.append(
        "- API rate source, 31 Dec 2026: OpenAI GPT-4o standard list price, "
        "https://developers.openai.com/api/docs/models/gpt-4o"
    )
    lines.append(
        "- Open-weight rate source, 31 Dec 2026: OVHcloud catalog price for gpt-oss-20b "
        "(hosted endpoint, USD per 1M tokens), "
        "https://catalog.endpoints.ai.ovh.net/rest/v1/models_v2"
    )

    lines.append("")
    lines.append("### Settings")
    lines.append(f"- Timeout: {config.defaults.timeout_s} seconds")
    lines.append(f"- Max attempts: {config.defaults.max_attempts}")
    lines.append("- Request settings, sent with every call:")
    for key, value in config.defaults.params.items():
        lines.append(f"  - {key}: {value}")
    overrides = [model for model in config.models if model.params]
    if overrides:
        for model in overrides:
            rendered = ", ".join(f"{key}={value}" for key, value in model.params.items())
            lines.append(f"- {model.id} overrides those settings with {rendered}.")
    else:
        lines.append("- Neither model overrides these request settings.")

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

    lines.append("")
    lines.append(
        "Mean published score by category. A value from --scores replaces the keyword scorer "
        "for that row; every other row is score_answer."
    )
    lines.append("")
    lines.append("| Category | " + " | ".join(item.model_id for item in aggregates) + " |")
    lines.append("|---|" + "|".join("---:" for _ in aggregates) + "|")
    by_category: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row.status == "ok" and row.quality_score is not None:
            by_category[row.category][row.model_id].append(row.quality_score)
    category_means: list[tuple[str, list[tuple[str, float]]]] = []
    for category in dict.fromkeys(row.category for row in rows):
        means = [
            (item.model_id, round(sum(scores) / len(scores), 2))
            for item in aggregates
            if (scores := by_category[category][item.model_id])
        ]
        category_means.append((category, means))
        cells = [
            next((str(value) for model_id, value in means if model_id == item.model_id), "")
            for item in aggregates
        ]
        lines.append(f"| {category} | " + " | ".join(cells) + " |")

    lines.append("")
    lines.append(
        "p50 and p95 are linear interpolation: sort the successful latencies, "
        "take rank = q / 100 * (n - 1), then interpolate. This is not nearest rank."
    )
    lines.append(
        "For a buyer waiting on the helpdesk, p95 is the figure that matters: "
        "it is the slow request they actually remember. "
        "p50 is the typical wait. A nightly batch of summaries can use p50 and cost, "
        "because nobody is waiting on that tail."
    )
    prices = {model.id: model.prices_usd_per_mtok for model in config.models}
    lines.append("")
    lines.append(
        f"At {TICKETS_PER_MONTH} tickets a month. "
        "The measured bill has no cached tokens and no batch discount. "
        "The batch line applies the lesson's half price, and only work that can wait may use it. "
        "The cache floor bills every input token at "
        f"{CACHED_INPUT_PRICE_FRACTION} times the input price and leaves output unchanged. "
        "usage did not report cached tokens, so that floor was not observed."
    )
    for item in aggregates:
        if item.cost_per_task_usd is None:
            lines.append(f"- {item.model_id}: no successful calls, so no monthly cost.")
            continue
        ok_rows = [row for row in rows if row.model_id == item.model_id and row.status == "ok"]
        price = prices[item.model_id]
        cached_total = (
            sum(row.input_tokens for row in ok_rows) * price.input * CACHED_INPUT_PRICE_FRACTION
            + sum(row.output_tokens for row in ok_rows) * price.output
        ) / 1_000_000
        cached_per_task = round(cached_total / len(ok_rows), 8)
        monthly = round(TICKETS_PER_MONTH * item.cost_per_task_usd, 4)
        batch_monthly = round(monthly * BATCH_PRICE_FRACTION, 4)
        cached_monthly = round(TICKETS_PER_MONTH * cached_per_task, 4)
        lines.append(
            f"- {item.model_id}: {item.cost_per_task_usd} USD/task, "
            f"about {monthly} USD/month with no cache and no batch."
        )
        lines.append(
            f"  Batch, only if the task can wait: about {batch_monthly} USD/month."
        )
        lines.append(
            f"  Cache floor, not observed: {cached_per_task} USD/task, about {cached_monthly} USD/month."
        )

    lines.append("")
    lines.append("## Recommendation")
    for paragraph in _recommendation_lines(aggregates, category_means):
        lines.append("")
        lines.append(paragraph)

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
