"""Per-answer cost and per-model aggregates (latency percentiles, cost per task, mean quality).

TODO: implement percentile, cost_usd and aggregate (see subject.md for the exact definitions).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from statistics import mean

from bakeoff.config import Prices

LATENCY_DP = 3  # milliseconds, 3 decimals
COST_DP = 8  # USD, 8 decimals
QUALITY_DP = 2


@dataclass(frozen=True, slots=True)
class ResultRow:
    prompt_id: str
    category: str
    model_id: str
    status: str  # "ok" | "error"
    latency_ms: float
    input_tokens: int
    output_tokens: int
    cost_usd: float
    quality_score: int | None  # None when status == "error"
    attempts: int
    answer: str
    error: str | None


@dataclass(frozen=True, slots=True)
class Aggregate:
    model_id: str
    n_ok: int
    n_errors: int
    latency_p50_ms: float | None
    latency_p95_ms: float | None
    cost_per_task_usd: float | None
    total_cost_usd: float
    mean_quality: float | None


def percentile(values: Sequence[float], q: float) -> float:
    """Linear interpolation between closest ranks (numpy's default): rank = q / 100 * (n - 1)."""
    if not values:
        raise ValueError("values cannot be empty")

    if not 0 <= q <= 100:
        raise ValueError("q must be between 0 and 100")

    sorted_values = sorted(values)

    rank = q / 100 * (len(sorted_values) - 1)

    lower = int(rank)
    upper = min(lower + 1, len(sorted_values) - 1)

    fraction = rank - lower

    return round(sorted_values[lower] + fraction * (
        sorted_values[upper] - sorted_values[lower]
    ), 3)


def cost_usd(input_tokens: int, output_tokens: int, prices: Prices) -> float:
    """(input * input price + output * output price) / 1e6, rounded to 8 decimals."""
    return round(((input_tokens * prices.input) + (output_tokens * prices.output)) / 1000000, COST_DP)


def aggregate(rows: Sequence[ResultRow], model_ids: Sequence[str]) -> list[Aggregate]:
    """One aggregate per model, over its successful rows, computed from the rounded per-row values."""
    aggregate_list: list[Aggregate] = []
    for model_id in model_ids:
       results = [result for result in rows if result.model_id == model_id]
       success_results = [result for result in results if result.status == "ok"]
       latencies = [result.latency_ms for result in success_results]
       total_cost_usd = sum([result.cost_usd for result in success_results])
       aggregate = Aggregate(
          model_id = model_id,
          n_ok = len(success_results),
          n_errors = len([result for result in results if result.status == "error"]),
          latency_p50_ms = percentile(latencies, 50) if latencies else None,
          latency_p95_ms = percentile(latencies, 95) if latencies else None,
          cost_per_task_usd = (
                                    round(total_cost_usd / len(success_results), COST_DP)
                                    if success_results else None
                               ),
          total_cost_usd = round(total_cost_usd, COST_DP),
          mean_quality = (
                            round(mean([r.quality_score for r in success_results]), 2)
                            if success_results else None
                        )
       )
       aggregate_list.append(aggregate)
    return aggregate_list

