"""Pluggable retrieval strategies.

All strategies share one query embedding and one index; they differ in the unit
they search and the unit they return.

    baseline         Dense search over parent chunks. One unit for both
                     retrieval and synthesis -- the control.

    sentence_window  Dense search over sentences, then expand each hit to its
                     surrounding sentences. Embeddings stay topically pure
                     while the model still receives connected prose. This is
                     the fix for the tension the baseline cannot escape: a
                     chunk large enough to synthesise from is too large to
                     embed precisely.

    auto_merging     Dense search over sentences, then promote a parent chunk
                     wholesale when enough of its sentences hit. Scattered
                     matches stay narrow; concentrated matches return the
                     whole passage, so a question answered by one dense
                     paragraph gets that paragraph intact.

    parent           Dense search over sentences, returning the containing
                     parent for every hit. Auto-merging with a threshold of
                     one -- useful as an ablation.

Windows and promoted parents are reconciled against each other so no sentence
is sent to the model twice, and results are capped by a token budget rather
than a unit count, since a merged window has no fixed size.
"""

import os

from services.embedder import embed_query, token_lengths
from services.vector_store import (
    fetch_parents,
    fetch_sentence_span,
    heads,
    has_sentence_index,
    query_parents,
    query_sentences,
)

# Sentences of context kept either side of a hit.
WINDOW_SENTENCES = int(os.environ.get("WINDOW_SENTENCES", "3"))

# Distinct sentence hits inside one parent before it is promoted whole.
MERGE_THRESHOLD = int(os.environ.get("MERGE_THRESHOLD", "3"))

# Ceiling on retrieved context handed to the model. A merged window has no
# fixed size, so capping units would not bound the prompt.
MAX_CONTEXT_TOKENS = int(os.environ.get("MAX_CONTEXT_TOKENS", "3500"))

DEFAULT_STRATEGY = os.environ.get("RETRIEVER", "sentence_window")


class UnknownStrategy(ValueError):
    pass


def _token_count(text: str) -> int:
    return token_lengths([text])[0]


def _runs(indices: set[int]) -> list[tuple[int, int]]:
    """Collapse a set of sentence indices into contiguous [start, end) runs."""
    runs: list[tuple[int, int]] = []
    for i in sorted(indices):
        if runs and i == runs[-1][1]:
            runs[-1] = (runs[-1][0], i + 1)
        else:
            runs.append((i, i + 1))
    return runs


def _passage(paper_id: str, start: int, end: int, score: float) -> dict | None:
    """Materialise sentences [start, end) of one paper as a single excerpt."""
    span = fetch_sentence_span(paper_id, start, end)
    if not span:
        return None
    first = span[0]
    return {
        "text": " ".join(s["text"] for s in span),
        "paper_id": paper_id,
        "title": first["title"],
        # Cite by the parent the passage opens in, so citations stay locatable.
        "chunk_index": first.get("parent_index", 0),
        "score": score,
        "unit": "window",
        "sent_start": span[0]["sent_index"],
        "sent_end": span[-1]["sent_index"] + 1,
        "n_sentences": len(span),
    }


def _budgeted(rows: list[dict]) -> list[dict]:
    """Take rows by descending score until the context budget is spent."""
    kept: list[dict] = []
    spent = 0
    for row in sorted(rows, key=lambda r: r["score"] or 0.0, reverse=True):
        cost = _token_count(row["text"])
        if kept and spent + cost > MAX_CONTEXT_TOKENS:
            continue
        kept.append(row)
        spent += cost
    return kept


# --------------------------------------------------------------------------- #
# Strategies
# --------------------------------------------------------------------------- #

def _baseline(embedding, paper_id, top_k) -> tuple[list[dict], dict]:
    rows = query_parents(embedding, paper_id, top_k)
    for row in rows:
        row["unit"] = "parent"
    return rows, {"sentence_hits": 0, "parents_promoted": 0, "windows": 0}


