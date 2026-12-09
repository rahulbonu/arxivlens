"""Rebuild the vector index with the current parsing settings.

Chunk boundaries and token budgets are baked into the stored vectors, so
changing them in services/pdf_parser.py has no effect on papers already
ingested. Run this after any such change, and to build the sentence level for
an index created before sentence-window retrieval existed.

Papers carrying an arxiv_id are re-fetched from arXiv. Uploaded PDFs are not
kept on disk, so their text is reconstructed from the stored chunks -- the
repeated span between consecutive chunks is detected rather than assumed, so
this works whatever overlap the index was built with.

Usage:
    source venv/bin/activate
    python reindex.py --dry-run          # report what would change
    python reindex.py                    # rebuild
    python reindex.py --only 1706_03762  # one paper
"""

import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from services.arxiv import fetch_pdf
from services.pdf_parser import build_units, extract_text
from services.vector_store import (
    delete_paper,
    list_papers,
    parents,
    sentence_count,
    upsert_units,
)

# Longest repeated span looked for when stitching stored chunks back together.
MAX_OVERLAP_WORDS = 400


def _overlap(left: list[str], right: list[str]) -> int:
    """Length of the longest suffix of `left` that is also a prefix of `right`."""
    limit = min(len(left), len(right), MAX_OVERLAP_WORDS)
    for size in range(limit, 0, -1):
        if left[-size:] == right[:size]:
            return size
    return 0


def stored_text(paper_id: str) -> str:
    """Reassemble a paper's text from its stored chunks, undoing any overlap."""
    got = parents().get(
        where={"paper_id": paper_id}, include=["documents", "metadatas"]
    )
    ordered = sorted(
        zip((m["chunk_index"] for m in got["metadatas"]), got["documents"]),
        key=lambda pair: pair[0],
    )

    words: list[str] = []
    for _, doc in ordered:
        part = doc.split()
        words.extend(part[_overlap(words, part):])
    return " ".join(words)


def rebuild(paper: dict, dry_run: bool) -> None:
    paper_id = paper["paper_id"]
    arxiv_id = paper.get("arxiv_id") or ""

    before_parents = len(
        parents().get(where={"paper_id": paper_id}, include=[])["ids"]
    )
    before_sentences = sentence_count(paper_id)

    if arxiv_id:
        source = f"arXiv {arxiv_id}"
        text = extract_text(fetch_pdf(arxiv_id))
    else:
        source = "stored chunks"
        text = stored_text(paper_id)

    units = build_units(text, paper_id)
    if not units["parents"]:
        print(f"  [skip]  {paper_id}: produced no chunks, leaving as is")
        return

    print(
        f"  {'[plan]' if dry_run else '[write]'} {paper_id}: "
        f"{before_parents} -> {len(units['parents'])} chunks, "
        f"{before_sentences} -> {len(units['sentences'])} sentences "
        f"(from {source})"
    )
    if dry_run:
        return

    delete_paper(paper_id)
    upsert_units(units, title=paper["title"], arxiv_id=arxiv_id)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="report the unit counts without writing")
    ap.add_argument("--only", action="append", default=[],
                    help="limit to this paper_id (repeatable)")
    args = ap.parse_args()

    papers = list_papers()
    if args.only:
        papers = [p for p in papers if p["paper_id"] in args.only]
    if not papers:
        print("Nothing to reindex.")
        return 0

    print(f"Reindexing {len(papers)} paper(s)"
          f"{' (dry run)' if args.dry_run else ''}…\n")
    failed = []
    for paper in papers:
        try:
            rebuild(paper, args.dry_run)
        except Exception as exc:
            print(f"  [error] {paper['paper_id']}: {exc}")
            failed.append(paper["paper_id"])

    print(f"\nDone. {len(papers) - len(failed)} succeeded, {len(failed)} failed.")
    if failed:
        print("Failed: " + ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
