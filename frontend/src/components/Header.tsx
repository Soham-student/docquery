import type { Collection, FileRecord } from "../api";

type Props = {
  collections: Collection[];
  selectedId: string | null;
  files: FileRecord[];
  onSelect: (id: string) => void;
  onOpenFiles: () => void;
};

export function Header({ collections, selectedId, files, onSelect, onOpenFiles }: Props) {
  const failed = files.filter((f) => f.status === "failed").length;
  return (
    <header className="top">
      <h1>DocQuery</h1>
      {selectedId && (
        <>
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
