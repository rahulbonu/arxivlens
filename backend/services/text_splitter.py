"""Sentence segmentation for academic prose.

Naive splitting on `.` is wrong for papers: "et al.", "Fig. 3", "Eq. (2)",
"approx. 1.5B", "[12]." and author initials all end in a period that does not
end a sentence. Rather than take on a heavy NLP dependency for one function,
this guards the cases that actually occur in the corpus.
"""

import re

# Tokens whose trailing period never ends a sentence.
_ABBREVIATIONS = {
    # bibliographic
    "al", "et", "eds", "ed", "vol", "no", "pp", "p", "cf", "ibid", "viz",
    # latin / hedging
    "e.g", "i.e", "etc", "resp", "approx", "ca", "vs",
    # structural references
    "fig", "figs", "tab", "tabs", "eq", "eqs", "sec", "secs", "app",
    "ref", "refs", "thm", "lem", "def", "alg", "prop", "cor", "ex",
    # titles
    "dr", "prof", "mr", "mrs", "ms", "st",
    # units frequently abbreviated mid-sentence
    "min", "max", "avg", "std", "ms", "sec",
}

# A sentence ends at .!? + closing quotes/brackets, followed by whitespace.
_BOUNDARY = re.compile(r'([.!?]+["\'\)\]]*)\s+')

# The word immediately before a candidate boundary.
_LAST_WORD = re.compile(r'([A-Za-z][A-Za-z.\-]*)[.!?]+["\'\)\]]*$')

# A single capital letter, i.e. an initial such as "J." in "J. Devlin".
_INITIAL = re.compile(r'(?:^|\s)[A-Z]\.$')

# Trailing period belongs to a number: "1.5", "v2.", "Section 3."
_NUMERIC_TAIL = re.compile(r'\d[\d.,]*$')

MIN_SENTENCE_CHARS = 2


def _is_boundary(left: str, right: str) -> bool:
    """Decide whether the period ending `left` really ends a sentence."""
    if not right:
        return True

    tail = left.rstrip()

    # "J. Devlin" / "A. Vaswani" -- an initial, not a sentence end.
    if _INITIAL.search(tail):
        return False

    match = _LAST_WORD.search(tail)
    if match:
        word = match.group(1).rstrip(".").lower()
        if word in _ABBREVIATIONS:
            return False

    # "1.5" or "Section 3." followed by a lowercase continuation.
    if _NUMERIC_TAIL.search(tail.rstrip('.!?"\')]')) and right[:1].islower():
        return False

    # A real sentence almost always starts with a capital, digit, or math.
    if right[:1].islower():
        return False

    return True


def split_sentences(text: str) -> list[str]:
    """Split `text` into sentences, preserving the original wording."""
    text = text.strip()
    if not text:
        return []

    sentences: list[str] = []
    start = 0

    for match in _BOUNDARY.finditer(text):
        end = match.end()
        left = text[start:match.end(1)]
        right = text[end:]
        if _is_boundary(left, right):
            candidate = text[start:match.end(1)].strip()
            if len(candidate) >= MIN_SENTENCE_CHARS:
                sentences.append(candidate)
                start = end
            # Too short to stand alone: let it accrete into the next sentence.

    remainder = text[start:].strip()
    if remainder:
        sentences.append(remainder)

    return sentences
