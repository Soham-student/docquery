import { useState, type FormEvent, type ReactNode } from "react";
import type { Collection, FileRecord } from "../api";
import { Dialog } from "./Passage";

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
  if (file.status === "indexing") return file.progress ?? "Waiting to be read…";
  if (file.status === "failed") return file.error ?? "This file could not be read.";
  return "Ready";
}

export function FilesDialog(props: Props) {
  const { collection, files, adding, problem } = props;
  const [name, setName] = useState("");

  function create(event: FormEvent) {
    event.preventDefault();
    if (name.trim()) void props.onCreate(name.trim());
  }

  return (
    <Dialog title={collection.name} onClose={props.onClose}>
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
    </Dialog>
  );
}
