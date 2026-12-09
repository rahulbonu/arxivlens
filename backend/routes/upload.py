from fastapi import APIRouter, UploadFile, File, HTTPException
from services.pdf_parser import parse_pdf
from services.vector_store import upsert_units, paper_exists
import re

router = APIRouter()


def _slugify(filename: str) -> str:
    name = filename.rsplit(".", 1)[0]
    return re.sub(r"[^a-z0-9_-]", "_", name.lower())[:64]


@router.post("/upload")
async def upload_paper(file: UploadFile = File(...)):
    if not file.filename or not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")

    paper_id = _slugify(file.filename)
    if paper_exists(paper_id):
        raise HTTPException(status_code=409, detail=f"Paper '{paper_id}' already ingested")

    contents = await file.read()
    if len(contents) == 0:
        raise HTTPException(status_code=400, detail="Empty file")

    units = parse_pdf(contents, paper_id)
    if not units["parents"]:
        raise HTTPException(status_code=422, detail="Could not extract text from PDF")

    title = file.filename.rsplit(".", 1)[0].replace("_", " ").replace("-", " ").title()
    counts = upsert_units(units, title=title)

    return {
        "paper_id": paper_id,
        "title": title,
        "chunks_ingested": counts["parents"],
        "sentences_ingested": counts["sentences"],
    }
