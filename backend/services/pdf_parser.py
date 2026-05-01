from pypdf import PdfReader
import io
import re


CHUNK_SIZE = 800
CHUNK_OVERLAP = 150


def extract_text(file_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(file_bytes))
    pages = []
    for page in reader.pages:
        text = page.extract_text() or ""
        pages.append(text)
    return "\n".join(pages)


def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"-\n", "", text)
    return text.strip()


def chunk_text(text: str, paper_id: str) -> list[dict]:
    text = _clean(text)
    words = text.split()
    chunks = []
    start = 0
    idx = 0
    while start < len(words):
        end = min(start + CHUNK_SIZE, len(words))
        chunk = " ".join(words[start:end])
        chunks.append({
            "id": f"{paper_id}_chunk_{idx}",
            "text": chunk,
            "paper_id": paper_id,
            "chunk_index": idx,
        })
        idx += 1
        start += CHUNK_SIZE - CHUNK_OVERLAP
    return chunks


def parse_pdf(file_bytes: bytes, paper_id: str) -> list[dict]:
    text = extract_text(file_bytes)
    return chunk_text(text, paper_id)
