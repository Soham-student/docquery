import { lazy, Suspense, useState } from "react";
import type { Source } from "../api";
import { Dialog, Passage } from "./Passage";

// The PDF viewer is large, so it loads only when someone opens a page.
const PdfPage = lazy(() => import("./PdfPage").then((m) => ({ default: m.PdfPage })));

export const place = (s: Source) => (s.page ? `${s.filename}, page ${s.page}` : s.filename);

type Props = { id: string; source: Source; claim: string; open: boolean; onToggle: () => void };

export function SourceItem({ id, source, claim, open, onToggle }: Props) {
  const [showPage, setShowPage] = useState(false);
  const { document_id: documentId, page, text } = source;
  return (
    <li className={open ? "slip open" : "slip"}>
      <button className="source" aria-expanded={open} aria-controls={id} onClick={onToggle}>
        <span className="mark">{source.number}</span>
        <span>{place(source)}</span>
      </button>
      <div id={id} className="passage" hidden={!open}>
        {documentId ? (
          <Passage text={text} claim={claim} />
        ) : (
          <p className="note">This file was deleted, so its text is no longer kept.</p>
        )}
        {documentId && page && (
          <button onClick={() => setShowPage(true)}>Show it on the page</button>
        )}
      </div>
      {showPage && documentId && page && (
        <Dialog title={place(source)} className="wide" onClose={() => setShowPage(false)}>
          <Suspense fallback={<p className="note">Opening the page…</p>}>
            <PdfPage documentId={documentId} page={page} passage={text} />
          </Suspense>
        </Dialog>
      )}
    </li>
  );
}
