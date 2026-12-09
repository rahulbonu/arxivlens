"use client";

import { useState, useRef, useEffect } from "react";
import {
  ArrowUp,
  BookMarked,
  ChevronDown,
  ChevronUp,
  FileQuestion,
  Loader2,
  Menu,
  Sparkles,
  Upload,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import { queryPaper, type Chunk, type Paper } from "@/lib/api";

interface Message {
  role: "user" | "assistant";
  content: string;
  chunks?: Chunk[];
}

interface Props {
  papers: Paper[];
  selectedPaper: Paper | null;
  queryingAll: boolean;
  onOpenSidebar: () => void;
  onUploadClick: () => void;
}

const PROMPTS = [
  "What is the main contribution?",
  "Summarize the method.",
  "What are the limitations?",
  "Which results matter most?",
];

export default function ChatWindow({
  papers,
  selectedPaper,
  queryingAll,
  onOpenSidebar,
  onUploadClick,
}: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [expandedChunks, setExpandedChunks] = useState<number | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function send() {
    const question = input.trim();
    if (!question || loading) return;
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: question }]);
    setLoading(true);
    try {
      const result = await queryPaper(question, selectedPaper?.paper_id ?? null);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: result.answer, chunks: result.chunks_used },
      ]);
    } catch (e: unknown) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `Error: ${e instanceof Error ? e.message : "Something went wrong"}`,
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex h-full flex-col bg-[radial-gradient(circle_at_top_left,rgba(16,185,129,0.12),transparent_30%),linear-gradient(180deg,#1c1917_0%,#0c0a09_45%)]">
      <header className="border-b border-stone-800/80 bg-stone-950/72 px-4 py-3 backdrop-blur-xl sm:px-6">
        <div className="flex items-center gap-3">
          <button
            type="button"
            aria-label="Open library"
            onClick={onOpenSidebar}
            className="grid size-10 place-items-center rounded-lg border border-stone-800 text-stone-300 transition hover:bg-stone-900 hover:text-stone-50 lg:hidden"
          >
            <Menu size={18} />
          </button>

          <div className="grid size-10 shrink-0 place-items-center rounded-lg border border-sky-300/20 bg-sky-300/10 text-sky-200">
            <BookMarked size={19} />
          </div>

          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="truncate text-base font-semibold text-stone-50 sm:text-lg">
                {selectedPaper?.title ?? "All papers"}
              </h2>
              <span className="rounded-full border border-stone-700 bg-stone-900 px-2 py-0.5 text-xs text-stone-400">
                {queryingAll ? `${papers.length} papers` : selectedPaper?.arxiv_id ?? "Selected"}
              </span>
            </div>
            <p className="mt-0.5 truncate text-xs text-stone-500">
              {queryingAll ? "Cross-paper search" : selectedPaper?.paper_id}
            </p>
          </div>

          <button
            type="button"
            onClick={onUploadClick}
            className="hidden h-10 items-center gap-2 rounded-lg border border-stone-700 bg-stone-900 px-3 text-sm font-medium text-stone-200 transition hover:bg-stone-800 sm:flex"
          >
            <Upload size={16} />
            Upload
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto px-4 py-5 sm:px-6">
        <div className="mx-auto flex min-h-full w-full max-w-4xl flex-col gap-5">
        {messages.length === 0 && (
          <div className="flex flex-1 flex-col items-center justify-center py-10 text-center">
            <div className="grid size-14 place-items-center rounded-xl border border-amber-300/20 bg-amber-300/10 text-amber-200">
              <FileQuestion size={28} />
            </div>
            <h3 className="mt-4 text-xl font-semibold tracking-tight text-stone-50">
              {papers.length === 0 ? "Add your first paper" : "Ready for questions"}
            </h3>
            <p className="mt-2 max-w-md text-sm leading-6 text-stone-400">
              {papers.length === 0
                ? "Upload a PDF to build the first searchable paper index."
                : selectedPaper
                  ? selectedPaper.title
                  : "Search across the full library."}
            </p>
            {papers.length > 0 && (
              <div className="mt-6 grid w-full max-w-2xl grid-cols-1 gap-2 sm:grid-cols-2">
                {PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => setInput(prompt)}
                    className="min-h-11 rounded-lg border border-stone-800 bg-stone-900/70 px-3 text-left text-sm text-stone-300 transition hover:border-stone-700 hover:bg-stone-900 hover:text-stone-50"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            )}
            {papers.length === 0 && (
              <button
                type="button"
                onClick={onUploadClick}
                className="mt-6 flex h-10 items-center gap-2 rounded-lg bg-emerald-500 px-4 text-sm font-semibold text-emerald-950 transition hover:bg-emerald-400"
              >
                <Upload size={16} />
                Upload PDF
              </button>
            )}
          </div>
        )}

        {messages.map((msg, i) => (
          <div
            key={i}
            className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
          >
            <div
              className={`max-w-[min(46rem,92%)] rounded-2xl px-4 py-3 text-sm leading-6 shadow-sm ${
                msg.role === "user"
                  ? "rounded-br-md bg-sky-500 text-sky-950"
                  : "rounded-bl-md border border-stone-800 bg-stone-900/95 text-stone-100"
              }`}
            >
              {msg.role === "assistant" ? (
                <>
                  <div className="prose prose-invert prose-sm max-w-none prose-p:my-2 prose-li:my-1 prose-strong:text-stone-50">
                    <ReactMarkdown>{msg.content}</ReactMarkdown>
                  </div>

                  {msg.chunks && msg.chunks.length > 0 && (
                    <div className="mt-3 border-t border-stone-800 pt-3">
                      <button
                        type="button"
                        onClick={() => setExpandedChunks(expandedChunks === i ? null : i)}
                        className="flex items-center gap-1.5 text-xs font-medium text-stone-400 transition hover:text-stone-100"
                      >
                        {expandedChunks === i ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                        {msg.chunks.length} source excerpt{msg.chunks.length !== 1 ? "s" : ""}
                      </button>

                      {expandedChunks === i && (
                        <div className="mt-3 space-y-2">
                          {msg.chunks.map((chunk, ci) => (
                            <div
                              key={ci}
                              className="rounded-lg border border-stone-800 bg-stone-950/80 p-3"
                            >
                              <p className="mb-1 text-xs font-medium text-amber-200">
                                [Chunk {ci + 1}] · {chunk.title ?? chunk.paper_id} ·
                                score: {chunk.score.toFixed(2)}
                              </p>
                              <p className="line-clamp-4 text-xs leading-relaxed text-stone-400">
                                {chunk.text}
                              </p>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </>
              ) : (
                msg.content
              )}
            </div>
          </div>
        ))}

        {loading && (
          <div className="flex justify-start">
            <div className="flex items-center gap-2 rounded-2xl rounded-bl-md border border-stone-800 bg-stone-900 px-4 py-3 text-sm text-stone-400">
              <Loader2 size={16} className="animate-spin text-emerald-300" />
              Reading excerpts
            </div>
          </div>
        )}

        <div ref={bottomRef} />
        </div>
      </div>

      <div className="border-t border-stone-800/80 bg-stone-950/80 px-4 py-4 backdrop-blur-xl sm:px-6">
        <form
          onSubmit={(e) => { e.preventDefault(); send(); }}
          className="mx-auto flex max-w-4xl items-end gap-3"
        >
          <div className="flex min-h-12 flex-1 items-center gap-3 rounded-xl border border-stone-700 bg-stone-900 px-4 shadow-lg shadow-black/15 transition-within">
            <Sparkles size={16} className="shrink-0 text-amber-200" />
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
              }}
              placeholder="Ask about methods, claims, equations, or results"
              rows={1}
              className="max-h-32 min-h-6 flex-1 resize-none bg-transparent py-3 text-sm leading-6 text-stone-50 outline-none placeholder:text-stone-500"
            />
          </div>
          <button
            type="submit"
            aria-label="Send question"
            disabled={!input.trim() || loading}
            className="grid size-12 shrink-0 place-items-center rounded-xl bg-sky-400 text-sky-950 shadow-lg shadow-black/20 transition hover:bg-sky-300 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {loading ? <Loader2 size={18} className="animate-spin" /> : <ArrowUp size={18} />}
          </button>
        </form>
      </div>
    </div>
  );
}
