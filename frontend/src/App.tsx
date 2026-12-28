import { useCallback, useEffect, useRef, useState } from "react";
import { api, ask, type Collection, type FileRecord, type Source } from "./api";
import { Chat } from "./components/Chat";
import { CollectionList } from "./components/CollectionList";
import { FilePanel } from "./components/FilePanel";
import { SourcePanel } from "./components/SourcePanel";

export type Exchange = {
  id: number;
  question: string;
  answer: string;
  sources: Source[];
  cited: number[];
  state: "searching" | "writing" | "done" | "stopped" | "error";
  error?: string;
};

const message = (error: unknown) => (error instanceof Error ? error.message : String(error));

export function App() {
  const [collections, setCollections] = useState<Collection[] | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [files, setFiles] = useState<FileRecord[]>([]);
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [open, setOpen] = useState<{ exchangeId: number; source: Source } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const running = useRef<AbortController | null>(null);
  const nextId = useRef(1);
  const selected = collections?.find((c) => c.id === selectedId) ?? null;

  const select = useCallback((id: string | null) => {
    running.current?.abort();
    setSelectedId(id);
    setFiles([]);
    setExchanges([]);
    setOpen(null);
    setProblem(null);
  }, []);

  const loadCollections = useCallback(async () => {
    try {
      const loaded = await api.collections();
      setCollections(loaded);
      setSelectedId((current) => current ?? loaded[0]?.id ?? null);
      setProblem(null);
    } catch (error) {
      setProblem(message(error));
    }
  }, []);

  useEffect(() => void loadCollections(), [loadCollections]);

  // Load the files, and keep checking while any are still being read.
  const [refresh, setRefresh] = useState(0);
  const reading = files.some((f) => f.status === "indexing");
  useEffect(() => {
    if (!selectedId) return;
    let current = true;
    const load = () =>
      api.files(selectedId).then(
        (loaded) => current && setFiles(loaded),
        (error) => current && setProblem(message(error)),
      );
    void load();
    const timer = reading ? setInterval(load, 1500) : undefined;
    return () => {
      current = false;
      clearInterval(timer);
    };
  }, [selectedId, reading, refresh]);

  async function createCollection(name: string) {
    const created = await api.createCollection(name);
    setCollections((all) => [...(all ?? []), created]);
    select(created.id);
  }

  async function deleteCollection(collection: Collection) {
    if (!confirm(`Delete "${collection.name}" and all of its files?`)) return;
    try {
      await api.deleteCollection(collection.id);
      const rest = (collections ?? []).filter((c) => c.id !== collection.id);
      setCollections(rest);
      if (collection.id === selectedId) select(rest[0]?.id ?? null);
    } catch (error) {
      setProblem(message(error));
    }
  }

  async function upload(chosen: File[]) {
    if (!selectedId) return;
    const failures: string[] = [];
    for (const file of chosen) {
      try {
        await api.upload(selectedId, file);
      } catch (error) {
        failures.push(`${file.name}: ${message(error)}`);
      }
      setRefresh((n) => n + 1);
    }
    setProblem(failures.join("\n") || null);
  }

  async function deleteFile(file: FileRecord) {
    if (!confirm(`Delete "${file.filename}"?`)) return;
    try {
      await api.deleteFile(file.id);
    } catch (error) {
      setProblem(message(error));
    }
    setRefresh((n) => n + 1);
  }

  async function submit(question: string) {
    if (!selectedId) return;
    const id = nextId.current++;
    const control = new AbortController();
    running.current = control;
    const update = (change: (e: Exchange) => Partial<Exchange>) =>
      setExchanges((all) => all.map((e) => (e.id === id ? { ...e, ...change(e) } : e)));
    setExchanges((all) => [
      ...all,
      { id, question, answer: "", sources: [], cited: [], state: "searching" },
    ]);
    let finished = false;
    try {
      for await (const event of ask(selectedId, question, control.signal)) {
        if (event.name === "sources") {
          update(() => ({ sources: event.data, state: "writing" }));
        } else if (event.name === "token") {
          update((e) => ({ answer: e.answer + event.data }));
        } else if (event.name === "done") {
          finished = true;
          update(() => ({ cited: event.data.cited, state: "done" }));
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

  return (
    <div className={open ? "app has-source" : "app"}>
      <aside className="library">
        <h1>DocQuery</h1>
        <CollectionList
          collections={collections}
          selectedId={selectedId}
          onSelect={select}
          onCreate={createCollection}
          onDelete={deleteCollection}
        />
        {selected && <FilePanel files={files} onUpload={upload} onDelete={deleteFile} />}
        <p className="privacy">
          Search runs on this computer. Your question and the matching passages go to the answer
          model, and free API plans may use them for training. Don't add private files.
        </p>
      </aside>
      <main>
        {problem && (
          <div className="problem" role="alert">
            <p>{problem}</p>
            <button
              onClick={() => (collections ? setProblem(null) : void loadCollections())}
            >
              {collections ? "Dismiss" : "Try again"}
            </button>
          </div>
        )}
        <Chat
          key={selectedId}
          collection={selected}
          files={files}
          exchanges={exchanges}
          open={open && { exchangeId: open.exchangeId, number: open.source.number }}
          onAsk={submit}
          onStop={() => running.current?.abort()}
          onOpen={(exchangeId, source) => setOpen({ exchangeId, source })}
        />
      </main>
      {open && <SourcePanel source={open.source} onClose={() => setOpen(null)} />}
    </div>
  );
}
