"""One CLI run against the shipped bakeoff-flaky and bakeoff-down fixtures."""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

from tests.conftest import logged_requests

ROOT = Path(__file__).resolve().parents[1]
PROMPT = "ping from the fixture run"


def test_cli_run_against_flaky_and_down_fixtures(fake_llm: str, tmp_path: Path) -> None:
    flaky_session = f"cli-flaky-{uuid.uuid4()}"
    down_session = f"cli-down-{uuid.uuid4()}"
    prompts = tmp_path / "prompts.jsonl"
    prompts.write_text(
        json.dumps({"id": "ping", "category": "policy_qa", "prompt": PROMPT}) + "\n",
        encoding="utf-8",
    )
    models = tmp_path / "models.yaml"
    models.write_text(
        """
defaults:
  timeout_s: 30
  max_attempts: 4
  params: {temperature: 0, max_tokens: 40}
models:
  - id: flaky
    kind: api
    model: fake-llm-medium@bakeoff-flaky
    headers: {X-Fake-LLM-Session: __FLAKY_SESSION__}
    prices_usd_per_mtok: {input: 2.5, output: 10}
  - id: down
    kind: open_weight
    model: fake-llm-small@bakeoff-down
    headers: {X-Fake-LLM-Session: __DOWN_SESSION__}
    prices_usd_per_mtok: {input: 0.2, output: 0.6}
""".lstrip()
        .replace("__FLAKY_SESSION__", flaky_session)
        .replace("__DOWN_SESSION__", down_session),
        encoding="utf-8",
    )
    out = tmp_path / "results"
    env = {**os.environ, "FAKE_LLM_BASE_URL": fake_llm, "OPENAI_API_KEY": "test"}
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "bakeoff",
            "run",
            "--prompts",
            str(prompts),
            "--models",
            str(models),
            "--out",
            str(out),
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 1, completed.stderr

    with (out / "results.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["model_id"] for row in rows] == ["flaky", "down"]
    flaky, down = rows
    assert flaky["status"] == "ok"
    assert flaky["attempts"] == "3"
    assert int(flaky["input_tokens"]) > 0
    assert down["status"] == "error"
    assert down["attempts"] == "4"
    assert down["input_tokens"] == "0"
    assert down["output_tokens"] == "0"
    assert down["cost_usd"] == "0.0"
    assert down["quality_score"] == ""
    assert float(down["latency_ms"]) >= 0

    document = json.loads((out / "results.json").read_text(encoding="utf-8"))
    assert document["schema_version"] == "1.0"
    assert document["results"][1]["error"]
    assert "input_tokens" in document["results"][0]

    report = (out / "report.md").read_text(encoding="utf-8")
    assert report.startswith("# Model bake-off report\n")
    assert "\n## Setup\n" in report
    assert "\n## Results\n" in report
    assert "\n## Recommendation\n" in report

    flaky_calls = logged_requests(flaky_session)
    down_calls = logged_requests(down_session)
    assert len(flaky_calls) == 3
    assert len(down_calls) == 4
    assert flaky_calls[0]["body"]["messages"] == [{"role": "user", "content": PROMPT}]
    assert flaky_calls[0]["body"]["temperature"] == 0
