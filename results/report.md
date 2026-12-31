# Model bake-off report

## Setup

### Models
Both entries were answered by the fake-llm simulator. The names below select its scripted answers. They are not calls to those providers.
- api-model (api): `fake-llm-medium@bakeoff-answers-api`
- open-weight-model (open_weight): `fake-llm-small@bakeoff-answers-open-weight`
- Endpoint: http://127.0.0.1:8100/v1
- Hardware: kmancouri-XPS-15-9530, 13th Gen Intel(R) Core(TM) i7-13700H, Linux 6.8.0-155-generic
- Run timestamp: 2026-12-31T11:22:05.465493+00:00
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
| api-model | 1071.632 | 2262.496 | 0.0004645 | 4.9 |
| open-weight-model | 349.548 | 2310.197 | 6.36e-06 | 3.5 |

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

Use the API entry for policy answers, extraction, calculation, and any draft or summary that states a decision or a date. Reading the answers shows the open-weight script contradicting the task: it drops the finance director on np-01, allows a first order without the tax certificate on np-02, marks a stopped production line as normal on np-12, and says a 3,500 EUR request was already sent on np-14. On np-05 the API entry correctly says the supplied policy does not cover travel, and the open-weight entry invents a rule.

Use the open-weight entry only for cheap, low-stakes classification where a wrong urgency label cannot stop a line. It is the faster typical call (lower p50) and the much cheaper bill, but its p95 is about the same as the API entry, so it does not fix the slow tail a waiting buyer feels. Purchasing data that must stay in the EU would still have to be sent only to an endpoint Nordwind controls; this run did not prove that, because both answers came from the local simulator.

The table above is this run only, with no warm-up. A gap of a few tens of milliseconds in p95 is not a stable difference until a repeat measures the noise.
