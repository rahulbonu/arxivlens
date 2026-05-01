from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from routes.upload import router as upload_router
from routes.query import router as query_router
from routes.papers import router as papers_router
from routes.ingest import router as ingest_router

load_dotenv()

app = FastAPI(title="ArxivLens API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(upload_router, prefix="/api")
app.include_router(query_router, prefix="/api")
app.include_router(papers_router, prefix="/api")
app.include_router(ingest_router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok"}
