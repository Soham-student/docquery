import { useCallback, useEffect, useRef, useState } from "react";
import { api, ask, type Collection, type FileRecord, type Source } from "./api";
import { Chat } from "./components/Chat";
import { FilesDialog } from "./components/FilesDialog";
import { Header } from "./components/Header";

export type Exchange = {
  id: string;
  question: string;
  answer: string;
  sources: Source[];
  state: "searching" | "writing" | "done" | "stopped" | "error";
  error?: string;
};

const message = (error: unknown) => (error instanceof Error ? error.message : String(error));

const LAST_USED = "docquery-collection";

export function App() {
  const [collections, setCollections] = useState<Collection[] | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [library, setLibrary] = useState<FileRecord[] | null>(null);
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [showFiles, setShowFiles] = useState(false);
  const [adding, setAdding] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [isPrivate, setIsPrivate] = useState(false); // until known, show the cautious note
  const [problem, setProblem] = useState<string | null>(null);
  const running = useRef<AbortController | null>(null);
  const nextId = useRef(1);
  const picker = useRef<HTMLInputElement>(null);
  const files = (library ?? []).filter((f) => f.collection_id === selectedId);
  const selected = collections?.find((c) => c.id === selectedId) ?? null;

  const select = useCallback((id: string | null) => {
    running.current?.abort();
    setSelectedId(id);
    setExchanges([]);
    setProblem(null);
  }, []);

  const loadCollections = useCallback(async () => {
    try {
      const loaded = await api.collections();
      setCollections(loaded);
      const last = localStorage.getItem(LAST_USED);
      const reopened = loaded.find((c) => c.id === last) ?? loaded[0];
      setSelectedId((current) => current ?? reopened?.id ?? null);
      setProblem(null);
    } catch (error) {
      setProblem(message(error));
    }
  }, []);

  useEffect(() => void loadCollections(), [loadCollections]);
  useEffect(() => void api.isPrivate().then(setIsPrivate, () => {}), []);

  useEffect(() => {
    if (selectedId) localStorage.setItem(LAST_USED, selectedId);
  }, [selectedId]);

  // Load the files, and keep checking while any are still being read.
  const [refresh, setRefresh] = useState(0);
  const reading = (library ?? []).some((f) => f.status === "indexing");
  useEffect(() => {
    let current = true;
    const load = () =>
      api.library().then(
        (loaded) => current && setLibrary(loaded),
        (error) => current && setProblem(message(error)),
      );
    void load();
    const timer = reading ? setInterval(load, 1500) : undefined;
    return () => {
      current = false;
      clearInterval(timer);
    };
  }, [reading, refresh]);

  // Bring back the saved conversation, keeping anything asked while it loads.
  useEffect(() => {
    if (!selectedId) return;
    let current = true;
    api.exchanges(selectedId).then(
      (saved) =>
        current &&
        setExchanges((live) => [
          ...saved.map((e): Exchange => ({ ...e, id: `saved-${e.id}`, state: "done" })),
          ...live.filter((e) => !e.id.startsWith("saved-")),
        ]),
      (error) => current && setProblem(message(error)),
    );
    return () => {
      current = false;
    };
  }, [selectedId]);

  async function clearChat() {
    if (!selectedId || !confirm("Clear this conversation?")) return;
    running.current?.abort();
    try {
      await api.clearExchanges(selectedId);
      setExchanges([]);
    } catch (error) {
      setProblem(message(error));
    }
  }

  async function createCollection(name: string) {
    try {
      const created = await api.createCollection(name);
      setCollections((all) => [...(all ?? []), created]);
      select(created.id);
      return created.id;
    } catch (error) {
      setProblem(message(error));
      return null;
    }
  }

  async function deleteCollection(collection: Collection) {
    if (!confirm(`Delete "${collection.name}" and all of its files?`)) return;
    try {
      await api.deleteCollection(collection.id);
      const rest = (collections ?? []).filter((c) => c.id !== collection.id);
      setCollections(rest);
      setRefresh((n) => n + 1);
      select(rest[0]?.id ?? null);
      setShowFiles(false);
    } catch (error) {
      setProblem(message(error));
    }
  }

  async function upload(chosen: File[]) {
    if (!chosen.length || adding || !collections) return;
    setAdding(true);
    // The first files need no setup: they go into a collection made for them.
    const target = selectedId ?? (await createCollection("My files"));
    if (!target) return setAdding(false);
    const failures: string[] = [];
    for (const file of chosen) {
      try {
        await api.upload(target, file);
      } catch (error) {
        failures.push(`${file.name}: ${message(error)}`);
      }
      setRefresh((n) => n + 1);
    }
    setProblem(failures.join("\n") || null);
    setAdding(false);
  }

  async function deleteFile(file: FileRecord) {
    if (!confirm(`Delete "${file.filename}"?`)) return;
    try {
      await api.deleteFile(file.id);
      setExchanges((all) =>
        all.map((e) => ({
          ...e,
          sources: e.sources.map((s) =>
            s.document_id === file.id ? { ...s, document_id: null, text: "" } : s,
          ),
        })),
      );
    } catch (error) {
      setProblem(message(error));
    }
    setRefresh((n) => n + 1);
  }

  async function submit(question: string) {
    if (!selectedId) return;
    const id = `new-${nextId.current++}`;
    const control = new AbortController();
    running.current = control;
    const update = (change: (e: Exchange) => Partial<Exchange>) =>
      setExchanges((all) => all.map((e) => (e.id === id ? { ...e, ...change(e) } : e)));
    setExchanges((all) => [...all, { id, question, answer: "", sources: [], state: "searching" }]);
    let finished = false;
    try {
      for await (const event of ask(selectedId, question, control.signal)) {
        if (event.name === "sources") {
          update(() => ({ sources: event.data, state: "writing" }));
        } else if (event.name === "token") {
          update((e) => ({ answer: e.answer + event.data }));
        } else if (event.name === "done") {
          finished = true;
          update(() => ({ state: "done" }));
        } else {
          finished = true;
          update(() => ({ state: "error", error: event.data.message }));
        }
      }
      if (!finished) throw new Error("The connection closed before the answer finished. Ask again.");
    } catch (error) {
      if (control.signal.aborted) update(() => ({ state: "stopped" }));
      else update(() => ({ state: "error", error: message(error) }));
    }
  }

  const banner = problem && (
    <div className="problem" role="alert">
      <p>{problem}</p>
      <button onClick={() => (collections ? setProblem(null) : void loadCollections())}>
        {collections ? "Dismiss" : "Try again"}
      </button>
    </div>
  );

  return (
    <div
      className="app"
      onDragOver={(e) => {
        e.preventDefault();
        if (e.dataTransfer.types.includes("Files")) setDragging(true);
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        void upload(Array.from(e.dataTransfer.files));
      }}
    >
      <Header
        collections={collections ?? []}
        selectedId={selectedId}
        files={files}
        onSelect={select}
        onOpenFiles={() => setShowFiles(true)}
        onClear={exchanges.length ? clearChat : null}
      />
      {!showFiles && banner}
      {collections && library && (
        <Chat
          key={selectedId}
          files={files}
          previous={collections
            .map((c) => ({ ...c, count: library.filter((f) => f.collection_id === c.id).length }))
            .filter((c) => c.id !== selectedId && c.count > 0)}
          onSelect={select}
          exchanges={exchanges}
          adding={adding}
          isPrivate={isPrivate}
          onAdd={() => picker.current?.click()}
          onAsk={submit}
          onSuggest={() => api.suggest(selectedId!)}
          onStop={() => running.current?.abort()}
        />
      )}
      <p className="privacy">
        {isPrivate
          ? "Private mode: files, questions and answers stay on this computer."
          : "Your question and the matching passages go to an online AI model, which may train on them. Don't add private files."}
      </p>
      {showFiles && selected && (
        <FilesDialog
          key={`files-${selected.id}`}
          collections={collections ?? []}
          current={selected}
          library={library ?? []}
          onSelect={(id) => {
            select(id);
            setShowFiles(false);
          }}
          adding={adding}
          problem={banner}
          onAdd={() => picker.current?.click()}
          onDeleteFile={deleteFile}
          onCreate={async (name) => void (await createCollection(name))}
          onDeleteCollection={() => void deleteCollection(selected)}
          onClose={() => setShowFiles(false)}
        />
      )}
      {dragging && <div className="drop">Drop to add to {selected?.name ?? "your files"}</div>}
      <input
        ref={picker}
        type="file"
        multiple
        hidden
        accept=".pdf,.docx,.md,.txt"
        onChange={(e) => {
          void upload(Array.from(e.target.files ?? []));
          e.target.value = "";
        }}
      />
    </div>
  );
}
