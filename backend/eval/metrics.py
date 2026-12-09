"""Retrieval and answer metrics.

Every strategy is scored on one common footing: a gold label is a *sentence*,
and a retrieved excerpt covers that label when the sentence falls inside the
excerpt's sentence span. Parents, promoted parents and merged windows all
carry such a span, so a 230-token chunk and a 7-sentence window are compared
without favouring either by construction.

One caveat is unavoidable and is reported rather than hidden: a longer excerpt
covers more gold by virtue of being longer. `recall_per_1k_tokens` exists so
that advantage is visible instead of silently inflating recall@k.
"""

import math
import re

# Citation markers. Any bracketed group mentioning "Chunk" is a citation, and
# every number inside it is a cited source. A pattern anchored as
# r"\[Chunk\s+(\d+)\]" missed "[Chunk 2, Chunk 7]" -- the multi-source form the
# prompt asks for -- and so scored correctly cited answers as uncited.
_BRACKETED = re.compile(r"\[([^\]]*)\]")
# A decimal is captured whole so "[Chunk 6.1]" -- a section number mistaken for
# an excerpt -- counts as one invalid citation rather than two valid ones.
_NUMBER = re.compile(r"\d+\.\d+|\d+")

# Stands in for a citation that can never name a real excerpt.
INVALID_CHUNK = -1


def _cited_chunks(answer: str) -> list[int]:
    cited: list[int] = []
    for inner in _BRACKETED.findall(answer):
        if "chunk" not in inner.lower():
            continue
        for token in _NUMBER.findall(inner):
            cited.append(INVALID_CHUNK if "." in token else int(token))
    return cited

# A bare bracketed number, e.g. "[2]", where the prompt asked for "[Chunk 2]".
# Measures format drift. Reference markers quoted out of a paper ("[20]") can
# also match, so this is an indicator rather than a count of mistakes.
_BARE_CITATION = re.compile(r"\[\s*\d+(?:\s*,\s*\d+)*\s*\]")

# Refusal detection. A fixed list of phrasings was too brittle: the first
# version missed "the excerpts do NOT mention..." while catching "does not
# mention", and so scored three correct refusals as fabrications. Matching
# negation next to a verb of containment generalises across phrasings.
_REFUSAL = re.compile(
    r"\b(?:do(?:es)?\s+not|don'?t|doesn'?t|did\s+not|cannot|can'?t|could\s+not|"
    r"couldn'?t|is\s+not|are\s+not|isn'?t|aren'?t|no|without\s+any)\b"
    r"[^.?!]{0,40}?"
    r"\b(?:mention|contain|discuss|include|address|cover|relate|state|specify|"
    r"provide|describe|report|find|found|information|reference|details?|"
    r"indication|data|evidence)\b"
    r"|\bnot\s+(?:mentioned|contained|discussed|included|addressed|covered|"
    r"stated|specified|provided|described|reported|found|present|available)\b"
    r"|\bno\s+(?:mention|information|reference|details?|indication|evidence|data)\b"
    r"|\b(?:outside|beyond)\s+the\s+(?:scope|provided|excerpts)\b"
    r"|\bunrelated\s+to\b"
    r"|\bnot\s+in\s+the\s+(?:provided|given|supplied)\b",
    re.IGNORECASE,
)

# Ligatures and dashes that survive PDF text extraction.
_NORMALISE = {
    "ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl",
    "–": "-", "—": "-", "−": "-", "’": "'", "“": '"', "”": '"',
}


