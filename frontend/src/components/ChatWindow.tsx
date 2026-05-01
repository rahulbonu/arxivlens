"use client";

import { useState, useRef, useEffect } from "react";
import { Send, Loader2, ChevronDown, ChevronUp } from "lucide-react";
import ReactMarkdown from "react-markdown";
import { queryPaper, type Chunk } from "@/lib/api";

interface Message {
  role: "user" | "assistant";
  content: string;
  chunks?: Chunk[];
}

interface Props {
  selectedPaper: string | null;
}

export default function ChatWindow({ selectedPaper }: Props) {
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
      const result = await queryPaper(question, selectedPaper);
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
    <div className="flex flex-col h-full">
      {/* Context badge */}
      <div className="px-6 py-2 border-b border-zinc-800 text-xs text-zinc-500">
        {selectedPaper ? (
          <>Querying <span className="text-indigo-400 font-medium">{selectedPaper}</span></>
        ) : (
          "Querying all papers"
        )}
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-6 py-6 space-y-6">
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full gap-3 text-center">
            <p className="text-zinc-500 text-sm max-w-xs">
              Ask a question about{" "}
              {selectedPaper ? `"${selectedPaper}"` : "any uploaded paper"}.
            </p>
          </div>
        )}

        {messages.map((msg, i) => (
          <div key={i} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-2xl rounded-2xl px-4 py-3 text-sm ${
                msg.role === "user"
                  ? "bg-indigo-600 text-white rounded-br-sm"
                  : "bg-zinc-800 text-zinc-100 rounded-bl-sm"
              }`}
            >
              {msg.role === "assistant" ? (
                <>
                  <div className="prose prose-invert prose-sm max-w-none">
                    <ReactMarkdown>{msg.content}</ReactMarkdown>
                  </div>

                  {msg.chunks && msg.chunks.length > 0 && (
                    <div className="mt-3 border-t border-zinc-700 pt-3">
                      <button
                        onClick={() => setExpandedChunks(expandedChunks === i ? null : i)}
                        className="flex items-center gap-1 text-xs text-zinc-400 hover:text-zinc-200 transition-colors"
                      >
                        {expandedChunks === i ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                        {msg.chunks.length} source excerpt{msg.chunks.length !== 1 ? "s" : ""}
                      </button>

                      {expandedChunks === i && (
                        <div className="mt-2 space-y-2">
                          {msg.chunks.map((chunk, ci) => (
                            <div
                              key={ci}
                              className="bg-zinc-900 rounded-lg p-3 border border-zinc-700"
                            >
                              <p className="text-xs text-indigo-400 font-medium mb-1">
                                [Chunk {ci + 1}] · {chunk.paper_id} · score:{" "}
                                {chunk.score.toFixed(2)}
                              </p>
                              <p className="text-xs text-zinc-400 leading-relaxed line-clamp-4">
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
            <div className="bg-zinc-800 rounded-2xl rounded-bl-sm px-4 py-3">
              <Loader2 size={16} className="text-indigo-400 animate-spin" />
            </div>
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="px-6 py-4 border-t border-zinc-800">
        <form
          onSubmit={(e) => { e.preventDefault(); send(); }}
          className="flex gap-3 items-end"
        >
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
            }}
            placeholder="Ask a question about the paper…"
            rows={1}
            className="flex-1 resize-none bg-zinc-800 border border-zinc-700 rounded-xl px-4 py-3 text-sm text-white placeholder-zinc-500 focus:outline-none focus:border-indigo-500 transition-colors"
          />
          <button
            type="submit"
            disabled={!input.trim() || loading}
            className="p-3 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 disabled:cursor-not-allowed text-white transition-colors"
          >
            <Send size={16} />
          </button>
        </form>
      </div>
    </div>
  );
}
