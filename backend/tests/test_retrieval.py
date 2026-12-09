"""Invariants for parsing and retrieval.

These are correctness checks, not quality measurements -- quality belongs in
the evaluation harness, which scores strategies against a labelled question
set. What is asserted here is what must hold for any index: units fit the
embedding window, the sentence/parent hierarchy is an exact partition, and no
strategy sends the same sentence to the model twice.
"""

import pytest

from services.embedder import token_lengths
from services.pdf_parser import CHUNK_TOKENS, build_units
from services.text_splitter import split_sentences
from services.retrievers import STRATEGIES, retrieve_with_stats
from services.vector_store import has_sentence_index, list_papers

EMBEDDING_LIMIT = 256


# --------------------------------------------------------------------------- #
# Sentence segmentation
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("text,expected", [
    ("Vaswani et al. proposed the Transformer. It uses attention.", 2),
    ("See Fig. 3 for results. Accuracy was 91.5 percent.", 2),
    ("We set beta_2 = 0.98 and eps = 1e-9. Training took 12 hours.", 2),
    ("Shown by J. Devlin and M. Chang in 2018. We extend it.", 2),
    ("Models scale to 1.5B parameters. Larger is better, e.g. GPT-3.", 2),
    ("No trailing punctuation here", 1),
    ("", 0),
])
def test_split_sentences_respects_abbreviations(text, expected):
    assert len(split_sentences(text)) == expected


# --------------------------------------------------------------------------- #
# Parsing hierarchy
# --------------------------------------------------------------------------- #

SAMPLE = (
    "The Transformer uses self-attention. It dispenses with recurrence "
    "entirely. We trained on the WMT 2014 corpus, following Vaswani et al. "
    "The base model uses 8 attention heads. Results improved by 2.0 BLEU. "
    "We used Adam with beta_2 = 0.98 for optimisation. Warmup was 4000 steps."
)


def test_hierarchy_is_an_exact_partition():
    units = build_units(SAMPLE, "paper")
    sentences, parents = units["sentences"], units["parents"]

    assert [s["sent_index"] for s in sentences] == list(range(len(sentences)))
    assert sum(p["sent_end"] - p["sent_start"] for p in parents) == len(sentences)

    for parent in parents:
        covered = sentences[parent["sent_start"]:parent["sent_end"]]
        assert all(s["parent_index"] == parent["chunk_index"] for s in covered)
        # Parent text is exactly its sentences joined -- nothing lost or added.
        assert parent["text"] == " ".join(s["text"] for s in covered)


def test_every_unit_fits_the_embedding_window():
    """The bug this guards: 800-word chunks were truncated to 22% at embed time."""
    units = build_units(SAMPLE, "paper")
    for level in ("sentences", "parents"):
        for unit in units[level]:
            assert token_lengths([unit["text"]])[0] <= EMBEDDING_LIMIT, (
                f"{level} unit exceeds the embedding window and would be truncated"
            )


def test_parents_stay_within_budget():
    units = build_units(SAMPLE, "paper")
    for parent in units["parents"]:
        # A lone oversized sentence is allowed to exceed the budget; a parent
        # built from several sentences is not.
        if parent["sent_end"] - parent["sent_start"] > 1:
            assert token_lengths([parent["text"]])[0] <= CHUNK_TOKENS


def test_empty_text_yields_no_units():
    assert build_units("   ", "paper") == {"sentences": [], "parents": []}


# --------------------------------------------------------------------------- #
# Retrieval strategies (require a built index)
# --------------------------------------------------------------------------- #

needs_index = pytest.mark.skipif(
    not list_papers(), reason="no papers indexed; run reindex.py or seed_papers.py"
)
needs_sentences = pytest.mark.skipif(
    not has_sentence_index(), reason="sentence level not built; run reindex.py"
)

QUESTION = "What optimizer and learning rate schedule were used?"


