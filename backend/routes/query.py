from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.vector_store import list_papers
from services.retrievers import (
    DEFAULT_STRATEGY,
    UnknownStrategy,
    available,
    retrieve_with_stats,
)
from services.llm import answer_query, LLMError

router = APIRouter()


class QueryRequest(BaseModel):
    question: str
    paper_id: str | None = None
    # For sentence-level strategies this is the number of seed sentence hits,
    # not the number of excerpts: adjacent hits merge into one passage, and a
    # token budget caps the context either way.
    top_k: int = 24
    strategy: str | None = None


def _nothing_to_search(paper_id: str | None) -> str:
    if not list_papers():
        return (
            "There are no papers in the library yet, so there is nothing to "
            "search. Upload a PDF or ingest an arXiv ID first."
        )
    if paper_id:
        return (
            f"I have no indexed content for '{paper_id}'. It may have been "
            "deleted, or its text could not be extracted. Try re-ingesting it, "
            "or pick another paper from the library."
        )
    return "I could not retrieve any excerpts for that question."


@router.post("/query")
async def query_paper(req: QueryRequest):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    try:
        retrieved = retrieve_with_stats(
            req.question,
            strategy=req.strategy,
            paper_id=req.paper_id,
            top_k=req.top_k,
            include_head=True,
        )
    except UnknownStrategy as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    chunks, stats = retrieved["chunks"], retrieved["stats"]
    if not chunks:
        # An empty index, or a paper_id the index no longer holds. Answer in the
        # chat rather than raising, so the user gets a usable message instead of
        # a bare "Error: ..." bubble.
        return {
            "answer": _nothing_to_search(req.paper_id),
            "chunks_used": [],
            "model": None,
            "provider": None,
            "retrieval": stats,
        }

    try:
        result = answer_query(req.question, chunks)
    except LLMError as exc:
        # Surface provider failures as a normal HTTP error so the CORS middleware
        # still attaches its headers and the browser can read the message.
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    result["retrieval"] = stats
    return result


@router.get("/retrievers")
async def get_retrievers():
    """Strategies the current index supports, for the UI selector and eval runs."""
    return {"strategies": available(), "default": DEFAULT_STRATEGY}
