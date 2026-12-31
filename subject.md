# Module 1 project: Model bake-off

## Brief

Nordwind Supplies wants an assistant for its purchasing helpdesk, which serves buyers in Lyon and
Casablanca. Two options are on the table:

- an **API model** from a commercial provider (pay per token, nothing to operate);
- an **open-weight model** that Nordwind could run on an endpoint it controls, which matters because
  some purchasing data must stay in the EU.

The purchasing director does not want opinions. She wants **evidence from Nordwind's own tasks**:
answer quality, latency and cost per task, on the same prompts, under the same settings. You will build
a small, reliable benchmarking tool, run it on 20 representative helpdesk prompts, and write a
recommendation that you can defend at the pitch.

**You need no API key, no paid model and no account.** The simulator in the starter kit (`fake-llm/`)
plays both models: its answers to the 20 prompts are scripted, with different quality, speed and length,
and some of them are wrong. Finding out which ones is part of the work.

This is the "decide with your own eval" habit from lesson 1.7, at a small scale. Module 5 turns it into
a proper evaluation practice.

## What you start from (`starter/`)

| Path | Status | Content |
|---|---|---|
| `prompts.jsonl` | provided, keep it | 20 synthetic Nordwind prompts, one JSON object per line: `id`, `category` (`policy_qa`, `extraction`, `classification`, `drafting`, `summarisation`, `calculation`), `prompt`, and `rubric` hints (`must_mention`, `must_not_mention`, `max_words`). |
| `models.yaml` | provided, edit the prices | The two-model setup and the defaults (timeout, attempts, request params). |
| `fake-llm/`, `fixtures/` | provided in the kit, do not submit | The simulator and its scripted answers. |
| `bakeoff/config.py` | provided | Loading and validation of both input files (Pydantic). |
| `bakeoff/scoring.py` | provided | The rubric scorer (`score_answer`) and the manual scores loader. |
| `bakeoff/cli.py`, `__main__.py` | provided | The command-line interface and exit codes. |
| `bakeoff/client.py` | **TODO** | One chat call: timeout, bounded retries, measured latency, token usage. |
| `bakeoff/metrics.py` | **TODO** | `percentile`, `cost_usd`, `aggregate`. |
| `bakeoff/runner.py` | **TODO** | `run_bakeoff`: every prompt on every model, one row each. |
| `bakeoff/report.py` | **TODO** | `results.csv`, `results.json`, `report.md`. |

You may restructure the internals, but the CLI contract, the file formats and the public functions
named below are graded. Reuse your `robust-client` and `cost-calculator` exercises.

## The two-model setup

```yaml
defaults:
  timeout_s: 30
  max_attempts: 4
  params: {temperature: 0, max_tokens: 400}     # sent with every request (a model's own `params` override them)
models:
  - id: api-model
    kind: api                                   # api | open_weight
    model: fake-llm-medium@bakeoff-answers-api
    base_url: null                              # null: FAKE_LLM_BASE_URL, then OPENAI_BASE_URL
    api_key_env: OPENAI_API_KEY                 # name of the env var holding the key
    prices_usd_per_mtok: {input: 2.50, output: 10.00}
  - id: open-weight-model
    kind: open_weight
    model: fake-llm-small@bakeoff-answers-open-weight
    prices_usd_per_mtok: {input: 0.20, output: 0.60}
```

Optional per-model keys are `headers` (extra HTTP headers, e.g. for a gateway) and `params`.

- **In grading**, both entries are fake-llm models (`fake-llm-medium` stands in for the API model and
  `fake-llm-small` for the open-weight model), so the autograder is deterministic and offline.
- **For your evidence run**, keep the two entries of the starter file: the part after `@` selects the
  scripted answers. Start the simulator **without** `FAKE_LLM_TIME_SCALE=0`, so that it answers at a
  realistic speed; the run takes about a minute.
- The prices in the example file are **illustrative placeholders**. Choose one real API model and one
  real open-weight model that your two entries could stand for, and replace the prices with public ones:
  the provider's list price for the first, a hosted endpoint's price (or a hardware cost divided by a
  throughput) for the second. Write down the source and the date. Reading a public price page needs no
  account.
