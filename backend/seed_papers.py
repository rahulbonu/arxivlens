"""
Run once to pre-load seminal GenAI papers into ChromaDB.

Usage:
    source venv/bin/activate
    python seed_papers.py
"""

import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from services.arxiv import fetch_metadata, fetch_pdf, _clean_arxiv_id
from services.pdf_parser import parse_pdf
from services.vector_store import upsert_units, paper_exists
import re

PAPERS = [
    "1706.03762",  # Attention Is All You Need
    "2005.11401",  # RAG: Retrieval-Augmented Generation
    "2201.11903",  # Chain-of-Thought Prompting
    "2210.03629",  # ReAct: Reason + Act
    "2212.08073",  # Constitutional AI (Anthropic)
    "2106.09685",  # LoRA: Low-Rank Adaptation
    "2203.02155",  # InstructGPT
    "2302.13971",  # LLaMA
    "2005.14165",  # GPT-3: Few-Shot Learners
    "1810.04805",  # BERT
]


def _to_paper_id(arxiv_id: str) -> str:
    return re.sub(r"[^a-z0-9_-]", "_", arxiv_id.lower())


def seed(arxiv_id: str) -> None:
    arxiv_id = _clean_arxiv_id(arxiv_id)
    paper_id = _to_paper_id(arxiv_id)

    if paper_exists(paper_id):
        print(f"  [skip]  {arxiv_id} — already ingested")
        return

    print(f"  [fetch] {arxiv_id} — fetching metadata…")
    meta = fetch_metadata(arxiv_id)
    print(f"          title: {meta['title']}")

    print(f"  [pdf]   downloading…")
    pdf_bytes = fetch_pdf(arxiv_id)

    print(f"  [chunk] parsing and embedding…")
    units = parse_pdf(pdf_bytes, paper_id)
    counts = upsert_units(units, title=meta["title"], arxiv_id=arxiv_id)
    print(f"  [done]  {counts['parents']} chunks, "
          f"{counts['sentences']} sentences stored\n")


if __name__ == "__main__":
    print(f"Seeding {len(PAPERS)} papers into ChromaDB…\n")
    for pid in PAPERS:
        try:
            seed(pid)
        except Exception as e:
            print(f"  [error] {pid}: {e}\n")
    print("Done.")
