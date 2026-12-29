import { useState, type FormEvent, type ReactNode } from "react";
import { fileUrl, type Collection, type FileRecord } from "../api";
import { Dialog } from "./Passage";

type Props = {
  collections: Collection[];
  current: Collection;
  library: FileRecord[];
  adding: boolean;
  problem: ReactNode;
  onAdd: () => void;
  onSelect: (id: string) => void;
  onDeleteFile: (file: FileRecord) => void;
  onCreate: (name: string) => Promise<void>;
  onDeleteCollection: () => void;
  onClose: () => void;
};

const FILTER_FROM = 8;

function status(file: FileRecord): string {
  if (file.status === "indexing") return file.progress ?? "Waiting to be read…";
  if (file.status === "failed") return file.error ?? "This file could not be read.";
  const added = new Date(`${file.created_at.replace(" ", "T")}Z`); // SQLite stores UTC
  return `Added ${added.toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" })}`;
}

export function FilesDialog(props: Props) {
  const { collections, current, library, adding, problem } = props;
  const [name, setName] = useState("");
  const [filter, setFilter] = useState("");

  function create(event: FormEvent) {
    event.preventDefault();
    if (name.trim()) void props.onCreate(name.trim());
  }

  const wanted = filter.trim().toLowerCase();
  const groups = [current, ...collections.filter((c) => c.id !== current.id)]
    .map((collection) => ({
      collection,
      files: library.filter(
        (f) => f.collection_id === collection.id && f.filename.toLowerCase().includes(wanted),
      ),
    }))
    .filter((group) => group.files.length > 0 || (!wanted && group.collection === current));

  return (
    <Dialog title="Your files" onClose={props.onClose}>
      {problem}
      {library.length >= FILTER_FROM && (
        <input
          className="find"
          type="search"
          aria-label="Find a file"
          placeholder="Find a file"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
      )}
      {wanted && !groups.length && <p className="note">No file name contains "{filter.trim()}".</p>}
      {groups.map(({ collection, files }) => (
        <section key={collection.id} aria-label={collection.name}>
          <div className="group-head">
            <h3>{collection.name}</h3>
            {collection === current ? (
              <span className="note">Open now</span>
            ) : (
              <button onClick={() => props.onSelect(collection.id)}>Ask these files</button>
            )}
          </div>
          {!files.length && <p className="note">No files here yet.</p>}
          <ul className="files" aria-live="polite">
            {files.map((file) => (
              <li key={file.id} className={file.status}>
                <div>
                  <span className="filename">{file.filename}</span>
                  <span className="status">{status(file)}</span>
                </div>
                <a
                  href={fileUrl(file.id)}
                  target="_blank"
                  rel="noreferrer"
                  aria-label={`Open file ${file.filename}`}
                >
                  {file.filename.toLowerCase().endsWith(".docx") ? "Download" : "Open"}
                </a>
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
          {collection === current && (
            <button className="primary" disabled={adding} onClick={props.onAdd}>
              {adding ? "Adding files…" : `Add files to ${collection.name}`}
            </button>
          )}
        </section>
      ))}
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
          Delete {current.name}
        </button>
      </details>
    </Dialog>
  );
}
