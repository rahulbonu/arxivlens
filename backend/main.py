import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from routes.upload import router as upload_router
from routes.query import router as query_router
from routes.papers import router as papers_router
from routes.ingest import router as ingest_router

load_dotenv()

app = FastAPI(title="ArxivLens API")


def _origins() -> list[str]:
    """Browser origins allowed to call this API.

    Hardcoding localhost meant any deployed frontend was refused by the
    browser with an opaque "Failed to fetch". Set ALLOWED_ORIGINS to a
    comma-separated list of exact origins, e.g.

        ALLOWED_ORIGINS=https://arxivlens.vercel.app,http://localhost:3000
    """
    raw = os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000")
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


# Preview deployments get a fresh hostname per commit, so they cannot be
# enumerated. Set ALLOWED_ORIGIN_REGEX to admit them, e.g.
#   ALLOWED_ORIGIN_REGEX=https://.*\\.vercel\\.app
_origin_regex = os.environ.get("ALLOWED_ORIGIN_REGEX") or None

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins(),
    allow_origin_regex=_origin_regex,
    # No cookies or auth headers are sent, and credentialed requests cannot use
    # a wildcard or regex origin, so this stays off deliberately.
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(upload_router, prefix="/api")
app.include_router(query_router, prefix="/api")
app.include_router(papers_router, prefix="/api")
app.include_router(ingest_router, prefix="/api")


@app.get("/api/health")
def health():
    """Liveness plus whether the index actually came up with its content.

    A deploy on an ephemeral filesystem starts healthy but empty, which looks
    identical to a working service until someone asks a question. Reporting
    the counts here makes that visible from one request.
    """
    report: dict = {"status": "ok"}

    try:
        from services.retrievers import DEFAULT_STRATEGY, available
        from services.vector_store import list_papers, parents, sentences

        papers = list_papers()
        parent_count = parents().count()
        sentence_count = sentences().count()

        report["index"] = {
            "papers": len(papers),
            "chunks": parent_count,
            "sentences": sentence_count,
            "ready": parent_count > 0,
            "sentence_level": sentence_count > 0,
        }
        report["retrieval"] = {
            "default": DEFAULT_STRATEGY,
            "available": available(),
        }
        if parent_count == 0:
            report["status"] = "degraded"
            report["detail"] = (
                "The index is empty. Run seed_papers.py, or set SEED_ON_BOOT=1 "
                "if this host has an ephemeral filesystem."
            )
    except Exception as exc:  # the service is up even if the store is not
        report["status"] = "degraded"
        report["detail"] = f"index unavailable: {exc}"

    return report
