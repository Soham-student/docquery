import { useEffect, useRef, type ReactNode } from "react";
import { markEvidence } from "../evidence";

export function Passage({ text, claim }: { text: string; claim: string }) {
  const parts = markEvidence(text, claim);
  return (
    <>
      <blockquote>
        {parts.map((part, i) => (part.marked ? <mark key={i}>{part.text}</mark> : part.text))}
      </blockquote>
      <p className="legend">
        {parts.some((p) => p.marked)
          ? "Marked: the wording closest to the answer."
          : "Nothing here closely matches the answer's wording, so check it carefully."}
      </p>
    </>
  );
}

type DialogProps = { title: string; className?: string; onClose: () => void; children: ReactNode };

export function Dialog({ title, className, onClose, children }: DialogProps) {
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    if (!dialog.current!.open) dialog.current!.showModal();
  }, []);

  return (
    <dialog
      ref={dialog}
      className={className}
      aria-label={title}
      onClose={onClose}
      onClick={(e) => e.target === dialog.current && dialog.current.close()}
    >
      <div className="dialog-body">
        <div className="dialog-head">
          <h2>{title}</h2>
          <button className="quiet" onClick={() => dialog.current!.close()}>Close</button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
