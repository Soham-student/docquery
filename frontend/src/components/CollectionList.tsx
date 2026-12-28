import { useState, type FormEvent } from "react";
import type { Collection } from "../api";

type Props = {
  collections: Collection[] | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onCreate: (name: string) => Promise<void>;
  onDelete: (collection: Collection) => void;
};

export function CollectionList({ collections, selectedId, onSelect, onCreate, onDelete }: Props) {
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function create(event: FormEvent) {
    event.preventDefault();
    if (!name.trim()) return;
    try {
      await onCreate(name.trim());
      setName("");
      setError(null);
    } catch (reason) {
      setError((reason as Error).message);
    }
  }

  return (
    <section aria-labelledby="collections-title">
      <h2 id="collections-title">Collections</h2>
      <ul className="rows">
        {collections?.map((collection) => (
          <li key={collection.id} className={collection.id === selectedId ? "row current" : "row"}>
            <button
              className="row-main"
              aria-current={collection.id === selectedId || undefined}
              onClick={() => collection.id !== selectedId && onSelect(collection.id)}
            >
              {collection.name}
            </button>
            <button
              className="remove"
              aria-label={`Delete collection ${collection.name}`}
              onClick={() => onDelete(collection)}
            >
              Delete
            </button>
          </li>
        ))}
      </ul>
      <form className="create" onSubmit={create}>
        <input
          aria-label="New collection name"
          placeholder="New collection name"
          maxLength={80}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <button disabled={!name.trim() || !collections}>Create</button>
      </form>
      {error && <p className="field-error" role="alert">{error}</p>}
    </section>
  );
}
