import httpx
import xml.etree.ElementTree as ET
import re

ARXIV_PDF_URL = "https://arxiv.org/pdf/{arxiv_id}"
ARXIV_API_URL = "https://export.arxiv.org/api/query?id_list={arxiv_id}"
NS = {"atom": "http://www.w3.org/2005/Atom"}


def _clean_arxiv_id(raw: str) -> str:
    raw = raw.strip()
    for prefix in ("https://arxiv.org/abs/", "https://arxiv.org/pdf/", "arxiv.org/abs/"):
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
    raw = raw.rstrip("/").split("v")[0]
    return raw


def fetch_metadata(arxiv_id: str) -> dict:
    arxiv_id = _clean_arxiv_id(arxiv_id)
    url = ARXIV_API_URL.format(arxiv_id=arxiv_id)
    resp = httpx.get(url, timeout=15)
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    entry = root.find("atom:entry", NS)
    if entry is None:
        raise ValueError(f"No entry found for arXiv ID: {arxiv_id}")
    title = entry.findtext("atom:title", default=arxiv_id, namespaces=NS)
    title = re.sub(r"\s+", " ", title).strip()
    authors = [
        a.findtext("atom:name", default="", namespaces=NS)
        for a in entry.findall("atom:author", NS)
    ]
    return {"arxiv_id": arxiv_id, "title": title, "authors": authors}


def fetch_pdf(arxiv_id: str) -> bytes:
    arxiv_id = _clean_arxiv_id(arxiv_id)
    url = ARXIV_PDF_URL.format(arxiv_id=arxiv_id)
    with httpx.stream("GET", url, timeout=60, follow_redirects=True) as resp:
        resp.raise_for_status()
        return resp.read()
