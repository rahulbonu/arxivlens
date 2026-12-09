const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface Paper {
  paper_id: string;
  title: string;
  arxiv_id: string;
}

export interface Chunk {
  text: string;
  paper_id: string;
  title: string;
  chunk_index: number;
  score: number;
}

export interface QueryResponse {
  answer: string;
  chunks_used: Chunk[];
}

export interface UploadResponse {
  paper_id: string;
  title: string;
  chunks_ingested: number;
}

export async function fetchPapers(): Promise<Paper[]> {
  const res = await fetch(`${BASE_URL}/api/papers`);
  if (!res.ok) throw new Error("Failed to fetch papers");
  const data = await res.json();
  return data.papers as Paper[];
}

export async function uploadPaper(file: File): Promise<UploadResponse> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${BASE_URL}/api/upload`, { method: "POST", body: form });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Upload failed");
  }
  return res.json();
}

export async function queryPaper(
  question: string,
  paperId: string | null
): Promise<QueryResponse> {
  const res = await fetch(`${BASE_URL}/api/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, paper_id: paperId, top_k: 24 }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Query failed");
  }
  return res.json();
}

export async function deletePaper(paperId: string): Promise<void> {
  const res = await fetch(`${BASE_URL}/api/papers/${paperId}`, { method: "DELETE" });
  if (!res.ok) throw new Error("Delete failed");
}
