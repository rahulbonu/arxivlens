import os
import anthropic

_client: anthropic.Anthropic | None = None

SYSTEM_PROMPT = """You are a research assistant that answers questions strictly based on the provided paper excerpts.

Rules:
- Only use information from the provided excerpts.
- Cite sources by referencing [Chunk N] at the end of each relevant sentence.
- If the answer is not in the excerpts, say "I couldn't find that in the provided paper."
- Be concise and precise."""


def get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY environment variable not set")
        _client = anthropic.Anthropic(api_key=api_key)
    return _client


def build_context(chunks: list[dict]) -> str:
    parts = []
    for i, chunk in enumerate(chunks):
        parts.append(f"[Chunk {i + 1}] (paper: {chunk['paper_id']})\n{chunk['text']}")
    return "\n\n---\n\n".join(parts)


def answer_query(query: str, chunks: list[dict]) -> dict:
    context = build_context(chunks)
    user_message = f"Excerpts from the paper:\n\n{context}\n\nQuestion: {query}"

    client = get_client()
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    return {
        "answer": response.content[0].text,
        "chunks_used": chunks,
    }
