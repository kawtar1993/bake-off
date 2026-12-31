"""Run every prompt on every model and collect one ResultRow per (prompt, model).

TODO: implement run_bakeoff.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from bakeoff.client import CallError, ChatClient
from bakeoff.config import BakeoffConfig, Prompt, resolve_api_key, resolve_base_url
from bakeoff.metrics import ResultRow, cost_usd
from bakeoff.scoring import score_answer

ClientFactory = Callable[..., ChatClient]


def run_bakeoff(
    prompts: Sequence[Prompt],
    config: BakeoffConfig,
    *,
    manual_scores: Mapping[tuple[str, str], int] | None = None,
    client_factory: ClientFactory = ChatClient,
) -> list[ResultRow]:
    """Rows are ordered by prompt (file order), then by model (models.yaml order).

    - one client per model (resolve_base_url / resolve_api_key from bakeoff.config, defaults.timeout_s,
      defaults.max_attempts, the model's headers);
    - request params = defaults.params overridden by the model's params;
    - a CallError becomes a status="error" row (no score, zero tokens and cost) - never a crash;
    - quality_score = manual score if present, else bakeoff.scoring.score_answer(answer, prompt.rubric).
    """
    result_rows: list[ResultRow] = []
    defaults = config.defaults
    clients: dict[str, ChatClient] = {}
    for prompt in prompts:
      for model in config.models:
        model_id=model.id
        if model_id not in clients:
            clients[model_id] = client_factory(base_url=resolve_base_url(model),
                                    api_key=resolve_api_key(model),
                                    timeout_s=defaults.timeout_s,
                                    max_attempts=defaults.max_attempts,
                                    headers=model.headers)
        client = clients[model_id]
        params = {**defaults.params, **model.params}
        prices = model.prices_usd_per_mtok
        prompt_id=prompt.id
        try:
          response = client.chat(model.model, prompt.prompt, params)
          answer = response.content
          key = (prompt_id, model_id)
          input_tokens = response.input_tokens
          output_tokens = response.output_tokens
          score = (
              manual_scores[key]
              if manual_scores is not None and key in manual_scores
              else score_answer(answer, prompt.rubric)
          )
          result_rows.append(ResultRow(prompt_id=prompt_id,
                            category=prompt.category,
                            model_id=model_id,
                            status="ok",
                            latency_ms=response.latency_ms,
                            input_tokens=input_tokens,
                            output_tokens=output_tokens,
                            cost_usd=cost_usd(input_tokens,output_tokens,prices),
                            quality_score=score,
                            attempts=response.attempts,
                            answer=answer,
                            error=None))
        except CallError as exc:
          result_rows.append(ResultRow(
              prompt_id=prompt_id, category=prompt.category, model_id=model_id,
              status="error",
              latency_ms=exc.latency_ms, input_tokens=0, output_tokens=0, cost_usd=0.0,
              quality_score=None,
              attempts=getattr(exc, "attempts", 0),
              answer="", error=str(exc)[:500],
          ))

    return result_rows
