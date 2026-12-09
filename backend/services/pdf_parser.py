from pypdf import PdfReader
import io
import re

from services.embedder import token_lengths
from services.text_splitter import split_sentences


# A paper is parsed into two linked levels:
#
#   sentences -- the retrieval unit. Small and topically pure, so a dense
#                vector actually represents what the sentence says.
#   parents   -- contiguous runs of sentences packed to a token budget. The
#                synthesis unit, and the fallback for auto-merging retrieval.
#
# Both are packed to a token budget rather than a word count. The embedding
# model truncates at 256 word pieces, and dense notation tokenises far heavier
# than prose -- at a fixed 170 words, 42% of chunks still overflowed and were
# silently cut. The remainder below 256 is headroom, since tokenising a
# fragment in isolation can undercount against tokenising the joined text.
CHUNK_TOKENS = 230

# Parents are sentence-aligned and do NOT overlap. Overlap existed to stop a
# fixed-width window cutting mid-thought; sentence boundaries do that job, and
# a clean partition is what lets auto-merging treat a parent as one unit
# without the same text appearing twice in the prompt.

# A single "sentence" longer than this is split: usually a table, an equation
# block, or a line the PDF text layer never terminated.
MAX_SENTENCE_TOKENS = 200

# Hard ceiling on words per unit, so a pathological run of single-token words
# cannot produce an unreadably long excerpt.
MAX_CHUNK_WORDS = 400


def extract_text(file_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(file_bytes))
    pages = []
    for page in reader.pages:
        text = page.extract_text() or ""
        pages.append(text)
    return "\n".join(pages)


def _clean(text: str) -> str:
    text = re.sub(r"-\n", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


_REFS_RE = re.compile(r"\b(?:References|Bibliography)\b", re.IGNORECASE)
_APPENDIX_RE = re.compile(r"\b(?:Appendix|Appendices|Supplementary Material)\b", re.IGNORECASE)


def _strip_references(text: str) -> str:
    """Drop the bibliography, which is pure noise for retrieval.

    Appendices often carry real content (prompts, extra results), so when one
    follows the references we excise only the span between them.
    """
    half = len(text) // 2
    starts = [m.start() for m in _REFS_RE.finditer(text) if m.start() > half]
    if not starts:
        return text
    ref_start = starts[-1]

    appendix = _APPENDIX_RE.search(text, ref_start)
    end = appendix.start() if appendix else len(text)

    stripped = text[:ref_start] + (" " + text[end:] if appendix else "")
    # Bail out if the match was a false positive that would gut the paper.
    if len(stripped) < len(text) * 0.4:
        return text
    return stripped.strip()


def _pack(words: list[str], lengths: list[int], budget: int) -> list[tuple[int, int]]:
    """Group word indices into non-overlapping [start, end) spans within `budget`."""
    spans: list[tuple[int, int]] = []
    start = 0
    n = len(words)

    while start < n:
        total = 0
        end = start
        while end < n and total + lengths[end] <= budget and end - start < MAX_CHUNK_WORDS:
            total += lengths[end]
            end += 1
        # A single word longer than the whole budget: take it alone, or we stall.
        if end == start:
            end = start + 1
        spans.append((start, end))
        start = end

    return spans


def _split_oversized(sentence: str) -> list[str]:
    """Break a sentence that exceeds the embedding window into fragments."""
    words = sentence.split()
    if not words:
        return []
    lengths = token_lengths(words)
    if sum(lengths) <= MAX_SENTENCE_TOKENS:
        return [sentence]
    return [
        " ".join(words[a:b])
        for a, b in _pack(words, lengths, MAX_SENTENCE_TOKENS)
    ]


def to_sentences(text: str) -> list[str]:
    """Clean `text`, drop the bibliography, and segment it into sentences."""
    text = _strip_references(_clean(text))
    sentences: list[str] = []
    for raw in split_sentences(text):
        sentences.extend(_split_oversized(raw))
    return sentences


def build_units(text: str, paper_id: str) -> dict[str, list[dict]]:
    """Parse `text` into linked sentence and parent records.

    Every sentence carries the index of the parent containing it, and every
    parent the half-open sentence range it spans, so a retriever can move
    between the two levels with id arithmetic instead of another query.
    """
    sentences = to_sentences(text)
    if not sentences:
        return {"sentences": [], "parents": []}

    lengths = token_lengths(sentences)

    parents: list[dict] = []
    sentence_records: list[dict] = []

    parent_index = 0
    cursor = 0
    while cursor < len(sentences):
        total = 0
        end = cursor
        while end < len(sentences) and total + lengths[end] <= CHUNK_TOKENS:
            total += lengths[end]
            end += 1
        if end == cursor:  # one sentence already at or over budget
            end = cursor + 1

        for sent_index in range(cursor, end):
            sentence_records.append({
                "id": f"{paper_id}_sent_{sent_index}",
                "text": sentences[sent_index],
                "paper_id": paper_id,
                "sent_index": sent_index,
                "parent_index": parent_index,
            })

        parents.append({
            "id": f"{paper_id}_chunk_{parent_index}",
            "text": " ".join(sentences[cursor:end]),
            "paper_id": paper_id,
            "chunk_index": parent_index,
            "sent_start": cursor,
            "sent_end": end,
        })

        parent_index += 1
        cursor = end

    return {"sentences": sentence_records, "parents": parents}


def chunk_text(text: str, paper_id: str) -> list[dict]:
    """The parent-level chunks only. Kept for callers that index one level."""
    return build_units(text, paper_id)["parents"]


def parse_pdf(file_bytes: bytes, paper_id: str) -> dict[str, list[dict]]:
    return build_units(extract_text(file_bytes), paper_id)
