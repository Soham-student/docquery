import { useRef, useState, type DragEvent } from "react";
import type { FileRecord } from "../api";

type Props = {
  files: FileRecord[];
  onUpload: (files: File[]) => Promise<void>;
  onDelete: (file: FileRecord) => void;
};

function status(file: FileRecord): string {
  if (file.status === "indexing") return "Reading…";
  if (file.status === "failed") return file.error ?? "This file could not be read.";
  return file.passages === 1 ? "1 passage" : `${file.passages} passages`;
}

export function FilePanel({ files, onUpload, onDelete }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);

  async function add(list: FileList | null) {
    const chosen = Array.from(list ?? []);
    if (!chosen.length || busy) return;
    setBusy(true);
    await onUpload(chosen);
    setBusy(false);
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    void add(event.dataTransfer.files);
  }

  return (
    <section
      aria-labelledby="files-title"
      className={over ? "files over" : "files"}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
    >
      <h2 id="files-title">Files</h2>
      <ul className="rows" aria-live="polite">
        {files.map((file) => (
          <li key={file.id} className={`row file ${file.status}`}>
            <div className="row-main">
              <span className="filename">{file.filename}</span>
              <span className="status">{status(file)}</span>
            </div>
            <button
              className="remove"
              aria-label={`Delete file ${file.filename}`}
              onClick={() => onDelete(file)}
            >
              Delete
            </button>
          </li>
        ))}
      </ul>
      <input
        ref={input}
        type="file"
        multiple
        hidden
        accept=".pdf,.docx,.md,.txt"
        onChange={(e) => {
          void add(e.target.files);
          e.target.value = "";
        }}
      />
      <button className="add" disabled={busy} onClick={() => input.current?.click()}>
        {busy ? "Adding files…" : "Add files"}
      </button>
      <p className="hint">PDF, DOCX, Markdown or TXT, up to 20 MB. You can also drop them here.</p>
    </section>
  );
}
