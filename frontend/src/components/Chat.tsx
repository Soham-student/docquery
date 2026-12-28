import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import type { FileRecord } from "../api";
import type { Exchange } from "../App";
import { Answer } from "./Answer";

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
  const end = useRef<HTMLDivElement>(null);
  const last = exchanges.at(-1);
  const busy = last?.state === "searching" || last?.state === "writing";
  const ready = files.some((f) => f.status === "ready");
  const reading = adding || files.some((f) => f.status === "indexing");

  // Braces matter: newer browsers return a promise here, which React would treat as clean-up.
  useEffect(() => {
    if (last) end.current?.scrollIntoView({ block: "nearest" });
  }, [last?.id, last?.answer]);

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
    return (
      <main className="start">
        {reading ? (
          <>
            <h2>Reading your files…</h2>
            <p>You can ask a question as soon as the first one is ready.</p>
          </>
        ) : (
          <>
            <h2>Ask your files a question</h2>
            <p>Every answer shows the passages it came from, so you can check it.</p>
            <button className="primary" onClick={onAdd}>Add files</button>
            <p className="note">PDF, DOCX, Markdown or TXT, up to 20 MB. Or drop them anywhere.</p>
          </>
        )}
      </main>
    );
  }

  return (
    <main className={exchanges.length ? "chat" : "chat fresh"}>
      {!exchanges.length && <h2 className="invite">What do you want to know?</h2>}
      <div className="thread">
        {exchanges.map((exchange) => (
          <article key={exchange.id}>
            <h2>{exchange.question}</h2>
            <Answer exchange={exchange} />
          </article>
        ))}
        <div ref={end} />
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
