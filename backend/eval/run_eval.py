"""Score every retrieval strategy against the labelled question set.

    python -m eval.run_eval                          retrieval metrics only (free, fast)
    python -m eval.run_eval --generate               also answer each question
    python -m eval.run_eval --generate --judge       also score grounding with an LLM
    python -m eval.run_eval --strategies baseline sentence_window
    python -m eval.run_eval --gate eval/results/baseline.json

Retrieval scoring calls no model API: it embeds the query locally and compares
sentence spans, so the full sweep is cheap enough to run on every commit.
Generation is opt-in because it costs money and introduces variance.

`--gate` compares against a saved run and exits non-zero if any headline
metric regresses beyond the tolerance, which is what makes this usable as a CI
check rather than a one-off experiment.
"""

import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv

# Generation and judging read provider keys from backend/.env, which only the
# API server loaded before. Without this the whole sweep silently scores zero.
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from eval.metrics import answer_metrics, mean, retrieval_metrics
from services.embedder import token_lengths
from services.llm import LLMError, answer_query
from services.retrievers import STRATEGIES, retrieve_with_stats
from services.vector_store import has_sentence_index, list_papers

QUESTIONS_PATH = Path(__file__).parent / "questions.json"
RESULTS_DIR = Path(__file__).parent / "results"

# Metrics that gate a build, and the direction that counts as better.
GATED = ["recall@5", "recall@10", "mrr", "ndcg@10"]

HEADLINE = [
    ("recall@5", "R@5"), ("recall@10", "R@10"), ("recall@all", "R@all"),
    ("mrr", "MRR"), ("ndcg@10", "nDCG@10"), ("precision@5", "P@5"),
    ("recall_per_1k_tokens", "R/1k tok"),
]


def load_questions(limit: int | None, types: list[str] | None) -> list[dict]:
    data = json.loads(QUESTIONS_PATH.read_text())
    questions = data["questions"]
    if types:
        questions = [q for q in questions if q["type"] in types]
    return questions[:limit] if limit else questions


def run_question(question: dict, strategy: str, top_k: int, generate: bool,
                 judge_answers: bool) -> dict:
    started = time.perf_counter()
    retrieved = retrieve_with_stats(
        question["question"],
        strategy=strategy,
        paper_id=question["paper_id"],
        top_k=top_k,
        include_head=True,
    )
    latency_ms = (time.perf_counter() - started) * 1000

    excerpts = retrieved["chunks"]
    # Token counts are attached here so metrics stays free of model concerns.
    for excerpt in excerpts:
        excerpt["_tokens"] = token_lengths([excerpt["text"]])[0]

    row = {
        "id": question["id"],
        "type": question["type"],
        "strategy": strategy,
        "latency_ms": latency_ms,
        **retrieval_metrics(excerpts, question["gold_sentences"]),
        "retrieval_stats": retrieved["stats"],
    }

    if generate:
        gen_started = time.perf_counter()
        try:
            result = answer_query(question["question"], excerpts)
            answer = result["answer"]
            row["answer_error"] = None
        except LLMError as exc:
            answer = ""
            row["answer_error"] = str(exc)
        row["generation_ms"] = (time.perf_counter() - gen_started) * 1000
        row["answer"] = answer
        row.update(answer_metrics(answer, question, len(excerpts)))

        if judge_answers and answer:
            from eval.judge import judge
            row["judge"] = judge(question["question"], answer, excerpts)

    return row


def aggregate(rows: list[dict]) -> dict:
    keys = [
        "recall@5", "recall@10", "recall@all", "mrr", "ndcg@10", "precision@5",
        "recall_per_1k_tokens", "context_tokens", "excerpts", "latency_ms",
        "answer_match", "citation_validity", "generation_ms",
    ]
    summary = {key: mean([r.get(key) for r in rows]) for key in keys}

    abstention = [r["abstention_correct"] for r in rows if "abstention_correct" in r]
    summary["abstention_accuracy"] = (
        sum(1 for a in abstention if a) / len(abstention) if abstention else None
    )
    cited = [r["cites_sources"] for r in rows if "cites_sources" in r]
    summary["citation_coverage"] = (
        sum(1 for c in cited if c) / len(cited) if cited else None
    )
    drift = [r["malformed_citations"] for r in rows if "malformed_citations" in r]
    summary["answers_with_malformed_citations"] = (
        sum(1 for d in drift if d) / len(drift) if drift else None
    )
    judged = [r["judge"] for r in rows if r.get("judge")]
    summary["faithfulness"] = mean([j["faithfulness"] for j in judged])
    summary["correctness"] = mean([j["correctness"] for j in judged])
    summary["n"] = len(rows)
    return summary


