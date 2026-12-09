"""Persistence for the two index levels, and the baseline retriever.

Two Chroma collections are kept in step:

    papers           -- parent chunks, the synthesis unit
    paper_sentences  -- sentences, the precise retrieval unit

Retrieval strategies live in services/retrievers.py and are built from the
primitives here.
"""

import math

import chromadb
from chromadb.config import Settings
from services.embedder import embed_texts, embed_query

_client: chromadb.ClientAPI | None = None

PARENT_COLLECTION = "papers"
SENTENCE_COLLECTION = "paper_sentences"

# Older name, kept so existing imports keep working.
COLLECTION_NAME = PARENT_COLLECTION


def get_client() -> chromadb.ClientAPI:
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(
            path="./chroma_db",
            settings=Settings(anonymized_telemetry=False),
        )
    return _client


def get_collection(name: str = PARENT_COLLECTION):
    return get_client().get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"},
    )


def parents() -> object:
    return get_collection(PARENT_COLLECTION)


def sentences() -> object:
    return get_collection(SENTENCE_COLLECTION)


# --------------------------------------------------------------------------- #
# Writing
# --------------------------------------------------------------------------- #

def upsert_units(units: dict[str, list[dict]], title: str = "", arxiv_id: str = "") -> dict:
    """Write both index levels for one paper.

    `units` is the output of pdf_parser.build_units.
    """
    parent_records = units.get("parents", [])
    sentence_records = units.get("sentences", [])

    if parent_records:
        texts = [p["text"] for p in parent_records]
        parents().upsert(
            ids=[p["id"] for p in parent_records],
            embeddings=embed_texts(texts),
            documents=texts,
            metadatas=[
                {
                    "paper_id": p["paper_id"],
                    "chunk_index": p["chunk_index"],
                    "sent_start": p["sent_start"],
                    "sent_end": p["sent_end"],
                    "title": title or p["paper_id"],
                    "arxiv_id": arxiv_id,
                }
                for p in parent_records
            ],
        )

    if sentence_records:
        texts = [s["text"] for s in sentence_records]
        sentences().upsert(
            ids=[s["id"] for s in sentence_records],
            embeddings=embed_texts(texts),
            documents=texts,
            metadatas=[
                {
                    "paper_id": s["paper_id"],
                    "sent_index": s["sent_index"],
                    "parent_index": s["parent_index"],
                    "title": title or s["paper_id"],
                    "arxiv_id": arxiv_id,
                }
                for s in sentence_records
            ],
        )

    return {"parents": len(parent_records), "sentences": len(sentence_records)}


def upsert_chunks(chunks: list[dict], title: str = "", arxiv_id: str = "") -> None:
    """Write parent chunks only. Retained for callers that index one level."""
    upsert_units({"parents": chunks, "sentences": []}, title=title, arxiv_id=arxiv_id)


# --------------------------------------------------------------------------- #
# Reading
# --------------------------------------------------------------------------- #

def _row(doc: str, meta: dict, score: float | None) -> dict:
    """Normalise a stored record into the shape the API and prompt expect."""
    row = {
        "text": doc,
        "paper_id": meta["paper_id"],
        "title": meta.get("title") or meta["paper_id"],
        "score": score,
    }
    for key in ("chunk_index", "sent_index", "parent_index", "sent_start", "sent_end"):
        if key in meta:
            row[key] = meta[key]
    return row


def _query(collection, embedding: list[float], where: dict | None, n_results: int) -> list[dict]:
    if n_results <= 0:
        return []
    results = collection.query(
        query_embeddings=[embedding],
        n_results=n_results,
        where=where,
        include=["documents", "metadatas", "distances"],
    )
    return [
        _row(doc, meta, 1 - dist)
        for doc, meta, dist in zip(
            results["documents"][0], results["metadatas"][0], results["distances"][0]
        )
    ]


def query_parents(embedding: list[float], paper_id: str | None, n_results: int) -> list[dict]:
    where = {"paper_id": paper_id} if paper_id else None
    return _query(parents(), embedding, where, n_results)


def query_sentences(embedding: list[float], paper_id: str | None, n_results: int) -> list[dict]:
    where = {"paper_id": paper_id} if paper_id else None
    return _query(sentences(), embedding, where, n_results)


def fetch_sentence_span(paper_id: str, start: int, end: int) -> list[dict]:
    """Sentences [start, end) of one paper, in order. Out-of-range ids are skipped."""
    if end <= start:
        return []
    got = sentences().get(
        ids=[f"{paper_id}_sent_{i}" for i in range(max(start, 0), end)],
        include=["documents", "metadatas"],
    )
    rows = [_row(d, m, None) for d, m in zip(got["documents"], got["metadatas"])]
    return sorted(rows, key=lambda r: r["sent_index"])


def fetch_parents(paper_id: str, indices: list[int]) -> list[dict]:
    """Specific parent chunks of one paper, in the order requested."""
    if not indices:
        return []
    got = parents().get(
        ids=[f"{paper_id}_chunk_{i}" for i in indices],
        include=["documents", "metadatas"],
    )
    by_index = {
        m["chunk_index"]: _row(d, m, None)
        for d, m in zip(got["documents"], got["metadatas"])
    }
    return [by_index[i] for i in indices if i in by_index]


def sentence_count(paper_id: str) -> int:
    return len(sentences().get(where={"paper_id": paper_id}, include=[])["ids"])


def has_sentence_index() -> bool:
    """Whether the sentence level has been built. False on a pre-upgrade index."""
    return sentences().count() > 0


# --------------------------------------------------------------------------- #
# Abstracts
# --------------------------------------------------------------------------- #

def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def heads(paper_ids: list[str], embedding: list[float]) -> list[dict]:
    """The opening parent chunk (title and abstract) of each given paper.

    Scored against the query like any other result, so the UI can show why the
    excerpt is there even though it was fetched by id rather than by search.
    """
    if not paper_ids:
        return []
    results = parents().get(
        ids=[f"{pid}_chunk_0" for pid in paper_ids],
        include=["documents", "metadatas", "embeddings"],
    )
    return [
        _row(doc, meta, _cosine(embedding, list(emb)))
        for doc, meta, emb in zip(
            results["documents"], results["metadatas"], results["embeddings"]
        )
    ]


# Older name, kept so existing imports keep working.
def _heads(paper_ids: list[str], embedding: list[float]) -> list[dict]:
    return heads(paper_ids, embedding)


def search(
    query: str,
    paper_id: str | None = None,
    top_k: int = 5,
    include_head: bool = False,
) -> list[dict]:
    """Baseline retrieval: one dense search over parent chunks.

    Kept as the control the other strategies are measured against.
    """
    from services.retrievers import retrieve

    return retrieve(
        query,
        strategy="baseline",
        paper_id=paper_id,
        top_k=top_k,
        include_head=include_head,
    )


# --------------------------------------------------------------------------- #
# Library
# --------------------------------------------------------------------------- #

def list_papers() -> list[dict]:
    results = parents().get(include=["metadatas"])
    seen: set[str] = set()
    papers = []
    for meta in results["metadatas"]:
        pid = meta["paper_id"]
        if pid not in seen:
            seen.add(pid)
            papers.append({
                "paper_id": pid,
                "title": meta.get("title") or pid,
                "arxiv_id": meta.get("arxiv_id") or "",
            })
    return papers


def paper_exists(paper_id: str) -> bool:
    return any(p["paper_id"] == paper_id for p in list_papers())


def delete_paper(paper_id: str) -> None:
    """Remove a paper from both index levels."""
    parents().delete(where={"paper_id": paper_id})
    sentences().delete(where={"paper_id": paper_id})
