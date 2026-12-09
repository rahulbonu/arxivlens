"""Resolve question locators into frozen gold sentence labels.

Separating label construction from scoring matters: if evaluation matched a
regex against retrieved text at scoring time, a strategy could be rewarded for
returning a sentence that merely looks like the answer, and the labels would
silently change whenever a pattern was edited. Instead each locator is
resolved once, against the whole corpus, into explicit sentence ids written
back into questions.json -- auditable, reviewable, and stable across runs.

A locator that matches nothing, or matches too much to be a precise label, is
reported as a problem rather than quietly accepted.

Usage:
    python -m eval.build_gold            # resolve and write
    python -m eval.build_gold --check    # fail if labels are stale or broken
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.vector_store import sentences

QUESTIONS_PATH = Path(__file__).parent / "questions.json"

# A locator matching more than this is too vague to be a precise gold label.
MAX_GOLD_PER_LOCATOR = 12


def load_corpus() -> dict[str, list[tuple[int, str]]]:
    got = sentences().get(include=["documents", "metadatas"])
    corpus: dict[str, list[tuple[int, str]]] = {}
    for doc, meta in zip(got["documents"], got["metadatas"]):
        corpus.setdefault(meta["paper_id"], []).append((meta["sent_index"], doc))
    for rows in corpus.values():
        rows.sort()
    return corpus


def resolve(question: dict, corpus: dict) -> tuple[list[str], list[str]]:
    """Return (gold sentence ids, problems) for one question."""
    gold: list[str] = []
    problems: list[str] = []

    for locator in question.get("locators", []):
        paper_id = locator["paper_id"]
        pattern = locator["pattern"]
        if paper_id not in corpus:
            problems.append(f"paper '{paper_id}' is not in the index")
            continue

        regex = re.compile(pattern, re.IGNORECASE)
        matched = [idx for idx, text in corpus[paper_id] if regex.search(text)]

        if not matched:
            problems.append(f"no sentence matches /{pattern}/ in {paper_id}")
            continue
        if len(matched) > MAX_GOLD_PER_LOCATOR:
            problems.append(
                f"/{pattern}/ matches {len(matched)} sentences in {paper_id} "
                f"(limit {MAX_GOLD_PER_LOCATOR}); tighten it"
            )
            continue

        gold.extend(f"{paper_id}_sent_{idx}" for idx in matched)

    if question["type"] == "unanswerable" and gold:
        problems.append("an unanswerable question must resolve to no gold labels")

    if question["type"] != "unanswerable" and not gold and not problems:
        problems.append("no gold labels and no locators given")

    return list(dict.fromkeys(gold)), problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="verify labels resolve and are current; write nothing")
    args = ap.parse_args()

    data = json.loads(QUESTIONS_PATH.read_text())
    corpus = load_corpus()
    if not corpus:
        print("The sentence index is empty. Run reindex.py first.")
        return 1

    total_gold = 0
    broken: list[tuple[str, list[str]]] = []
    stale: list[str] = []

    for question in data["questions"]:
        gold, problems = resolve(question, corpus)
        if problems:
            broken.append((question["id"], problems))
        if gold != question.get("gold_sentences", []):
            stale.append(question["id"])
        question["gold_sentences"] = gold
        total_gold += len(gold)

    labelled = sum(1 for q in data["questions"] if q["gold_sentences"])
    print(f"{len(data['questions'])} questions, {labelled} labelled, "
          f"{total_gold} gold sentences")

    if broken:
        print(f"\n{len(broken)} question(s) need attention:")
        for qid, problems in broken:
            for problem in problems:
                print(f"  [{qid}] {problem}")

    if args.check:
        if stale:
            print(f"\nLabels are stale for: {', '.join(stale)}")
            print("Run `python -m eval.build_gold` to refresh them.")
        return 1 if (broken or stale) else 0

    QUESTIONS_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(f"\nWrote labels to {QUESTIONS_PATH.name}"
          f"{' (' + str(len(stale)) + ' changed)' if stale else ''}")
    return 1 if broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
