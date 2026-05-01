import chromadb
from chromadb.config import Settings
from services.embedder import embed_texts, embed_query

_client: chromadb.ClientAPI | None = None
COLLECTION_NAME = "papers"


def get_client() -> chromadb.ClientAPI:
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(
            path="./chroma_db",
            settings=Settings(anonymized_telemetry=False),
        )
    return _client


def get_collection():
    return get_client().get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def upsert_chunks(chunks: list[dict], title: str = "", arxiv_id: str = "") -> None:
    collection = get_collection()
    texts = [c["text"] for c in chunks]
    embeddings = embed_texts(texts)
    collection.upsert(
        ids=[c["id"] for c in chunks],
        embeddings=embeddings,
        documents=texts,
        metadatas=[
            {
                "paper_id": c["paper_id"],
                "chunk_index": c["chunk_index"],
                "title": title or c["paper_id"],
                "arxiv_id": arxiv_id,
            }
            for c in chunks
        ],
    )


def search(query: str, paper_id: str | None = None, top_k: int = 5) -> list[dict]:
    collection = get_collection()
    where = {"paper_id": paper_id} if paper_id else None
    results = collection.query(
        query_embeddings=[embed_query(query)],
        n_results=top_k,
        where=where,
        include=["documents", "metadatas", "distances"],
    )
    chunks = []
    for doc, meta, dist in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0],
    ):
        chunks.append({
            "text": doc,
            "paper_id": meta["paper_id"],
            "chunk_index": meta["chunk_index"],
            "score": 1 - dist,
        })
    return chunks


def list_papers() -> list[dict]:
    collection = get_collection()
    results = collection.get(include=["metadatas"])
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
    collection = get_collection()
    collection.delete(where={"paper_id": paper_id})
