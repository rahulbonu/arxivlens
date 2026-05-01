from fastapi import APIRouter, HTTPException
from services.vector_store import list_papers, paper_exists, delete_paper

router = APIRouter()


@router.get("/papers")
async def get_papers():
    return {"papers": list_papers()}


@router.delete("/papers/{paper_id}")
async def remove_paper(paper_id: str):
    if not paper_exists(paper_id):
        raise HTTPException(status_code=404, detail=f"Paper '{paper_id}' not found")
    delete_paper(paper_id)
    return {"deleted": paper_id}