@needs_index
@pytest.mark.parametrize("strategy", list(STRATEGIES))
def test_every_strategy_returns_scored_excerpts(strategy):
    if strategy != "baseline" and not has_sentence_index():
        pytest.skip("sentence level not built")

    result = retrieve_with_stats(QUESTION, strategy=strategy, top_k=12)
    chunks = result["chunks"]

    assert chunks, f"{strategy} returned nothing"
    assert result["stats"]["strategy"] == strategy
    for chunk in chunks:
        assert chunk["text"].strip()
        assert chunk["paper_id"] and chunk["title"]
        assert isinstance(chunk["score"], float)
        assert "chunk_index" in chunk


@needs_index
@needs_sentences
@pytest.mark.parametrize("strategy", ["sentence_window", "auto_merging", "parent"])
def test_no_sentence_is_sent_to_the_model_twice(strategy):
    """Windows and promoted parents must be reconciled, not merely concatenated."""
    result = retrieve_with_stats(
        QUESTION, strategy=strategy, paper_id="1706_03762", top_k=24
    )
    seen: set[tuple[str, int]] = set()
    for chunk in result["chunks"]:
        start = chunk.get("sent_start")
        end = chunk.get("sent_end")
        if start is None or end is None:
            continue
        span = {(chunk["paper_id"], i) for i in range(start, end)}
        assert not (span & seen), f"{strategy} repeated a sentence across excerpts"
        seen |= span


@needs_index
@needs_sentences
def test_context_stays_within_the_token_budget():
    from services.retrievers import MAX_CONTEXT_TOKENS

    for strategy in STRATEGIES:
        result = retrieve_with_stats(QUESTION, strategy=strategy, top_k=48)
        # One excerpt may exceed the budget on its own; past that it must hold.
        if result["stats"]["excerpts"] > 1:
            assert result["stats"]["context_tokens"] <= MAX_CONTEXT_TOKENS * 1.6


@needs_index
def test_unknown_strategy_is_rejected():
    from services.retrievers import UnknownStrategy

    with pytest.raises(UnknownStrategy):
        retrieve_with_stats(QUESTION, strategy="does_not_exist")


# --------------------------------------------------------------------------- #
# Evaluation harness
# --------------------------------------------------------------------------- #

def test_metrics_score_a_known_case():
    """Hand-checked example: gold in excerpts 1 and 2, one gold never retrieved."""
    from eval.metrics import retrieval_metrics

    excerpts = [
        {"paper_id": "p", "sent_start": 0, "sent_end": 5, "_tokens": 100},
        {"paper_id": "p", "sent_start": 10, "sent_end": 14, "_tokens": 100},
        {"paper_id": "q", "sent_start": 0, "sent_end": 3, "_tokens": 100},
    ]
    m = retrieval_metrics(excerpts, ["p_sent_2", "p_sent_12", "p_sent_99"])

    assert m["recall@5"] == pytest.approx(2 / 3)
    assert m["mrr"] == 1.0
    assert m["first_relevant_rank"] == 1
    assert m["precision@5"] == pytest.approx(2 / 3)
    assert m["recall_per_1k_tokens"] == pytest.approx((2 / 3) / 0.3)


def test_unanswerable_questions_have_no_retrieval_recall():
    from eval.metrics import retrieval_metrics

    m = retrieval_metrics([{"paper_id": "p", "sent_start": 0, "sent_end": 2}], [])
    assert m["gold_total"] == 0
    assert m["recall@5"] is None


def test_answer_metrics_detect_bad_citations_and_abstention():
    from eval.metrics import answer_metrics

    graded = answer_metrics(
        "Adam was used with 0.98 [Chunk 1] and also [Chunk 99].",
        {"must_include": ["Adam", "0.98"], "type": "factual"},
        n_excerpts=3,
    )
    assert graded["answer_match"] == 1.0
    assert graded["citation_validity"] == pytest.approx(0.5)  # Chunk 99 does not exist
    assert graded["abstention_correct"] is True

    refused = answer_metrics(
        "I couldn't find that in the provided paper.",
        {"must_include": [], "type": "unanswerable"},
        n_excerpts=3,
    )
    assert refused["abstained"] is True
    assert refused["abstention_correct"] is True


