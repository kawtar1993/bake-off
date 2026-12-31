"""Command line: ``python -m bakeoff run --prompts P --models M --out DIR [--scores S]``.

Exit codes: 0 every call succeeded; 1 the artefacts were written but some calls failed after retries;
2 invalid arguments or input files (nothing is written).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from bakeoff.config import ConfigError, load_models, load_prompts
from bakeoff.metrics import aggregate
from bakeoff.report import build_json, write_csv, write_json, write_markdown
from bakeoff.runner import run_bakeoff
from bakeoff.scoring import load_manual_scores


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bakeoff", description="Compare LLMs on quality, latency and cost.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run every prompt on every model and write the reports")
    run.add_argument("--prompts", type=Path, required=True, help="JSONL file of prompts")
    run.add_argument("--models", type=Path, required=True, help="YAML file of models and prices")
    run.add_argument("--out", type=Path, required=True, help="output directory (created if missing)")
    run.add_argument("--scores", type=Path, default=None, help="optional manual scores CSV (overrides)")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        prompts = load_prompts(args.prompts)
        config = load_models(args.models)
        manual = load_manual_scores(args.scores) if args.scores else {}
        rows = run_bakeoff(prompts, config, manual_scores=manual)
    except ConfigError as exc:
        print(f"bakeoff: error: {exc}", file=sys.stderr)
        return 2
    aggregates = aggregate(rows, [m.id for m in config.models])
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    document = build_json(rows, aggregates, config, str(args.prompts))
    write_csv(out / "results.csv", rows)
    write_json(out / "results.json", document)
    write_markdown(
        out / "report.md",
        rows,
        aggregates,
        config,
        generated_at=str(document["generated_at"]),
    )
    failed = sum(1 for r in rows if r.status != "ok")
    print(f"bakeoff: {len(rows)} calls, {failed} failed; reports in {out}")
    return 1 if failed else 0