- **Optional:** if you already have a real endpoint or a local Ollama server
  (`http://localhost:11434/v1`), you may use it instead, by setting `base_url` and `model`. It earns no
  extra credit. Never commit keys: they are read from the variable named in `api_key_env`.

## CLI contract

```bash
python -m bakeoff run --prompts prompts.jsonl --models models.yaml --out results/ [--scores scores.csv]
```

| Exit code | Meaning |
|---|---|
| `0` | Every call succeeded; the three files are written. |
| `1` | The three files are written, but some calls still failed after retries (rows with `status=error`). |
| `2` | Invalid arguments or input files (missing file, invalid JSONL line, unknown `kind` ...). Nothing is written, and an explanation goes to stderr. |

Behaviour:

1. Each prompt is sent to each model as **one user message, unchanged**
   (`messages=[{"role": "user", "content": prompt}]`), with `defaults.params` plus the model's
   `params`. There is exactly one row per (prompt, model), in prompt file order, then models.yaml order.
2. **Client.** Each request has the timeout `defaults.timeout_s`. Retry HTTP 429, 5xx, timeouts,
   connection errors and malformed (non-JSON) bodies, up to `defaults.max_attempts` attempts in total.
   Honour `Retry-After` / `retry-after-ms`, otherwise use exponential backoff with jitter. Never retry
   other 4xx errors. Disable the SDK's built-in retries (`max_retries=0`), so that **one attempt is one
   HTTP request**: the grader counts them in the server log.
3. A call that still fails becomes a row with `status=error`, `quality_score` empty / `null`, zero
   tokens and cost, and an `error` message (at most 500 characters). One failing model must not stop
   the run.
4. **Tokens** come from the response `usage` (`prompt_tokens`, `completion_tokens`), never from an
   estimate. Different models have different tokenizers, which is part of what you are measuring.
5. **Latency** `latency_ms` is the measured wall time of the call (`time.perf_counter()`), retries
   included, rounded to 3 decimals.
6. **Cost** `cost_usd = (input_tokens * input_price + output_tokens * output_price) / 1_000_000`, with
   prices per million tokens, rounded to 8 decimals.
7. **Quality** `quality_score` is an integer from 1 to 5: `bakeoff.scoring.score_answer(answer, rubric)`,
   unless `--scores` gives a manual score for that `(prompt_id, model_id)`. Manual scores always win.
   The CSV header is `prompt_id,model_id,quality_score`.

### Output files

- **`results.csv`** has exactly these columns, in this order:
  `prompt_id,category,model_id,status,latency_ms,input_tokens,output_tokens,cost_usd,quality_score,attempts`.
- **`results.json`** must validate against `evidence_schema.json` (JSON Schema draft 2020-12), with
  `schema_version` `"1.0"`, `generated_at`, `prompts_file`, `n_prompts`, `models` (`id`, `kind`,
  `model`, `prices_usd_per_mtok`), `results` (the CSV columns plus `answer`, truncated to 2,000
  characters, and `error`) and `aggregates`, one per model in models.yaml order: `n_ok`, `n_errors`,
  `latency_p50_ms`, `latency_p95_ms`, `cost_per_task_usd`, `total_cost_usd` and `mean_quality`.
- **`report.md`** starts with `# Model bake-off report` and has the sections `## Setup` (models,
  prices, settings), `## Results` (a table with one row per model id, starting `| <model id> |`, with
  p50, p95, cost per task and mean quality) and `## Recommendation`, in this order. A per-category
  quality table is recommended.

### Metric definitions (graded by recomputation)

- Aggregates use the model's `status=ok` rows only, and are computed **from the rounded per-row
  values** written in the CSV. When there are no successful rows, `latency_*`, `cost_per_task_usd`
  and `mean_quality` are `null`.