def _fmt(value, places=3) -> str:
    if value is None:
        return "--"
    if isinstance(value, float):
        return f"{value:.{places}f}"
    return str(value)


def table(by_strategy: dict[str, dict], generate: bool) -> str:
    columns = list(HEADLINE)
    if generate:
        columns += [("answer_match", "ans match"),
                    ("citation_coverage", "cited"), ("citation_validity", "cite ok"),
                    ("abstention_accuracy", "abstain")]
    columns += [("context_tokens", "tokens"), ("excerpts", "excerpts"),
                ("latency_ms", "ms")]

    header = "| strategy | " + " | ".join(label for _, label in columns) + " |"
    rule = "|" + "---|" * (len(columns) + 1)
    lines = [header, rule]
    for name, summary in by_strategy.items():
        cells = []
        for key, _ in columns:
            places = 0 if key in ("context_tokens", "latency_ms") else (
                1 if key == "excerpts" else 3
            )
            cells.append(_fmt(summary.get(key), places))
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def by_type_table(rows: list[dict], strategies: list[str]) -> str:
    types = list(dict.fromkeys(r["type"] for r in rows))
    lines = ["| question type | n | " + " | ".join(f"{s} R@10" for s in strategies) + " |",
             "|" + "---|" * (len(strategies) + 2)]
    for qtype in types:
        counts = len({r["id"] for r in rows if r["type"] == qtype})
        cells = []
        for strategy in strategies:
            subset = [r for r in rows if r["type"] == qtype and r["strategy"] == strategy]
            key = "abstention_correct" if qtype == "unanswerable" else "recall@10"
            if qtype == "unanswerable":
                vals = [r.get(key) for r in subset if key in r]
                cells.append(
                    _fmt(sum(1 for v in vals if v) / len(vals)) if vals else "--"
                )
            else:
                cells.append(_fmt(mean([r.get(key) for r in subset])))
        lines.append(f"| {qtype} | {counts} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def gate(current: dict, baseline_path: Path, tolerance: float) -> int:
    baseline = json.loads(baseline_path.read_text())["summary"]
    failures = []
    for strategy, summary in current.items():
        before = baseline.get(strategy)
        if not before:
            continue
        for metric in GATED:
            old, new = before.get(metric), summary.get(metric)
            if old is None or new is None:
                continue
            if new < old - tolerance:
                failures.append(
                    f"{strategy} {metric}: {old:.3f} -> {new:.3f} "
                    f"(drop {old - new:.3f} > tolerance {tolerance})"
                )
    if failures:
        print("\nREGRESSION:")
        for failure in failures:
            print(f"  {failure}")
        return 1
    print(f"\nNo regression beyond tolerance {tolerance} vs {baseline_path.name}.")
    return 0


def rescore(path: Path) -> int:
    """Re-apply answer metrics to a saved run, with no model calls.

    Answers are stored in the results file, so a corrected metric can re-grade
    past runs for free. This exists because the first refusal detector missed
    "the excerpts do not mention ..." and scored three correct refusals as
    fabrications; re-running generation to fix a scoring bug would have been
    both slow and, with a sampled model, not even the same data.
    """
    payload = json.loads(path.read_text())
    questions = {q["id"]: q for q in json.loads(QUESTIONS_PATH.read_text())["questions"]}

    changed = 0
    for row in payload["rows"]:
        if "answer" not in row:
            continue
        question = questions.get(row["id"])
        if not question:
            continue
        before = row.get("abstention_correct")
        row.update(answer_metrics(row["answer"], question, row["excerpts"]))
        if row.get("abstention_correct") != before:
            changed += 1

    strategies = payload["config"]["strategies"]
    payload["summary"] = {
        s: aggregate([r for r in payload["rows"] if r["strategy"] == s])
        for s in strategies
    }
    answerable = [r for r in payload["rows"] if r["gold_total"] > 0]
    payload["summary_answerable"] = {
        s: aggregate([r for r in answerable if r["strategy"] == s]) for s in strategies
    }
    payload["rescored_at"] = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path.write_text(json.dumps(payload, indent=2) + "\n")

    print(f"Rescored {path.name}: {changed} row(s) changed verdict\n")
    for strategy in strategies:
        summary = payload["summary"][strategy]
        print(f"  {strategy:16s} abstention={_fmt(summary['abstention_accuracy'])} "
              f"answer_match={_fmt(summary['answer_match'])} "
              f"citation_validity={_fmt(summary['citation_validity'])}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rescore", type=Path,
                    help="re-apply answer metrics to a saved run; makes no API calls")
    ap.add_argument("--strategies", nargs="+", default=list(STRATEGIES))
    ap.add_argument("--top-k", type=int, default=24)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--types", nargs="+")
    ap.add_argument("--generate", action="store_true", help="also answer each question")
    ap.add_argument("--judge", action="store_true", help="score grounding with an LLM")
    ap.add_argument("--gate", type=Path, help="compare against a saved run and fail on regression")
    ap.add_argument("--tolerance", type=float, default=0.02)
    ap.add_argument("--out", type=Path, help="where to write results JSON")
    ap.add_argument("--report", type=Path, help="where to write the markdown report")
    args = ap.parse_args()

    if args.rescore:
        return rescore(args.rescore)

    if not list_papers():
        print("No papers indexed. Run reindex.py or seed_papers.py first.")
        return 1

    strategies = [s for s in args.strategies if s in STRATEGIES]
    if not has_sentence_index():
        strategies = ["baseline"]
        print("Sentence level not built; evaluating baseline only.\n")

    questions = load_questions(args.limit, args.types)
    labelled = sum(1 for q in questions if q["gold_sentences"])
    print(f"{len(questions)} questions ({labelled} labelled) "
          f"x {len(strategies)} strategies"
          f"{' + generation' if args.generate else ''}"
          f"{' + judge' if args.judge else ''}\n")

    rows: list[dict] = []
    for strategy in strategies:
        started = time.perf_counter()
        for question in questions:
            rows.append(
                run_question(question, strategy, args.top_k, args.generate, args.judge)
            )
        print(f"  {strategy:16s} done in {time.perf_counter() - started:.1f}s")

    by_strategy = {
        s: aggregate([r for r in rows if r["strategy"] == s]) for s in strategies
    }

    answerable = [r for r in rows if r["gold_total"] > 0]
    print("\n== Retrieval quality (answerable questions) ==\n")
    print(table(
        {s: aggregate([r for r in answerable if r["strategy"] == s]) for s in strategies},
        args.generate,
    ))
    print("\n== By question type (recall@10; abstention accuracy for unanswerable) ==\n")
    print(by_type_table(rows, strategies))

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    RESULTS_DIR.mkdir(exist_ok=True)
    payload = {
        "run_at": stamp,
        "config": {
            "strategies": strategies, "top_k": args.top_k,
            "questions": len(questions), "generate": args.generate, "judge": args.judge,
        },
        "summary": by_strategy,
        "summary_answerable": {
            s: aggregate([r for r in answerable if r["strategy"] == s]) for s in strategies
        },
        "rows": rows,
    }
    out_path = args.out or (RESULTS_DIR / f"run-{stamp}.json")
    out_path.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"\nResults: {out_path}")

    if args.report:
        report = [
            f"# Retrieval evaluation — {stamp}", "",
            f"{len(questions)} labelled questions over {len(list_papers())} papers, "
            f"top_k={args.top_k}.", "",
            "## Retrieval quality (answerable questions)", "",
            table({s: aggregate([r for r in answerable if r["strategy"] == s])
                   for s in strategies}, args.generate), "",
            "## By question type", "",
            by_type_table(rows, strategies), "",
        ]
        args.report.write_text("\n".join(report) + "\n")
        print(f"Report:  {args.report}")

    if args.gate:
        return gate(by_strategy, args.gate, args.tolerance)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
