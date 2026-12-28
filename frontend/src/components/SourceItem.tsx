import { lazy, Suspense, useState } from "react";
import type { Source } from "../api";

// The PDF viewer is large, so it loads only when someone opens a page.
const PdfPage = lazy(() => import("./PdfPage").then((m) => ({ default: m.PdfPage })));

export const place = (s: Source) => (s.page ? `${s.filename}, page ${s.page}` : s.filename);

/** PDFs break lines mid-sentence. Join a line to the next when that one starts in lower case. */
const unwrap = (text: string) => text.replace(/[ \t]*\n[ \t]*(?=[a-z])(?!o )/g, " ");

type Props = { id: string; source: Source; open: boolean; onToggle: () => void };

export function SourceItem({ id, source, open, onToggle }: Props) {
  const [showPage, setShowPage] = useState(false);
  const { document_id: documentId, page, text } = source;
  return (
    <li>
      <button className="source" aria-expanded={open} aria-controls={id} onClick={onToggle}>
        <span className="mark">{source.number}</span> {place(source)}
      </button>
      <div id={id} className="passage" hidden={!open}>
        {documentId ? (
          <blockquote>
            <span className="highlight">{unwrap(text)}</span>
          </blockquote>
        ) : (
          <p className="note">This file was deleted, so its text is no longer kept.</p>
        )}
        {documentId && page && (
          <button className="quiet" aria-expanded={showPage} onClick={() => setShowPage(!showPage)}>
            {showPage ? "Hide the page" : "Show it on the page"}
          </button>
        )}
        {open && showPage && documentId && page && (
          <Suspense fallback={<p className="note">Opening the page…</p>}>
            <PdfPage documentId={documentId} page={page} passage={text} />
          </Suspense>
        )}
      </div>
    </li>
  );
}