def _from_sentence_hits(hits: list[dict], merge_threshold: int | None) -> tuple[list[dict], dict]:
    """Turn sentence hits into passages, promoting dense parents when asked.

    `merge_threshold` of None disables promotion (pure sentence windows).
    """
    by_paper: dict[str, list[dict]] = {}
    for hit in hits:
        by_paper.setdefault(hit["paper_id"], []).append(hit)

    rows: list[dict] = []
    promoted = 0
    windowed = 0

    for paper_id, paper_hits in by_paper.items():
        best: dict[int, float] = {}
        for hit in paper_hits:
            idx = hit["sent_index"]
            best[idx] = max(best.get(idx, 0.0), hit["score"] or 0.0)

        # Which parents are dense enough to return whole?
        parent_hits: dict[int, list[float]] = {}
        for hit in paper_hits:
            parent_hits.setdefault(hit["parent_index"], []).append(hit["score"] or 0.0)

        promote = (
            {p for p, scores in parent_hits.items() if len(scores) >= merge_threshold}
            if merge_threshold is not None
            else set()
        )

        covered: set[int] = set()
        for parent in sorted(promote):
            fetched = fetch_parents(paper_id, [parent])
            if not fetched:
                continue
            row = fetched[0]
            row["score"] = max(parent_hits[parent])
            row["unit"] = "parent"
            row["n_sentences"] = row.get("sent_end", 0) - row.get("sent_start", 0)
            rows.append(row)
            promoted += 1
            covered.update(range(row.get("sent_start", 0), row.get("sent_end", 0)))

        # Remaining hits become windows over the sentences not already covered.
        wanted: set[int] = set()
        for idx in best:
            if idx in covered:
                continue
            wanted.update(
                range(max(idx - WINDOW_SENTENCES, 0), idx + WINDOW_SENTENCES + 1)
            )
        wanted -= covered

        for start, end in _runs(wanted):
            score = max(
                (s for i, s in best.items() if start <= i < end),
                default=0.0,
            )
            passage = _passage(paper_id, start, end, score)
            if passage:
                rows.append(passage)
                windowed += 1

    stats = {
        "sentence_hits": len(hits),
        "parents_promoted": promoted,
        "windows": windowed,
    }
    return rows, stats


def _sentence_window(embedding, paper_id, top_k) -> tuple[list[dict], dict]:
    hits = query_sentences(embedding, paper_id, top_k)
    return _from_sentence_hits(hits, merge_threshold=None)


def _auto_merging(embedding, paper_id, top_k) -> tuple[list[dict], dict]:
    # Over-fetch: promotion needs several sentences of the same parent to hit.
    hits = query_sentences(embedding, paper_id, top_k * 2)
    return _from_sentence_hits(hits, merge_threshold=MERGE_THRESHOLD)


def _parent(embedding, paper_id, top_k) -> tuple[list[dict], dict]:
    hits = query_sentences(embedding, paper_id, top_k)
    return _from_sentence_hits(hits, merge_threshold=1)


STRATEGIES = {
    "baseline": _baseline,
    "sentence_window": _sentence_window,
    "auto_merging": _auto_merging,
    "parent": _parent,
}

SENTENCE_LEVEL = {"sentence_window", "auto_merging", "parent"}


def available() -> list[str]:
    """Strategies usable against the index as it currently stands."""
    if has_sentence_index():
        return list(STRATEGIES)
    return ["baseline"]


def retrieve_with_stats(
    query: str,
    strategy: str | None = None,
    paper_id: str | None = None,
    top_k: int = 24,
    include_head: bool = False,
) -> dict:
    strategy = strategy or DEFAULT_STRATEGY
    if strategy not in STRATEGIES:
        raise UnknownStrategy(
            f"Unknown retrieval strategy '{strategy}'. "
            f"Use one of: {', '.join(STRATEGIES)}"
        )

    # A pre-upgrade index has no sentence level; fall back rather than fail.
    fell_back = False
    if strategy in SENTENCE_LEVEL and not has_sentence_index():
        strategy, fell_back = "baseline", True

    embedding = embed_query(query)
    rows, stats = STRATEGIES[strategy](embedding, paper_id, top_k)
    rows = _budgeted(rows)

    if include_head:
        wanted = (
            [paper_id]
            if paper_id
            else list(dict.fromkeys(r["paper_id"] for r in rows))
        )
        have = {
            r["paper_id"]
            for r in rows
            if r.get("chunk_index") == 0 and r.get("sent_start", 0) == 0
        }
        missing = [p for p in wanted if p and p not in have]
        rows = heads(missing, embedding) + rows

    stats.update({
        "strategy": strategy,
        "fell_back_to_baseline": fell_back,
        "excerpts": len(rows),
        "context_tokens": sum(_token_count(r["text"]) for r in rows),
    })
    return {"chunks": rows, "stats": stats}


def retrieve(
    query: str,
    strategy: str | None = None,
    paper_id: str | None = None,
    top_k: int = 24,
    include_head: bool = False,
) -> list[dict]:
    return retrieve_with_stats(
        query,
        strategy=strategy,
        paper_id=paper_id,
        top_k=top_k,
        include_head=include_head,
    )["chunks"]
