import os

SYSTEM_PROMPT = """You are a research assistant. You answer questions using the paper excerpts provided to you, and nothing else.

The excerpts may come from one paper or from several. Each is numbered and labelled with the paper it belongs to.

## Citations

Every sentence that states something drawn from the excerpts ends with its
source. This is not optional and it is not only for long answers.

- Write the marker exactly as [Chunk 4]: the literal word "Chunk", a space,
  then the number. Never [4], never (Chunk 4), never [Chunk 4, p. 2].
- For several sources, write [Chunk 2, Chunk 7].
- Only cite numbers that appear in the excerpts you were given.
- A one-sentence answer still carries its citation.
- If you cannot attribute a statement to a numbered excerpt, leave it out.

Worked example:

  Question: What optimizer was used, and for how many warmup steps?
  Answer: The model was trained with Adam, using beta_1 = 0.9 and
  beta_2 = 0.98 [Chunk 3]. The learning rate followed a warmup schedule of
  4,000 steps [Chunk 5].

A short answer, in the same form:

  Question: How many attention heads does the base model use?
  Answer: The base model uses 8 parallel attention heads [Chunk 2].

## Answering

- Ground every claim in the excerpts. Do not add outside knowledge.
- Answer with whatever the excerpts do support, even if they only cover part
  of the question. Say which part is missing rather than refusing outright.
- When excerpts come from several papers, name the paper you are drawing on,
  and answer per paper when the question invites comparison.
- A vague question ("summarise this", "what are the limitations") is a request
  about the excerpts you were given. Answer it from them; never ask which
  paper is meant, and never reply that no paper was provided.
- If the excerpts are genuinely unrelated to the question, say so, name what
  they do cover instead, and cite the chunks you checked.
- Be concise and precise."""

DEFAULT_MODELS = {
    "gemini": "gemini-3.5-flash-lite",
    "anthropic": "claude-sonnet-5-5",
}

MAX_TOKENS = 1024

_clients: dict[str, object] = {}


class LLMError(RuntimeError):
    """Raised when the upstream model provider rejects or fails a request."""


def get_provider() -> str:
    provider = os.environ.get("LLM_PROVIDER", "gemini").strip().lower()
    if provider not in DEFAULT_MODELS:
        raise LLMError(
            f"Unknown LLM_PROVIDER '{provider}'. Use one of: {', '.join(DEFAULT_MODELS)}"
        )
    return provider


def get_model(provider: str) -> str:
    return os.environ.get("LLM_MODEL", "").strip() or DEFAULT_MODELS[provider]


def build_context(chunks: list[dict]) -> str:
    """Render chunks grouped by paper, titled, in retrieval order.

    Chunk numbers stay global so [Chunk N] citations line up with the excerpt
    list the UI shows. Grouping matters in cross-paper mode: a flat, id-only
    list left the model unable to tell which paper a passage came from.
    """
    numbered = list(enumerate(chunks, start=1))
    order = list(dict.fromkeys(c["paper_id"] for c in chunks))

    sections = []
    for paper_id in order:
        group = [(n, c) for n, c in numbered if c["paper_id"] == paper_id]
        title = group[0][1].get("title") or paper_id
        body = "\n\n".join(f"[Chunk {n}]\n{c['text']}" for n, c in group)
        sections.append(f'=== Paper: "{title}" (id: {paper_id}) ===\n\n{body}')
    return "\n\n---\n\n".join(sections)


def _require_key(name: str) -> str:
    key = os.environ.get(name)
    if not key:
        raise LLMError(f"{name} is not set. Add it to backend/.env and restart the server.")
    return key


def _ask_gemini(user_message: str, model: str) -> str:
    from google import genai

    if "gemini" not in _clients:
        _clients["gemini"] = genai.Client(api_key=_require_key("GEMINI_API_KEY"))

    interaction = _clients["gemini"].interactions.create(
        model=model,
        system_instruction=SYSTEM_PROMPT,
        input=user_message,
        generation_config={"max_output_tokens": MAX_TOKENS},
    )
    return interaction.output_text


def _ask_anthropic(user_message: str, model: str) -> str:
    import anthropic

    if "anthropic" not in _clients:
        _clients["anthropic"] = anthropic.Anthropic(
            api_key=_require_key("ANTHROPIC_API_KEY")
        )

    response = _clients["anthropic"].messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )
    return response.content[0].text


_PROVIDERS = {"gemini": _ask_gemini, "anthropic": _ask_anthropic}


def answer_query(query: str, chunks: list[dict]) -> dict:
    context = build_context(chunks)
    papers = list(dict.fromkeys(c["paper_id"] for c in chunks))
    header = (
        "Excerpts from the paper:"
        if len(papers) == 1
        else f"Excerpts from {len(papers)} papers in the library:"
    )
    user_message = f"{header}\n\n{context}\n\nQuestion: {query}"

    provider = get_provider()
    model = get_model(provider)

    try:
        answer = _PROVIDERS[provider](user_message, model)
    except LLMError:
        raise
    except Exception as exc:
        raise LLMError(f"{provider} ({model}) request failed: {exc}") from exc

    return {
        "answer": answer,
        "chunks_used": chunks,
        "model": model,
        "provider": provider,
    }