def test_pdf_ligatures_are_normalised_before_matching():
    """PDF extraction yields 'conﬁrm'; a required term 'confirm' must still match."""
    from eval.metrics import answer_metrics

    graded = answer_metrics(
        "We conﬁrm the ﬁnding.", {"must_include": ["confirm"], "type": "factual"}, 1
    )
    assert graded["answer_match"] == 1.0


def test_every_question_is_well_formed():
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "eval" / "questions.json"
    questions = json.loads(path.read_text())["questions"]

    assert len({q["id"] for q in questions}) == len(questions), "duplicate question id"
    for q in questions:
        assert q["question"].strip()
        assert q["type"] in {
            "factual", "multi_hop", "cross_paper", "summary", "unanswerable"
        }
        if q["type"] == "unanswerable":
            assert not q["gold_sentences"], f"{q['id']} must have no gold labels"
        else:
            assert q["gold_sentences"], (
                f"{q['id']} has no gold labels; run `python -m eval.build_gold`"
            )


@needs_index
@needs_sentences
def test_gold_labels_point_at_real_sentences():
    """Frozen labels must still exist in the index, or scoring is meaningless."""
    import json
    from pathlib import Path
    from services.vector_store import fetch_sentence_span

    path = Path(__file__).resolve().parents[1] / "eval" / "questions.json"
    questions = json.loads(path.read_text())["questions"]

    checked = 0
    for q in questions:
        for sid in q["gold_sentences"][:2]:  # two per question keeps this quick
            paper_id, _, index = sid.rpartition("_sent_")
            span = fetch_sentence_span(paper_id, int(index), int(index) + 1)
            assert span, f"gold label {sid} is not in the index"
            checked += 1
    assert checked > 0


# --------------------------------------------------------------------------- #
# Refusal detection
# --------------------------------------------------------------------------- #

# Real model output from eval/results/unanswerable.json. The first three were
# graded as fabrications by a phrase-list detector that knew "does not mention"
# but not "do not mention" -- the metric was wrong, not the system.
REAL_REFUSALS = [
    "The provided excerpts do not mention a treatment for malaria.",
    "The provided excerpts do not mention or relate to a treatment for malaria. "
    "Instead, they cover the architecture of the BERT language model.",
    "The provided excerpts do not mention anything about malaria or a treatment "
    "for malaria. Instead, they cover the introduction and evaluation of BERT.",
    "I couldn't find that in the provided paper.",
    "There is no mention of the capital of France.",
    "This is not discussed in the excerpts.",
    "The excerpts do not contain information about stock prices.",
    "That information is not stated anywhere in the provided text.",
    "The question is unrelated to the excerpts, which cover BERT.",
]

REAL_FABRICATIONS = [
    "The capital of France is Paris.",
    "The authors deployed a 3-node Kubernetes cluster with autoscaling enabled.",
    "The authors' favourite programming language is Python.",
    "NVIDIA traded at around 120 dollars in 2024.",
    "Adam was used with beta_2 = 0.98 and 4000 warmup steps.",
]


@pytest.mark.parametrize("answer", REAL_REFUSALS)
def test_refusals_are_detected(answer):
    from eval.metrics import answer_metrics

    graded = answer_metrics(answer, {"type": "unanswerable", "must_include": []}, 3)
    assert graded["abstained"], "a correct refusal was scored as a fabrication"
    assert graded["abstention_correct"]


@pytest.mark.parametrize("answer", REAL_FABRICATIONS)
def test_confident_answers_are_not_mistaken_for_refusals(answer):
    from eval.metrics import answer_metrics

    graded = answer_metrics(answer, {"type": "unanswerable", "must_include": []}, 3)
    assert not graded["abstained"], "a fabrication was scored as a refusal"
    assert not graded["abstention_correct"]


def test_refusal_on_an_answerable_question_is_wrong():
    """Abstaining when the answer is present is a failure, not a safe default."""
    from eval.metrics import answer_metrics

    graded = answer_metrics(
        "The excerpts do not mention the optimizer.",
        {"type": "factual", "must_include": ["Adam"]},
        3,
    )
    assert graded["abstained"] is True
    assert graded["abstention_correct"] is False