- `bakeoff.metrics.percentile(values, q)` uses linear interpolation between the closest ranks (numpy's
  default): sort the values, `rank = q / 100 * (n - 1)`, then interpolate between `floor(rank)` and
  `ceil(rank)`. It raises `ValueError` on an empty input. For example, `percentile([1..10], 95) == 9.55`.
  p50 and p95 are rounded to 3 decimals. This is **not** the nearest-rank method used in lesson 1.7's
  worked example and in the quiz: both are common, they differ on small samples, so always state which
  one a report uses. The project grades the interpolated one.
- `cost_per_task_usd` is the mean `cost_usd` and `total_cost_usd` the sum, both rounded to 8 decimals.
  `mean_quality` is the mean score, rounded to 2 decimals.

## Deliverables (your repository)

1. The completed `bakeoff/` package: typed, ruff-clean (`ruff check --select E,F,W,I,B,UP
   --line-length 110`), with your own tests (`tests/`) for the percentile, cost and retry logic.
2. `prompts.jsonl` (unchanged) and `models.yaml` as used for your evidence run, with **no keys**.
3. `results/results.json`, `results/results.csv` and `results/report.md` from **one full
   run** of your tool on both entries: all 20 prompts, both models, at most 10% failed calls.
4. Optionally, `scores.csv`: your manual scores after reading the answers (recommended, see the rubric).
5. `ANALYSIS.md` (1 to 2 pages), written by you, with these sections: **Setup** (the entries
   you ran, saying that the answers are simulated, the real models they stand for, date, settings, the
   source of the prices or the cost assumption), **Results**
   (the numbers that matter), **Quality review** (the answers you read by hand and where the keyword
   scorer was wrong), **Recommendation** (which model for which helpdesk task, under Nordwind's data,
   residency, licence and budget constraints, plus a monthly cost estimate for about 1,200 tickets a
   month) and **Limits and next steps** (including what a simulated run cannot tell you
   about the real models).

You must be able to explain every line of your submission.

## Grading

| Group | Mode | What is checked |
|---|---|---|
| `cli-contract` | `auto` (fake-llm) | The CLI on a small prompt set: exit codes 0, 1 and 2, the three files, CSV columns and row order, one user-message request per prompt and model, temperature from `defaults.params`, tokens from `usage`, cost = tokens x prices, retries on 429/500 with one request per attempt, a failing endpoint reported as error rows, manual score overrides. |
| `report-schema` | `auto` (fake-llm) | A full run of the 20 shipped prompts on two models: `results.json` against `evidence_schema.json`, CSV and JSON agreeing, p50/p95, cost per task, totals and mean quality recomputed from the CSV, scores equal to the provided scorer's, the `report.md` structure and the `percentile` contract. |
| `results` | `evidence` | Your committed `results/results.json` from your evidence run: schema, internal consistency, plausible ranges, at least 20 prompts and 2 models (one `api`, one `open_weight`), at most 10% errors. |
| `analysis` | `manual` | `ANALYSIS.md`, in peer review (rubric in `rubric.yaml`) and at the pitch. |

The hidden tests give you test names and messages, never the assertions. To rehearse locally, start
the simulator with the commands of the kit's `START_HERE.md`, set
`FAKE_LLM_BASE_URL=http://127.0.0.1:8100/v1` and `OPENAI_API_KEY=test` (any text works), and run the CLI on
the provided files. The fixtures
`bakeoff-flaky` (a 429 then a 500) and `bakeoff-down` (always 500) let you test your error handling,
for example with `model: "fake-llm-medium@bakeoff-flaky"`.

## Things to think about (the pitch will ask)

- Your keyword scorer gives a high score to an answer that mentions "finance director" while saying
  the opposite. How many such cases did you find?
- The open-weight model is cheaper per token. Is it cheaper **per task** once its tokenizer, its
  answer length and its hosting are counted?
- Which matters more for a buyer waiting at the helpdesk: p50 or p95? And for a nightly batch of
  supplier-email summaries?
- What would change if Nordwind's purchasing data had to stay in the EU, or if the open-weight
  model's licence had conditions on commercial use?
