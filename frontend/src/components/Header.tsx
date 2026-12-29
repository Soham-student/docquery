import type { Collection, FileRecord } from "../api";

type Props = {
  collections: Collection[];
  selectedId: string | null;
  files: FileRecord[];
  onSelect: (id: string) => void;
  onOpenFiles: () => void;
  onClear: (() => void) | null;
};

export function Header(props: Props) {
  const { collections, selectedId, files, onSelect, onOpenFiles, onClear } = props;
  const failed = files.filter((f) => f.status === "failed").length;
  return (
    <header className="top">
      <h1>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <rect width="24" height="24" rx="4" fill="currentColor" />
          <rect x="4" y="9" width="16" height="6" fill="var(--marker)" />
        </svg>
        DocQuery
      </h1>
      {selectedId && (
        <>
          {onClear && <button className="quiet" onClick={onClear}>Clear chat</button>}
          {collections.length > 1 && (
            <select
              aria-label="Collection"
              value={selectedId}
              onChange={(e) => onSelect(e.target.value)}
            >
              {collections.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
          )}
          <button className="open-files" onClick={onOpenFiles}>
            {files.length === 1 ? "1 file" : `${files.length} files`}
            {failed > 0 && <span className="failed-count">, {failed} not read</span>}
          </button>
        </>
      )}
    </header>
  );
}
