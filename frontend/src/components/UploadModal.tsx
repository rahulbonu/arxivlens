"use client";

import { useRef, useState } from "react";
import { FileUp, Loader2, X } from "lucide-react";
import { uploadPaper } from "@/lib/api";

interface Props {
  onClose: () => void;
  onUploaded: (paperId: string) => void;
}

export default function UploadModal({ onClose, onUploaded }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleFile(file: File) {
    if (!file.name.endsWith(".pdf")) {
      setError("Only PDF files are accepted.");
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const result = await uploadPaper(file);
      onUploaded(result.paper_id);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setLoading(false);
    }
  }

  function onDrop(e: React.DragEvent) {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files[0];
    if (file) handleFile(file);
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 px-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-xl border border-stone-700 bg-stone-950 p-5 shadow-2xl shadow-black/50">
        <div className="mb-5 flex items-center justify-between">
          <div>
            <h2 className="text-lg font-semibold text-stone-50">Upload Paper</h2>
            <p className="mt-1 text-sm text-stone-500">PDF files are indexed for chat.</p>
          </div>
          <button
            type="button"
            aria-label="Close upload dialog"
            onClick={onClose}
            className="grid size-9 place-items-center rounded-lg text-stone-400 transition hover:bg-stone-900 hover:text-stone-50"
          >
            <X size={18} />
          </button>
        </div>

        <button
          type="button"
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          onClick={() => inputRef.current?.click()}
          disabled={loading}
          className={`flex w-full cursor-pointer flex-col items-center gap-3 rounded-xl border-2 border-dashed p-10 transition ${
            dragging
              ? "border-emerald-300 bg-emerald-300/10"
              : "border-stone-700 bg-stone-900/60 hover:border-stone-500"
          }`}
        >
          {loading ? (
            <Loader2 size={34} className="animate-spin text-emerald-300" />
          ) : (
            <span className="grid size-12 place-items-center rounded-xl bg-amber-300/10 text-amber-200">
              <FileUp size={28} />
            </span>
          )}
          <p className="text-center text-sm font-medium text-stone-300">
            {loading
              ? "Parsing and embedding…"
              : "Drag & drop a PDF here, or click to browse"}
          </p>
          <span className="text-xs text-stone-500">Maximum quality depends on extractable PDF text.</span>
          <input
            ref={inputRef}
            type="file"
            accept=".pdf"
            className="hidden"
            onChange={(e) => e.target.files?.[0] && handleFile(e.target.files[0])}
          />
        </button>

        {error && (
          <p className="mt-3 rounded-lg border border-red-400/20 bg-red-500/10 px-3 py-2 text-center text-sm text-red-200">
            {error}
          </p>
        )}
      </div>
    </div>
  );
}
