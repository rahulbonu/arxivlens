from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.arxiv import fetch_metadata, fetch_pdf, _clean_arxiv_id
from services.pdf_parser import parse_pdf
from services.vector_store import upsert_units, paper_exists
import re

router = APIRouter()


def _to_paper_id(arxiv_id: str) -> str:
    return re.sub(r"[^a-z0-9_-]", "_", arxiv_id.lower())


class IngestRequest(BaseModel):
    arxiv_id: str


@router.post("/ingest-arxiv")
async def ingest_arxiv(req: IngestRequest):
    arxiv_id = _clean_arxiv_id(req.arxiv_id)
    paper_id = _to_paper_id(arxiv_id)

    if paper_exists(paper_id):
        raise HTTPException(status_code=409, detail=f"Paper '{arxiv_id}' already ingested")

    try:
        meta = fetch_metadata(arxiv_id)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Could not fetch arXiv metadata: {e}")

    try:
        pdf_bytes = fetch_pdf(arxiv_id)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Could not download PDF: {e}")

    units = parse_pdf(pdf_bytes, paper_id)
    if not units["parents"]:
        raise HTTPException(status_code=422, detail="Could not extract text from PDF")

    counts = upsert_units(units, title=meta["title"], arxiv_id=arxiv_id)

    return {
        "paper_id": paper_id,
        "arxiv_id": arxiv_id,
        "title": meta["title"],
        "chunks_ingested": counts["parents"],
        "sentences_ingested": counts["sentences"],
    }
