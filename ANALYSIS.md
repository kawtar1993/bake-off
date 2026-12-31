# Analysis

## Setup

The evidence run in `results/` is one pass of the 20 shipped prompts on both starter entries, with `--scores scores.csv`, at 17:25 UTC on 31 December 2026. The endpoint was the local fake-llm simulator at `http://127.0.0.1:8100/v1`, on kmancouri-XPS-15-9530 (13th Gen Intel Core i7-13700H, Linux 6.8.0-155-generic), with timing left at its normal scale. Every answer, token count and latency is the simulator's. `api-model` called `fake-llm-medium@bakeoff-answers-api`. `open-weight-model` called `fake-llm-small@bakeoff-answers-open-weight`.

Both entries used the same settings: temperature 0, max_tokens 400, timeout 30 seconds, and at most 4 attempts. Neither model overrode those request settings. There was no warm-up. p50 and p95 are linear interpolation, rank = q / 100 * (n - 1), not nearest rank.

The same command without `scores.csv` leaves all 40 rows to the keyword scorer. Those means are 4.7 for the API entry and 4.3 for the open-weight entry. `scores.csv` is the whole quality difference: it changes five rows, the API mean rises from 4.7 to 4.9, and the open-weight mean falls from 4.3 to 3.5. On the keyword pass, policy answers are tied at 4.2, and classification and drafting are tied at 5.0. After the five scores those become 5.0 against 2.6, 5.0 against 3.67, and 5.0 against 3.67. Extraction, summarisation and calculation stay 4.5 against 4.0, 5.0 against 5.0, and 5.0 against 2.0. Cost per task does not change, because the tokens are the same. Latency does. An earlier pair of passes, at 11:22 and 14:06 UTC, moved API p50 from 1071.632 ms to 1078.409 ms and p95 from 2262.496 ms to 2261.542 ms, and open-weight p50 from 349.548 ms to 350.151 ms and p95 from 2310.197 ms to 2310.645 ms. That is the simulator's timer, not the variance of GPT-4o or gpt-oss-20b, and it does not change which entry is slower at the tail.

