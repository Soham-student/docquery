import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import type { FileRecord } from "../api";
import type { Exchange } from "../App";
import { Answer } from "./Answer";
import { Start } from "./Start";

type Props = {
  files: FileRecord[];
  exchanges: Exchange[];
  adding: boolean;
  onAdd: () => void;
  onAsk: (question: string) => void;
  onStop: () => void;
  onSuggest: () => Promise<string[]>;
};

export function Chat({ files, exchanges, adding, onAdd, onAsk, onStop, onSuggest }: Props) {
  const [question, setQuestion] = useState("");
  const thread = useRef<HTMLDivElement>(null);
  const last = exchanges.at(-1);
  const busy = last?.state === "searching" || last?.state === "writing";
  const ready = files.some((f) => f.status === "ready");
  const reading = adding || files.some((f) => f.status === "indexing");

  // Bring each new question to the top, so its answer isn't hidden behind the question box.
  useEffect(() => {
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    thread.current
      ?.querySelector("article:last-of-type")
      ?.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
  }, [last?.id]);

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!question.trim() || busy) return;
    onAsk(question.trim());
    setQuestion("");
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  if (!ready && !exchanges.length) {
    const progress = files.find((f) => f.progress)?.progress ?? null;
    return <Start reading={reading} progress={progress} onAdd={onAdd} />;
  }

  return (
    <main className={exchanges.length ? "chat" : "chat fresh"}>
      {!exchanges.length && <h2 className="invite">What do you want to know?</h2>}
      <div className="thread" ref={thread}>
        {exchanges.map((exchange) => (
          <Answer
            key={exchange.id}
            exchange={exchange}
            latest={exchange === last}
            fileCount={files.filter((f) => f.status === "ready").length}
          />
        ))}
      </div>
      <form className="ask" onSubmit={submit}>
        <textarea
          autoFocus
          aria-label="Your question"
          placeholder="Ask about these files"
          rows={1}
          maxLength={1000}
          disabled={!ready}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={onKeyDown}
        />
        {busy ? (
          <button type="button" onClick={onStop}>Stop</button>
        ) : (
          <button className="primary" disabled={!question.trim() || !ready}>Ask</button>
        )}
      </form>
      {!exchanges.length && <Suggestions onSuggest={onSuggest} onAsk={onAsk} />}
    </main>
  );
}

function Suggestions({ onSuggest, onAsk }: Pick<Props, "onSuggest" | "onAsk">) {
  const [questions, setQuestions] = useState<string[] | null>(null);
  const [note, setNote] = useState<string | null>(null);

  async function load() {
    setNote("Thinking of questions…");
    try {
      const suggested = await onSuggest();
      setQuestions(suggested);
      setNote(suggested.length ? null : "No suggestions this time. Try asking your own question.");
    } catch (error) {
      setNote((error as Error).message);
    }
  }

  return (
    <div className="suggestions" aria-live="polite">
      {note && <p className="note">{note}</p>}
      {questions?.map((q) => <button key={q} onClick={() => onAsk(q)}>{q}</button>)}
      {!questions && note !== "Thinking of questions…" && (
        <button className="quiet" onClick={load}>Suggest questions</button>
      )}
    </div>
  );
}
