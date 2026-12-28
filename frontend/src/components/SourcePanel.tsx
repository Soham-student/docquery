import { useEffect, useRef } from "react";
import type { Source } from "../api";

export function SourcePanel({ source, onClose }: { source: Source; onClose: () => void }) {
  const panel = useRef<HTMLElement>(null);

  // Move focus to the passage, and give it back to the citation on close.
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    panel.current?.focus();
    return () => opener?.focus();
  }, [source]);

  return (
    <aside
      ref={panel}
      className="source"
      tabIndex={-1}
      aria-labelledby="source-title"
      onKeyDown={(e) => e.key === "Escape" && onClose()}
    >
      <header>
        <div>
          <h2 id="source-title">{source.filename}</h2>
          <p>{source.page ? `Page ${source.page}` : "This file type has no page numbers"}</p>
        </div>
        <button onClick={onClose}>Close</button>
      </header>
      <blockquote key={`${source.number}-${source.text}`}>
        <span className="highlight">{source.text}</span>
      </blockquote>
    </aside>
  );
}
