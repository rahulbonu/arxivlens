"use client";

import { BookOpen, FileText, Library, Plus, Search, Trash2 } from "lucide-react";
import type { Paper } from "@/lib/api";

interface Props {
  papers: Paper[];
  selected: string | null;
  open: boolean;
  onSelect: (id: string | null) => void;
  onDelete: (id: string) => void;
  onUploadClick: () => void;
}

export default function PaperSidebar({
  papers,
  selected,
  open,
  onSelect,
  onDelete,
  onUploadClick,
}: Props) {
  return (
    <aside
      className={`fixed inset-y-0 left-0 z-40 flex h-full w-[19rem] flex-shrink-0 flex-col border-r border-stone-800/80 bg-stone-950/98 shadow-2xl shadow-black/30 transition-transform duration-200 lg:static lg:z-auto lg:translate-x-0 lg:shadow-none ${
        open ? "translate-x-0" : "-translate-x-full"
      }`}
    >
      <div className="border-b border-stone-800/80 px-5 py-5">
        <div className="flex items-center gap-3">
          <div className="grid size-10 place-items-center rounded-lg border border-amber-300/30 bg-amber-300/10 text-amber-200">
            <BookOpen size={20} />
          </div>
          <div className="min-w-0">
            <h1 className="truncate text-lg font-semibold tracking-tight text-stone-50">
              ArxivLens
            </h1>
            <p className="mt-0.5 text-xs text-stone-400">Research paper chat</p>
          </div>
        </div>
      </div>

      <div className="space-y-3 px-4 py-4">
        <button
          onClick={onUploadClick}
          className="flex h-10 w-full items-center justify-center gap-2 rounded-lg bg-emerald-500 px-3 text-sm font-semibold text-emerald-950 shadow-sm shadow-emerald-950/40 transition hover:bg-emerald-400 focus:outline-none focus:ring-2 focus:ring-emerald-300/50"
        >
          <Plus size={16} />
          Upload PDF
        </button>

        <div className="flex items-center gap-2 rounded-lg border border-stone-800 bg-stone-900/70 px-3 py-2 text-sm text-stone-500">
          <Search size={15} className="shrink-0" />
          <span className="truncate">Library</span>
        </div>
      </div>

      <div className="flex items-center justify-between px-5 pb-2">
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-stone-500">
          Papers
        </p>
        <span className="rounded-full border border-stone-800 px-2 py-0.5 text-xs text-stone-400">
          {papers.length}
        </span>
      </div>

      <div className="flex-1 overflow-y-auto px-3 pb-4">
        {papers.length === 0 && (
          <div className="mx-2 rounded-lg border border-dashed border-stone-800 px-4 py-6 text-center">
            <Library size={22} className="mx-auto mb-2 text-stone-600" />
            <p className="text-sm font-medium text-stone-400">No papers yet</p>
          </div>
        )}

        <button
          onClick={() => onSelect(null)}
          className={`mb-2 flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm transition ${
            selected === null
              ? "bg-stone-800 text-stone-50 shadow-sm"
              : "text-stone-400 hover:bg-stone-900 hover:text-stone-100"
          }`}
        >
          <span className="grid size-7 shrink-0 place-items-center rounded-md bg-sky-400/10 text-sky-300">
            <Library size={15} />
          </span>
          <span className="min-w-0 flex-1 truncate font-medium">All papers</span>
        </button>

        {papers.map((paper) => (
          <div
            key={paper.paper_id}
            className={`group mb-1 flex w-full items-center gap-3 rounded-lg px-3 py-2.5 transition ${
              selected === paper.paper_id
                ? "bg-stone-800 text-stone-50 shadow-sm"
                : "text-stone-400 hover:bg-stone-900 hover:text-stone-100"
            }`}
          >
            <button
              type="button"
              onClick={() => onSelect(paper.paper_id)}
              title={paper.title}
              className="flex min-w-0 flex-1 items-center gap-3 text-left"
            >
              <span className="grid size-7 shrink-0 place-items-center rounded-md bg-amber-300/10 text-amber-200">
                <FileText size={15} />
              </span>
              <span className="min-w-0">
                <span className="block truncate text-sm font-medium">{paper.title}</span>
                <span className="block truncate text-xs text-stone-500">{paper.arxiv_id}</span>
              </span>
            </button>
            <button
              type="button"
              aria-label={`Delete ${paper.title}`}
              onClick={(e) => {
                e.stopPropagation();
                onDelete(paper.paper_id);
              }}
              className="grid size-7 shrink-0 place-items-center rounded-md text-stone-500 opacity-0 transition hover:bg-red-500/10 hover:text-red-300 focus:opacity-100 group-hover:opacity-100"
            >
              <Trash2 size={13} />
            </button>
          </div>
        ))}
      </div>
    </aside>
  );
}
