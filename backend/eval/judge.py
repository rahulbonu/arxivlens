"""Optional LLM-as-judge scoring for groundedness and correctness.

Deterministic checks in metrics.py cover what can be verified mechanically --
required terms present, citations in range, abstention on the unanswerable.
A judge is only worth its cost and variance for what those cannot see: whether
the answer is actually supported by the excerpts it cites.

The judge is given the excerpts and asked to score against them alone, so it
grades grounding rather than its own world knowledge. Agreement with a human
spot-check should be reported alongside any judged number -- a judge is an
instrument, and an uncalibrated instrument is not evidence.
"""

import json
import re

from services.llm import LLMError, get_model, get_provider, _PROVIDERS

RUBRIC = """You grade a research assistant's answer against the excerpts it was given.

Score two things from 1 to 5:

faithfulness -- is every claim supported by the excerpts?
  5 fully supported; 3 mostly supported with one unsupported detail;
  1 largely unsupported or contradicted.

correctness -- does the answer address the question correctly?
  5 correct and complete; 3 partially correct or incomplete;
  1 wrong or non-responsive.

If the question cannot be answered from the excerpts, a clear refusal scores 5
on both. A confident fabrication scores 1.

Reply with JSON only: {"faithfulness": n, "correctness": n, "reason": "one sentence"}"""


def _extract_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"no JSON in judge reply: {text[:160]}")
    return json.loads(match.group(0))


def judge(question: str, answer: str, excerpts: list[dict]) -> dict:
    context = "\n\n".join(
        f"[Chunk {i}] {c['text']}" for i, c in enumerate(excerpts, 1)
    )
    message = (
        f"Excerpts:\n\n{context}\n\n"
        f"Question: {question}\n\nAnswer under review:\n{answer}"
    )

    provider = get_provider()
    model = get_model(provider)
    try:
        raw = _PROVIDERS[provider](f"{RUBRIC}\n\n{message}", model)
        verdict = _extract_json(raw)
    except (LLMError, ValueError, json.JSONDecodeError) as exc:
        return {"faithfulness": None, "correctness": None, "reason": f"judge failed: {exc}"}

    def clamp(value):
        try:
            return max(1, min(5, int(value)))
        except (TypeError, ValueError):
            return None

    return {
        "faithfulness": clamp(verdict.get("faithfulness")),
        "correctness": clamp(verdict.get("correctness")),
        "reason": str(verdict.get("reason", ""))[:300],
    }
