# Evaluation harness

Scores each retrieval strategy against a labelled question set, so changes to
chunking, retrieval or prompting can be defended with numbers instead of
impressions.

## Why it is built this way

**Labels are frozen, not computed at scoring time.** Each question carries
`locators` — regexes that identify the sentences actually containing the
answer. `build_gold.py` resolves them once against the whole corpus and writes
explicit sentence ids into `gold_sentences`. Scoring then compares retrieved
sentence *spans* against those ids and never looks at a regex. If labels were
matched against retrieved text at scoring time, a strategy could be credited
for returning a sentence that merely resembles the answer, and every edit to a
pattern would silently move the numbers.

**A locator that matches too much is rejected.** More than 12 matches means
the pattern identifies a topic rather than an answer, so `build_gold.py`
reports it instead of accepting a vague label. Eleven of the first drafts were
caught this way.

**All strategies are scored on one footing.** A gold label is a sentence. An
excerpt covers it when the sentence falls inside the excerpt's sentence span.
Parent chunks, promoted parents and merged windows all carry such a span, so a
230-token chunk and a 7-sentence window are compared without the metric
favouring either by construction.

**The size advantage is reported, not hidden.** A longer excerpt covers more
gold simply by being longer. `recall_per_1k_tokens` makes that visible, so a
strategy cannot win by stuffing the context window.

**Deterministic checks come before the judge.** Required terms present,
citations within range, and abstention on unanswerable questions are all
verifiable mechanically — free, reproducible, and CI-safe. The LLM judge is
opt-in and only scores what those cannot see: whether claims are actually
grounded in the cited excerpts.

## The question set

44 questions over 10 papers, 131 gold sentences.

| type | n | what it probes |
|---|---|---|
| `factual` | 21 | a single fact in one paper — hyperparameters, scores, counts |
| `multi_hop` | 6 | two facts in separate places in one paper |
| `cross_paper` | 7 | evidence from more than one paper, no paper selected |
| `summary` | 5 | abstract-level questions with no topical anchor to embed |
| `unanswerable` | 5 | absent from the corpus; the correct behaviour is to refuse |

`unanswerable` questions carry no gold labels and are excluded from retrieval
metrics. They exist to measure fabrication: a system that answers them
confidently is worse than one that declines.

## Usage

```bash
source venv/bin/activate

python -m eval.build_gold              # resolve and freeze labels
python -m eval.build_gold --check      # CI: fail if labels are stale or broken

python -m eval.run_eval                # retrieval metrics, all strategies (no API cost)
python -m eval.run_eval --generate     # also answer each question
python -m eval.run_eval --generate --judge
python -m eval.run_eval --types factual multi_hop
python -m eval.run_eval --gate eval/results/baseline.json --tolerance 0.02

python -m eval.run_eval --rescore eval/results/unanswerable.json
```

`--rescore` re-applies the answer metrics to a saved run without calling any
model. Answers are stored in the results file, so a corrected metric can
re-grade past runs for free — which is how the refusal-detection bug below was
fixed without paying for generation twice.

Retrieval scoring makes no model API calls — it embeds locally and compares
spans — so the full four-strategy sweep takes a few seconds and can run on
every commit.

## Metrics

| metric | meaning |
|---|---|
| `recall@k` | share of gold sentences covered by the top k excerpts |
| `precision@k` | share of the top k excerpts covering at least one gold sentence |
| `MRR` | reciprocal rank of the first relevant excerpt |
| `nDCG@k` | rank-discounted gain, binary relevance |
| `recall_per_1k_tokens` | recall@all normalised by context size |
| `answer_match` | share of required terms present in the answer |
| `citation_validity` | share of `[Chunk N]` citations pointing at a real excerpt |
| `abstention_accuracy` | correct refusal on unanswerable, correct answer elsewhere |
| `faithfulness`, `correctness` | 1–5, LLM judge, opt-in |

## Adding a question

1. Add an entry to `questions.json` with a `locators` pattern tight enough to
   match only answer-bearing sentences.
2. Run `python -m eval.build_gold` and fix anything it reports.
3. Commit `questions.json` with the resolved labels.

## A metric bug worth recording

The first refusal detector was a list of phrases. It knew `"does not mention"`
but not `"do not mention"`, so three answers that correctly said *"The provided
excerpts do not mention a treatment for malaria"* were scored as fabrications,
and abstention accuracy read 0.80 instead of 1.00.

The lesson is not that the list was incomplete — it is that a metric needs
tests as much as the system under test does. Refusal detection is now a regex
over negation adjacent to a verb of containment, and the nine real refusals and
five real fabrications are pinned as test cases in
`tests/test_retrieval.py`. A harness that silently misgrades is worse than no
harness, because it produces confident numbers that are wrong.

## Honest limits

- **Labels are regex-derived.** They mark sentences containing the answer, not
  everything a human would judge relevant, so recall is a lower bound.
- **The judge is uncalibrated.** Any judged number should be reported with
  agreement against a human spot-check; an uncalibrated instrument is not
  evidence.
- **44 questions is small.** Differences of a point or two are noise. Only
  large, consistent gaps are claims worth making.
- **`cross_paper` recall is low for every strategy** (0.14–0.24). That is a
  real weakness of single-shot dense retrieval over a mixed corpus, not a
  labelling artefact, and it is the clearest target for the next change.
