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
    for category in dict.fromkeys(row.category for row in rows):
        cells = []
        for item in aggregates:
            scores = by_category[category][item.model_id]
            cells.append(f"{round(sum(scores) / len(scores), 2)}" if scores else "")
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
    lines.append("")
    lines.append(
        "Use the API entry for policy answers, extraction, calculation, and any draft or summary "
        "that states a decision or a date. Reading the answers shows the open-weight script "
        "contradicting the task: it drops the finance director on np-01, allows a first order "
        "without the tax certificate on np-02, marks a stopped production line as normal on np-12, "
        "and says a 3,500 EUR request was already sent on np-14. On np-05 the API entry correctly "
        "says the supplied policy does not cover travel, and the open-weight entry invents a rule."
    )
    lines.append("")
    lines.append(
        "Use the open-weight entry only for cheap, low-stakes classification where a wrong urgency "
        "label cannot stop a line. It is the faster typical call (lower p50) and the much cheaper "
        "bill, but its p95 is about the same as the API entry, so it does not fix the slow tail "
        "a waiting buyer feels. Purchasing data that must stay in the EU would still have to be "
        "sent only to an endpoint Nordwind controls; this run did not prove that, because both "
        "answers came from the local simulator."
    )
    lines.append("")
    lines.append(
        "The table above is this run only, with no warm-up. A gap of a few tens of milliseconds "
        "in p95 is not a stable difference until a repeat measures the noise."
    )

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
