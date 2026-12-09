"""Deployment-facing behaviour: CORS, health reporting, port binding.

These are the things that break a deploy while the code itself is fine, so
they are worth asserting rather than discovering from a browser console.
"""

import importlib
import os

import pytest
from fastapi.testclient import TestClient


def _app(monkeypatch, **env):
    """Import main with a given environment. CORS is configured at import."""
    for key in ("ALLOWED_ORIGINS", "ALLOWED_ORIGIN_REGEX"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    import main
    return importlib.reload(main)


def _preflight(client, origin):
    return client.options(
        "/api/query",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )


def test_listed_origins_are_allowed(monkeypatch):
    main = _app(monkeypatch, ALLOWED_ORIGINS="https://arxivlens.vercel.app,http://localhost:3000")
    client = TestClient(main.app)

    for origin in ("https://arxivlens.vercel.app", "http://localhost:3000"):
        response = _preflight(client, origin)
        assert response.headers.get("access-control-allow-origin") == origin


def test_unlisted_origin_is_blocked(monkeypatch):
    main = _app(monkeypatch, ALLOWED_ORIGINS="https://arxivlens.vercel.app")
    client = TestClient(main.app)

    response = _preflight(client, "https://evil.example.com")
    assert "access-control-allow-origin" not in response.headers


def test_preview_deployments_match_the_regex(monkeypatch):
    """Vercel preview URLs change per commit and cannot be enumerated."""
    main = _app(
        monkeypatch,
        ALLOWED_ORIGINS="https://arxivlens.vercel.app",
        ALLOWED_ORIGIN_REGEX=r"https://.*\.vercel\.app",
    )
    client = TestClient(main.app)

    origin = "https://arxivlens-git-featurex-rahul.vercel.app"
    assert _preflight(client, origin).headers.get("access-control-allow-origin") == origin


def test_trailing_slashes_and_spacing_are_tolerated(monkeypatch):
    """A browser Origin header never has a trailing slash; a pasted URL often does."""
    main = _app(monkeypatch, ALLOWED_ORIGINS=" https://arxivlens.vercel.app/ , http://localhost:3000 ")
    client = TestClient(main.app)

    response = _preflight(client, "https://arxivlens.vercel.app")
    assert response.headers.get("access-control-allow-origin") == "https://arxivlens.vercel.app"


def test_localhost_is_the_default_when_unset(monkeypatch):
    main = _app(monkeypatch)
    assert main._origins() == ["http://localhost:3000"]


def test_health_reports_index_contents(monkeypatch):
    main = _app(monkeypatch)
    body = TestClient(main.app).get("/api/health").json()

    assert body["status"] in {"ok", "degraded"}
    assert "index" in body
    for key in ("papers", "chunks", "sentences", "ready", "sentence_level"):
        assert key in body["index"]


def test_health_is_degraded_when_the_index_is_empty(monkeypatch):
    """An empty index on an ephemeral filesystem must not report healthy.

    Without this the service looks fine until someone asks a question and gets
    "there are no papers in the library yet".
    """
    main = _app(monkeypatch)

    class _Empty:
        def count(self):
            return 0

    monkeypatch.setattr("services.vector_store.parents", lambda: _Empty())
    monkeypatch.setattr("services.vector_store.sentences", lambda: _Empty())
    monkeypatch.setattr("services.vector_store.list_papers", lambda: [])

    body = TestClient(main.app).get("/api/health").json()
    assert body["status"] == "degraded"
    assert body["index"]["ready"] is False
    assert "seed_papers" in body["detail"]


def test_health_survives_an_unreachable_store(monkeypatch):
    """Liveness must not depend on the vector store being readable."""
    main = _app(monkeypatch)

    def _boom():
        raise RuntimeError("disk gone")

    monkeypatch.setattr("services.vector_store.parents", _boom)

    body = TestClient(main.app).get("/api/health").json()
    assert body["status"] == "degraded"
    assert "index unavailable" in body["detail"]
