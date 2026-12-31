# Model bake-off report

## Setup

### Models
Both entries were answered by the fake-llm simulator. The names below select its scripted answers. They are not calls to those providers.
- api-model (api): `fake-llm-medium@bakeoff-answers-api`
- open-weight-model (open_weight): `fake-llm-small@bakeoff-answers-open-weight`
- Endpoint: http://127.0.0.1:8100/v1
- Hardware: kmancouri-XPS-15-9530, 13th Gen Intel(R) Core(TM) i7-13700H, Linux 6.8.0-155-generic
- Run timestamp: 2026-12-31T17:25:45.020716+00:00
- Calls: 40, failed after retries: 0.

### Prices
- api-model: input = $2.5/1M tokens, output = $10.0/1M tokens
- open-weight-model: input = $0.05/1M tokens, output = $0.18/1M tokens
- API rate source, 31 Dec 2026: OpenAI GPT-4o standard list price, https://developers.openai.com/api/docs/models/gpt-4o
- Open-weight rate source, 31 Dec 2026: OVHcloud catalog price for gpt-oss-20b (hosted endpoint, USD per 1M tokens), https://catalog.endpoints.ai.ovh.net/rest/v1/models_v2

### Settings
- Timeout: 30.0 seconds
- Max attempts: 4
- Request settings, sent with every call:
  - temperature: 0
  - max_tokens: 400
- Neither model overrides these request settings.

## Results

| Model ID | p50 | p95 | Cost per task | Mean quality |
|---|---:|---:|---:|---:|
| api-model | 1071.28 | 2260.564 | 0.0004645 | 4.9 |
| open-weight-model | 347.827 | 2308.63 | 6.36e-06 | 3.5 |

Mean published score by category. A value from --scores replaces the keyword scorer for that row; every other row is score_answer.

| Category | api-model | open-weight-model |
|---|---:|---:|
| policy_qa | 5.0 | 2.6 |
| extraction | 4.5 | 4.0 |
| classification | 5.0 | 3.67 |
| drafting | 5.0 | 3.67 |
| summarisation | 5.0 | 5.0 |
| calculation | 5.0 | 2.0 |

p50 and p95 are linear interpolation: sort the successful latencies, take rank = q / 100 * (n - 1), then interpolate. This is not nearest rank.
For a buyer waiting on the helpdesk, p95 is the figure that matters: it is the slow request they actually remember. p50 is the typical wait. A nightly batch of summaries can use p50 and cost, because nobody is waiting on that tail.

At 1200 tickets a month. The measured bill has no cached tokens and no batch discount. The batch line applies the lesson's half price, and only work that can wait may use it. The cache floor bills every input token at 0.1 times the input price and leaves output unchanged. usage did not report cached tokens, so that floor was not observed.
- api-model: 0.0004645 USD/task, about 0.5574 USD/month with no cache and no batch.
  Batch, only if the task can wait: about 0.2787 USD/month.
  Cache floor, not observed: 0.00031555 USD/task, about 0.3787 USD/month.
- open-weight-model: 6.36e-06 USD/task, about 0.0076 USD/month with no cache and no batch.
  Batch, only if the task can wait: about 0.0038 USD/month.
  Cache floor, not observed: 3.38e-06 USD/task, about 0.0041 USD/month.

## Recommendation

api-model has the higher published mean on this run (4.9; open-weight-model at 3.5).

By category, api-model leads policy_qa (5.0 against 2.6 for open-weight-model); api-model leads extraction (4.5 against 4.0 for open-weight-model); api-model leads classification (5.0 against 3.67 for open-weight-model); api-model leads drafting (5.0 against 3.67 for open-weight-model); summarisation is tied at 5.0; api-model leads calculation (5.0 against 2.0 for open-weight-model).

open-weight-model has the lower cost per task (6.36e-06 USD against 0.0004645 USD for api-model).

open-weight-model has the lower p50 (347.827 ms against 1071.28 ms for api-model).

api-model has the lower p95 (2260.564 ms against 2308.63 ms for open-weight-model).
