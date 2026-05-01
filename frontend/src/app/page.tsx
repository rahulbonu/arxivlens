"use client";

import { useState, useEffect, useRef } from "react";
import PaperSidebar from "@/components/PaperSidebar";
import ChatWindow from "@/components/ChatWindow";
import UploadModal from "@/components/UploadModal";
import { fetchPapers, deletePaper, type Paper } from "@/lib/api";

export default function Home() {
  const [papers, setPapers] = useState<Paper[]>([]);
  const [selectedPaper, setSelectedPaper] = useState<string | null>(null);
  const [showUpload, setShowUpload] = useState(false);
  const refreshRef = useRef<(() => Promise<void>) | undefined>(undefined);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const list = await fetchPapers();
        if (!cancelled) setPapers(list);
      } catch {
        // backend not reachable yet
      }
    }

    refreshRef.current = load;
    load();

    return () => { cancelled = true; };
  }, []);

  async function refresh() {
    await refreshRef.current?.();
  }

  async function handleDelete(paperId: string) {
    await deletePaper(paperId);
    if (selectedPaper === paperId) setSelectedPaper(null);
    await refresh();
  }

  function handleUploaded(paperId: string) {
    setShowUpload(false);
    refresh();
    setSelectedPaper(paperId);
  }

  return (
    <div className="flex h-screen bg-zinc-950 text-white overflow-hidden">
      <PaperSidebar
        papers={papers}
        selected={selectedPaper}
        onSelect={setSelectedPaper}
        onDelete={handleDelete}
        onUploadClick={() => setShowUpload(true)}
      />

      <main className="flex-1 flex flex-col min-w-0">
        <ChatWindow selectedPaper={selectedPaper} />
      </main>

      {showUpload && (
        <UploadModal
          onClose={() => setShowUpload(false)}
          onUploaded={handleUploaded}
        />
      )}
    </div>
  );
}