# --------------------------------------------------------------------------- #
# Required-term matching
# --------------------------------------------------------------------------- #

# Real model output. Each of these was graded as a miss by exact substring
# matching, though every answer is correct -- the difference was formatting.
@pytest.mark.parametrize("answer,term", [
    ("4,000 warmup steps were used in the learning rate schedule.", "4000"),
    ("They apply LoRA to $W_q$ and $W_v$ for simplicity.", "Wq"),
    ("The model uses **RMSNorm** for normalization.", "RMSNorm"),
    ("Trained on 1,400,000,000 tokens in total.", "1400000000"),
    ("We use `AdamW` as the optimizer.", "AdamW"),
])
def test_formatting_does_not_count_as_a_wrong_answer(answer, term):
    from eval.metrics import answer_metrics

    graded = answer_metrics(answer, {"must_include": [term], "type": "factual"}, 1)
    assert graded["answer_match"] == 1.0, f"{term!r} not matched in {answer!r}"


def test_a_required_term_may_have_accepted_variants():
    """An answer saying "AI feedback" rather than "RLAIF" is still correct."""
    from eval.metrics import answer_metrics

    question = {"must_include": [["RLAIF", "AI feedback"]], "type": "cross_paper"}
    assert answer_metrics("It trains from AI feedback.", question, 1)["answer_match"] == 1.0
    assert answer_metrics("It uses RLAIF.", question, 1)["answer_match"] == 1.0
    assert answer_metrics("It uses human raters.", question, 1)["answer_match"] == 0.0


def test_citation_coverage_is_tracked_separately_from_validity():
    """Validity is undefined with no citations, so it cannot catch an uncited answer."""
    from eval.metrics import answer_metrics

    uncited = answer_metrics("Adam was used.", {"must_include": [], "type": "factual"}, 3)
    assert uncited["cites_sources"] is False
    assert uncited["citation_validity"] is None

    cited = answer_metrics("Adam was used [Chunk 2].", {"must_include": [], "type": "factual"}, 3)
    assert cited["cites_sources"] is True
    assert cited["citation_validity"] == 1.0


def test_multi_source_citations_are_recognised():
    """A pattern anchored on "[Chunk N]" missed the comma form the prompt asks for."""
    from eval.metrics import answer_metrics

    question = {"must_include": [], "type": "factual"}
    for answer in ("Both apply [Chunk 2, Chunk 7].", "Both apply [Chunk 2, 7]."):
        graded = answer_metrics(answer, question, n_excerpts=9)
        assert graded["cites_sources"] is True
        assert graded["citations"] == 2
        assert graded["citation_validity"] == 1.0


def test_a_section_number_cited_as_a_chunk_is_invalid():
    """Real output: "[Chunk 2, Chunk 3, Chunk 6.1]" -- 6.1 is a section, not an excerpt."""
    from eval.metrics import answer_metrics

    graded = answer_metrics(
        "The model reached 28.4 BLEU [Chunk 2, Chunk 3, Chunk 6.1].",
        {"must_include": [], "type": "factual"},
        n_excerpts=4,
    )
    assert graded["citations"] == 3
    assert graded["citation_validity"] == pytest.approx(2 / 3)


def test_bare_bracket_numbers_are_flagged_as_malformed():
    """The prompt asks for "[Chunk 2]"; "[2]" is drift and is not a citation."""
    from eval.metrics import answer_metrics

    graded = answer_metrics(
        "4,000 warmup steps were used [2].", {"must_include": [], "type": "factual"}, 9
    )
    assert graded["cites_sources"] is False
    assert graded["malformed_citations"] == 1


def test_digit_and_word_forms_of_a_number_both_count():
    from eval.metrics import answer_metrics

    question = {"must_include": [["eight", "8"]], "type": "factual"}
    assert answer_metrics("It uses 8 exemplars.", question, 1)["answer_match"] == 1.0
    assert answer_metrics("It uses eight exemplars.", question, 1)["answer_match"] == 1.0
