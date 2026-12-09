from sentence_transformers import SentenceTransformer

_model: SentenceTransformer | None = None


def get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model


def embed_texts(texts: list[str]) -> list[list[float]]:
    model = get_model()
    embeddings = model.encode(texts, show_progress_bar=False)
    return embeddings.tolist()


def embed_query(query: str) -> list[float]:
    return embed_texts([query])[0]


def max_tokens() -> int:
    """The model's hard input limit, in word pieces. Longer text is truncated."""
    return get_model().max_seq_length


def token_lengths(words: list[str]) -> list[int]:
    """Word-piece count for each word, used to pack chunks within the limit.

    Tokenising words in isolation can undercount slightly versus tokenising the
    joined text, so callers should leave headroom below `max_tokens()`.
    """
    tokenizer = get_model().tokenizer
    return [len(tokenizer.tokenize(w)) for w in words]
