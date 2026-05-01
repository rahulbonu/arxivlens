"use client";

import { Trash2, FileText, Upload } from "lucide-react";
import type { Paper } from "@/lib/api";

interface Props {
  papers: Paper[];
  selected: string | null;
  onSelect: (id: string | null) => void;
  onDelete: (id: string) => void;
  onUploadClick: () => void;
}

export default function PaperSidebar({
  papers,
  selected,
  onSelect,
  onDelete,
  onUploadClick,
}: Props) {
  return (
    <aside className="w-64 flex-shrink-0 bg-zinc-900 border-r border-zinc-800 flex flex-col h-full">
      <div className="p-4 border-b border-zinc-800">
        <h1 className="text-lg font-bold text-white tracking-tight">ArxivLens</h1>
        <p className="text-xs text-zinc-400 mt-0.5">RAG over research papers</p>
      </div>

      <div className="p-3">
        <button
          onClick={onUploadClick}
          className="w-full flex items-center gap-2 px-3 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium transition-colors"
        >
          <Upload size={15} />
          Upload PDF
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-3 pb-3">
        <p className="text-xs font-medium text-zinc-500 uppercase tracking-wider mb-2 px-1">
          Papers
        </p>

        {papers.length === 0 && (
          <p className="text-xs text-zinc-600 px-1">No papers yet.</p>
        )}

        <button
          onClick={() => onSelect(null)}
          className={`w-full text-left flex items-center gap-2 px-3 py-2 rounded-lg text-sm mb-1 transition-colors ${
            selected === null
              ? "bg-zinc-700 text-white"
              : "text-zinc-400 hover:bg-zinc-800 hover:text-white"
          }`}
        >
          <FileText size={14} className="flex-shrink-0" />
          <span className="truncate">All papers</span>
        </button>

        {papers.map((paper) => (
          <button
            key={paper.paper_id}
            className={`w-full group flex items-center gap-2 px-3 py-2 rounded-lg mb-1 transition-colors ${
              selected === paper.paper_id
                ? "bg-zinc-700 text-white"
                : "text-zinc-400 hover:bg-zinc-800 hover:text-white"
            }`}
            onClick={() => onSelect(paper.paper_id)}
            title={paper.title}
          >
            <FileText size={14} className="flex-shrink-0" />
            <span className="truncate text-sm flex-1 text-left">{paper.title}</span>
            <button
              onClick={(e) => {
                e.stopPropagation();
                onDelete(paper.paper_id);
              }}
              className="opacity-0 group-hover:opacity-100 p-0.5 rounded hover:text-red-400 transition-all flex-shrink-0"
            >
              <Trash2 size={13} />
            </button>
          </button>
        ))}
      </div>
    </aside>
  );
}