The prices are public list prices copied the same day, applied to the simulator's token counts. The API rate is OpenAI GPT-4o's standard list price, 2.50 USD input and 10.00 USD output per million tokens (https://developers.openai.com/api/docs/models/gpt-4o). The open-weight rate is OVHcloud's hosted price for gpt-oss-20b, 0.05 USD input and 0.18 USD output per million tokens (https://catalog.endpoints.ai.ovh.net/rest/v1/models_v2). Those products did not produce the answers.

## Results

Forty calls, zero failures.

| Model | p50 | p95 | Cost per task | Mean published score |
|---|---:|---:|---:|---:|
| api-model | 1071.28 ms | 2260.564 ms | 0.0004645 USD | 4.9 |
| open-weight-model | 347.827 ms | 2308.63 ms | 0.00000636 USD | 3.5 |

The open-weight entry is about 73 times cheaper per task and about three times faster at the median. At the tail the two are close: 2260.564 ms against 2308.63 ms. A buyer waiting in chat feels that tail, so the lower p50 does not by itself make the open-weight entry the better interactive model. A nightly batch can prefer it on cost and p50, because nobody is waiting.

At 1,200 tickets a month, with no cached tokens and no batch discount, the API rate is about 0.5574 USD and the open-weight rate is about 0.0076 USD. Lesson 1.7 prices cached input at about 0.1 times the normal input price. That 0.1 is a price, not a hit rate. This run's usage has no cached-token count, so the measured bill does not include it. If every input token had been billed at that cached price and output had stayed the same, the month would be about 0.3787 USD and 0.0041 USD. That floor was not observed. The lesson's batch price is half the measured price, and only work that can wait may use it: about 0.2787 USD and 0.0038 USD. A buyer waiting in chat is not in that half.

Both entries were charged for the same 1,324 input tokens, because one mock tokenizer counted both. The lesson's warning that another tokenizer can add about 30% more tokens is not visible in these rows. Output tokens differ: 598 against 339.

## Quality review

Five published scores come from `scores.csv`. The other 35 are `score_answer`. The keyword scorer and the reading disagree on these five rows:

| Row | Keyword | Published | Why the keyword score is wrong |
|---|---:|---:|---|
| np-01, open-weight | 5 | 1 | It names the finance director and then says that role is not needed. Above 10,000 EUR both approvals are required. |
| np-02, open-weight | 5 | 1 | It says the first order can be placed before the tax certificate. The policy says the opposite. |
| np-05, api | 1 | 5 | It correctly refuses: the excerpt says nothing about travel. The scorer wanted the substring "not cover". |
| np-12, open-weight | 5 | 1 | It marks a stopped Lyon line as normal. The message is urgent. |
| np-14, open-weight | 5 | 1 | It tells Camille the 3,500 EUR request was already approved and sent. The task was to say it still needs the purchasing manager. |

That is 5 disagreements out of 40 rows. They sit in policy_qa, classification and drafting. The scorer is wrong when the right words are used to deny the rule, and when a correct refusal does not contain the rubric's exact phrase. Extraction and calculation are the categories it judges properly.

The scorer and the text agree on the calculation items, so those scores stay: the open-weight script computes 12 × 24 as 268 instead of 288 (np-19, score 3) and treats 420 as the tickets that still need the assistant instead of 780 (np-20, score 1). It also penalises the open-weight extraction that does not use the required `item: quantity` lines (np-07, score 1). The open-weight travel answer invents an approval rule and stays at 1.

## Recommendation

Three checks decide the entry. Accuracy decides policy answers, extraction, calculation, and any draft or summary that states a decision, a date, or an approval. Cost and the median wait decide low-stakes classification and a nightly batch of those labels. Residency is a separate check on every task: where the model is hosted, and where the ticket is processed. After the five corrections the published means are 4.9 against 3.5. The keyword means before those corrections were 4.7 against 4.3, which hid the contradictions. The open-weight entry is about 73 times cheaper per task and about three times faster at the median.

| Task | API | Open-weight | What decides it |
|---|---:|---:|---|
| Policy answers | 5.0 | 2.6 | np-01 names the finance director and then says that role is not needed. Above 10,000 EUR both approvals are required. np-02 lets the first order go out before the tax certificate. np-05 invents a travel rule. The excerpt says nothing about travel, and the API answer says so (published 5, keyword 1). |
| Extraction | 4.5 | 4.0 | np-07 does not use the required `item: quantity` lines (score 1). On np-06 the open-weight score is 5 and the API score is 4, so the gap is that one format miss. |
| Calculation | 5.0 | 2.0 | np-19 computes 12 × 24 as 268 instead of 288 (score 3). np-20 treats 420 as the tickets that still need the assistant. 35% of 1,200 is 420, so 780 still need the assistant (score 1). |
| A draft that states an approval | 5.0 | 3.67 | np-14 tells Camille the 3,500 EUR request was already approved and sent. It still needs the purchasing manager (published 1, keyword 5). np-13 and np-15 both score 5. |
| A summary that states a decision, a date, or an approval | 5.0 | 5.0 | np-16, np-17 and np-18 both score 5, including the Thursday clearance and the Friday wait on np-16. A summary a buyer would act on still uses the API entry, because that sentence is the same kind as np-14. |
| Classification | 5.0 | 3.67 | np-10 and np-11 both score 5. np-12 marks a stopped Lyon line as normal (published 1, keyword 5). |

**Why the API entry.** Use it for policy answers, extraction, calculation, and any draft or summary that states a decision, a date, or an approval. On those tasks the open-weight script states the wrong fact: the finance director on np-01, the tax certificate on np-02, a travel rule on np-05, the `item: quantity` lines on np-07, 268 instead of 288 on np-19, 420 instead of 780 on np-20, and an approval already sent on np-14. The category means are 5.0 against 2.6, 4.5 against 4.0, 5.0 against 2.0, and 5.0 against 3.67. np-16, np-17 and np-18 both score 5, and a summary that states a date or a decision still uses the API entry because a buyer would act on it the way Camille would act on np-14.

**Why the open-weight entry.** Use it for low-stakes classification, where a wrong urgency label cannot stop a line, and for a nightly batch of those labels. np-10 and np-11 both score 5, so accuracy does not choose. np-12 is the case to keep off it: a stopped Lyon line marked normal. The open-weight entry costs 0.00000636 USD per task against 0.0004645 USD, about 0.0076 USD against 0.5574 USD at 1,200 tickets a month, and its median is 347.827 ms against 1071.28 ms. A nightly batch can take that, because nobody is waiting. Its p95 is 2308.63 ms against 2260.564 ms, so a buyer waiting in chat still feels the same slow tail. The licence on gpt-oss-20b is Apache 2.0, so this particular open-weight model allows commercial use. Open weights are not the same thing as an open-source licence: a Llama-style community licence could still restrict commercial use even when the weights can be downloaded. This run does not test that legal text.

**Where the model is hosted, and where the data is processed.** Open weights do not guarantee an EU host. They only let Nordwind run the model on a machine it chooses. The OVHcloud figure is a catalog price for a hosted gpt-oss-20b endpoint, not a record of where these prompts went. This run processed both entries on the local simulator at `127.0.0.1`. A purchasing ticket that must stay in the EU can use either entry only when two places are in the EU: the host that serves the model, and the place that receives the prompt and produces the answer. An open-weight endpoint outside the EU fails that check. A vendor API fails it unless its processing region is in the EU. This run recorded neither region. A host in the EU does not repair np-01, np-02, np-05, np-19 or np-20.

The repeat did not put the open-weight p95 under the API p95, so the latency decision stands. What would change it is a human-graded sample where the open-weight policy answers stop contradicting the policy.

## Limits and next steps

This is a simulated run of 20 scripted prompts, plus one repeat of the same scripts. The repeat shows only the simulator's timer noise, a few milliseconds, not how GPT-4o or gpt-oss-20b would vary. It cannot say how those models would answer, or how their own tokenizers would bill the French prompts. The keyword scorer counts phrases, including phrases used to deny the right rule. `scores.csv` corrects five of those rows and leaves the other 35 to the scorer.

Next, keep the same client and re-run on 30 to 50 real helpdesk tickets, with a human score on every policy, drafting and urgency item. Record cached tokens from the usage field before applying the 0.1 cached-input price. Keep interactive tickets out of the batch API, and batch only the nightly classification.
