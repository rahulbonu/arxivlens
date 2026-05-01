from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.vector_store import search
from services.llm import answer_query

router = APIRouter()


class QueryRequest(BaseModel):
    question: str
    paper_id: str | None = None
    top_k: int = 5


@router.post("/query")
async def query_paper(req: QueryRequest):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    chunks = search(req.question, paper_id=req.paper_id, top_k=req.top_k)
    if not chunks:
        raise HTTPException(status_code=404, detail="No relevant content found")

    result = answer_query(req.question, chunks)
    return result
