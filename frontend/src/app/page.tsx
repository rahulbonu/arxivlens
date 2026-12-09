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
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const refreshRef = useRef<(() => Promise<void>) | undefined>(undefined);
  const activePaper = papers.find((paper) => paper.paper_id === selectedPaper) ?? null;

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

  function handleSelect(paperId: string | null) {
    setSelectedPaper(paperId);
    setSidebarOpen(false);
  }

  function handleUploaded(paperId: string) {
    setShowUpload(false);
    refresh();
    setSelectedPaper(paperId);
    setSidebarOpen(false);
  }

  return (
    <div className="flex h-screen overflow-hidden bg-stone-950 text-stone-100">
      {sidebarOpen && (
        <button
          type="button"
          aria-label="Close library"
          className="fixed inset-0 z-30 bg-black/55 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <PaperSidebar
        papers={papers}
        selected={selectedPaper}
        open={sidebarOpen}
        onSelect={handleSelect}
        onDelete={handleDelete}
        onUploadClick={() => setShowUpload(true)}
      />

      <main className="flex-1 flex flex-col min-w-0">
        <ChatWindow
          papers={papers}
          selectedPaper={activePaper}
          queryingAll={selectedPaper === null}
          onOpenSidebar={() => setSidebarOpen(true)}
          onUploadClick={() => setShowUpload(true)}
        />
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
