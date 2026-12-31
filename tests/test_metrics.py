"""Percentile, cost and aggregate definitions from the bake-off contract."""

from __future__ import annotations

from pathlib import Path

import pytest

from bakeoff.config import BakeoffConfig, ModelConfig, Prices
from bakeoff.metrics import ResultRow, aggregate, cost_usd, percentile
from bakeoff.report import write_markdown


def test_percentile_matches_the_published_example() -> None:
    assert percentile(list(range(1, 11)), 95) == 9.55


def test_percentile_sorts_before_interpolating() -> None:
    assert percentile([10, 1, 2, 3, 4, 5, 6, 7, 8, 9], 95) == 9.55


def test_percentile_endpoints_and_single_value() -> None:
    assert percentile([4.0, 1.0, 3.0], 0) == 1.0
    assert percentile([4.0, 1.0, 3.0], 100) == 4.0
    assert percentile([2.5], 50) == 2.5


def test_percentile_rejects_an_empty_sample() -> None:
    with pytest.raises(ValueError, match="empty"):
        percentile([], 50)


def test_cost_is_tokens_times_price_per_million() -> None:
    prices = Prices(input=2.5, output=10.0)
    assert cost_usd(1_000, 2_000, prices) == 0.0225
    assert cost_usd(0, 0, prices) == 0.0


def test_cost_rounds_to_8_decimals() -> None:
    assert cost_usd(1, 0, Prices(input=0.123456789, output=0.0)) == 0.00000012


def test_aggregate_uses_successful_rows_and_rounds() -> None:
    rows = [
        ResultRow("p1", "policy_qa", "api-model", "ok", 1.2344, 1000, 2000, 0.0225, 4, 1, "a", None),
        ResultRow("p2", "policy_qa", "api-model", "ok", 3.0, 1000, 2000, 0.0225, 5, 1, "b", None),
        ResultRow("p3", "policy_qa", "api-model", "error", 8.0, 0, 0, 0.0, None, 4, "", "down"),
    ]
    summary = aggregate(rows, ["api-model"])[0]
    assert summary.n_ok == 2
    assert summary.n_errors == 1
    assert summary.latency_p50_ms == percentile([1.2344, 3.0], 50)
    assert summary.latency_p95_ms == percentile([1.2344, 3.0], 95)
    assert summary.total_cost_usd == round(0.0225 + 0.0225, 8)
    assert summary.cost_per_task_usd == round((0.0225 + 0.0225) / 2, 8)
    assert summary.mean_quality == 4.5


def test_aggregate_is_null_when_every_call_failed() -> None:
    rows = [ResultRow("p1", "policy_qa", "down", "error", 1.0, 0, 0, 0.0, None, 4, "", "down")]
    failed, absent = aggregate(rows, ["down", "absent"])
    assert failed.n_ok == 0
    assert failed.n_errors == 1
    assert failed.latency_p50_ms is None
    assert failed.latency_p95_ms is None
    assert failed.cost_per_task_usd is None
    assert failed.mean_quality is None
    assert failed.total_cost_usd == 0.0
    assert absent.n_ok == 0
    assert absent.n_errors == 0


def _row(prompt_id: str, category: str, model_id: str, score: int) -> ResultRow:
    cost = 0.01 if model_id == "api-model" else 0.0001
    return ResultRow(prompt_id, category, model_id, "ok", 1.0, 10, 10, cost, score, 1, "answer", None)


def test_recommendation_is_recomputed_from_the_run(tmp_path: Path) -> None:
    config = BakeoffConfig(models=[
        ModelConfig(id="api-model", kind="api", model="m", prices_usd_per_mtok=Prices(input=2.5, output=10)),
        ModelConfig(
            id="open-weight-model",
            kind="open_weight",
            model="s",
            prices_usd_per_mtok=Prices(input=0.05, output=0.18),
        ),
    ])
    rows = [
        _row("p1", "policy_qa", "api-model", 5),
        _row("p1", "policy_qa", "open-weight-model", 1),
        _row("p2", "summarisation", "api-model", 5),
        _row("p2", "summarisation", "open-weight-model", 5),
    ]
    path = tmp_path / "report.md"
    write_markdown(path, rows, aggregate(rows, ["api-model", "open-weight-model"]), config, generated_at="t")
    report = path.read_text(encoding="utf-8")
    recommendation = report.split("## Recommendation", 1)[1]
    assert "np-01" not in recommendation
    assert "finance director" not in recommendation
    assert "tens of milliseconds" not in recommendation
    assert (
        "api-model has the higher published mean on this run (5; open-weight-model at 3)."
        in recommendation
    )
    assert "api-model leads policy_qa (5.0 against 1.0 for open-weight-model)" in recommendation
    assert "summarisation is tied at 5.0" in recommendation
    assert "open-weight-model has the lower cost per task" in recommendation
    assert "lower p50 is tied at 1.0 ms." in recommendation