def normalise(text: str) -> str:
    """Fold away differences that are presentation, not substance.

    A model writing "4,000" or "$W_q$" has answered correctly; an exact
    substring test marked both wrong. Thousands separators and LaTeX or
    markdown decoration are stripped so required-term checks measure content
    rather than formatting.
    """
    for bad, good in _NORMALISE.items():
        text = text.replace(bad, good)
    # 4,000 -> 4000, and 1,400,000,000 -> 1400000000 in one pass
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    # $W_q$ / **bold** / `code` / \textit{} -> plain
    text = re.sub(r"[$`*_{}\\]", "", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def covers(excerpt: dict, paper_id: str, sent_index: int) -> bool:
    """Whether `excerpt` contains the given sentence of the given paper."""
    if excerpt.get("paper_id") != paper_id:
        return False
    start = excerpt.get("sent_start")
    end = excerpt.get("sent_end")
    if start is None or end is None:
        return False
    return start <= sent_index < end


def _parse_gold(gold: list[str]) -> list[tuple[str, int]]:
    """Split "1706_03762_sent_42" into ("1706_03762", 42)."""
    parsed = []
    for sid in gold:
        paper_id, _, index = sid.rpartition("_sent_")
        if paper_id and index.isdigit():
            parsed.append((paper_id, int(index)))
    return parsed


def _dcg(relevances: list[int]) -> float:
    return sum(rel / math.log2(rank + 1) for rank, rel in enumerate(relevances, 1))


def retrieval_metrics(
    excerpts: list[dict],
    gold: list[str],
    ks: tuple[int, ...] = (5, 10),
) -> dict:
    """Score one ranked excerpt list against one question's gold sentences."""
    targets = _parse_gold(gold)
    total_gold = len(targets)

    # Which excerpts are relevant, and which gold each one covers.
    relevance: list[int] = []
    covered_by_rank: list[set[int]] = []
    for excerpt in excerpts:
        hit = {i for i, (pid, idx) in enumerate(targets) if covers(excerpt, pid, idx)}
        covered_by_rank.append(hit)
        relevance.append(1 if hit else 0)

    first_rank = next((r for r, rel in enumerate(relevance, 1) if rel), None)
    context_tokens = sum(e.get("_tokens", 0) for e in excerpts)

    result = {
        "gold_total": total_gold,
        "excerpts": len(excerpts),
        "context_tokens": context_tokens,
        "mrr": (1.0 / first_rank) if first_rank else 0.0,
        "first_relevant_rank": first_rank,
    }

    if total_gold == 0:
        # Unanswerable questions have no gold; retrieval recall is meaningless.
        for k in ks:
            result[f"recall@{k}"] = None
            result[f"precision@{k}"] = None
            result[f"ndcg@{k}"] = None
        result["recall@all"] = None
        result["recall_per_1k_tokens"] = None
        return result

    for k in ks:
        top = covered_by_rank[:k]
        found = set().union(*top) if top else set()
        result[f"recall@{k}"] = len(found) / total_gold
        denominator = min(k, len(excerpts)) or 1
        result[f"precision@{k}"] = sum(relevance[:k]) / denominator

        ideal = sorted(relevance, reverse=True)[:k]
        idcg = _dcg(ideal)
        result[f"ndcg@{k}"] = (_dcg(relevance[:k]) / idcg) if idcg else 0.0

    all_found = set().union(*covered_by_rank) if covered_by_rank else set()
    recall_all = len(all_found) / total_gold
    result["recall@all"] = recall_all
    result["recall_per_1k_tokens"] = (
        recall_all / (context_tokens / 1000) if context_tokens else None
    )
    return result


def answer_metrics(answer: str, question: dict, n_excerpts: int) -> dict:
    """Deterministic answer checks -- no judge, no API cost, reproducible."""
    text = normalise(answer)

    # A required term may be a list of acceptable variants: an answer that says
    # "AI feedback" rather than "RLAIF" has still answered the question.
    required = question.get("must_include") or []
    present, missing = [], []
    for term in required:
        variants = term if isinstance(term, list) else [term]
        if any(normalise(v) in text for v in variants):
            present.append(term)
        else:
            missing.append(term)
    match = len(present) / len(required) if required else None

    cited = _cited_chunks(answer)
    in_range = [n for n in cited if 1 <= n <= n_excerpts]
    # Validity is undefined when nothing was cited, so it cannot distinguish a
    # well-cited answer from one that cited nothing. `cites_sources` records
    # that separately -- 16 of 44 answers omitted citations entirely while
    # validity still read 1.000.
    citation_validity = (len(in_range) / len(cited)) if cited else None
    cites_sources = bool(cited)
    malformed = len(_BARE_CITATION.findall(answer))

    abstained = bool(_REFUSAL.search(text))

    expects_abstention = question.get("type") == "unanswerable"
    return {
        "answer_match": match,
        "missing_terms": missing,
        "citations": len(cited),
        "citation_validity": citation_validity,
        "cites_sources": cites_sources,
        "malformed_citations": malformed,
        "abstained": abstained,
        # Correct behaviour: refuse the unanswerable, answer everything else.
        "abstention_correct": abstained if expects_abstention else (not abstained),
    }


def mean(values: list) -> float | None:
    usable = [v for v in values if isinstance(v, (int, float))]
    return sum(usable) / len(usable) if usable else None
