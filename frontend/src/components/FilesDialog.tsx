import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import type { Collection, FileRecord } from "../api";

type Props = {
  collection: Collection;
  files: FileRecord[];
  adding: boolean;
  problem: ReactNode;
  onAdd: () => void;
  onDeleteFile: (file: FileRecord) => void;
  onCreate: (name: string) => Promise<void>;
  onDeleteCollection: () => void;
  onClose: () => void;
};

function status(file: FileRecord): string {
  if (file.status === "indexing") return "Reading…";
  if (file.status === "failed") return file.error ?? "This file could not be read.";
  return "Ready";
}

export function FilesDialog(props: Props) {
  const { collection, files, adding, problem } = props;
  const dialog = useRef<HTMLDialogElement>(null);
  const [name, setName] = useState("");

  useEffect(() => {
    if (!dialog.current!.open) dialog.current!.showModal();
  }, []);

  function create(event: FormEvent) {
    event.preventDefault();
    if (name.trim()) void props.onCreate(name.trim());
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby="files-title"
      onClose={props.onClose}
      onClick={(e) => e.target === dialog.current && dialog.current.close()}
    >
      <div className="dialog-body">
        <div className="dialog-head">
          <h2 id="files-title">{collection.name}</h2>
          <button className="quiet" onClick={() => dialog.current!.close()}>Close</button>
        </div>
        {problem}
        <ul className="files" aria-live="polite">
          {files.map((file) => (
            <li key={file.id} className={file.status}>
              <div>
                <span className="filename">{file.filename}</span>
                <span className="status">{status(file)}</span>
              </div>
              <button
                className="quiet"
                aria-label={`Delete file ${file.filename}`}
                onClick={() => props.onDeleteFile(file)}
              >
                Delete
              </button>
            </li>
          ))}
        </ul>
        <button className="primary" disabled={adding} onClick={props.onAdd}>
          {adding ? "Adding files…" : "Add files"}
        </button>
        <details>
          <summary>Collections</summary>
          <p>Keep unrelated files apart. Answers come from one collection at a time.</p>
          <form onSubmit={create}>
            <input
              aria-label="New collection name"
              placeholder="New collection"
              maxLength={80}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <button disabled={!name.trim()}>Create</button>
          </form>
          <button className="quiet danger" onClick={props.onDeleteCollection}>
            Delete this collection
          </button>
        </details>
      </div>
    </dialog>
  );
}
