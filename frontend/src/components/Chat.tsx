import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import type { Collection, FileRecord, Source } from "../api";
import type { Exchange } from "../App";

type Props = {
  collection: Collection | null;
  files: FileRecord[];
  exchanges: Exchange[];
  open: { exchangeId: number; number: number } | null;
  onAsk: (question: string) => void;
  onStop: () => void;
  onOpen: (exchangeId: number, source: Source) => void;
};

const NOT_FOUND = "I couldn't find that in these files.";

export function Chat({ collection, files, exchanges, open, onAsk, onStop, onOpen }: Props) {
  const [question, setQuestion] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const last = exchanges.at(-1);
  const busy = last?.state === "searching" || last?.state === "writing";
  const ready = files.some((f) => f.status === "ready");

  // Braces matter: newer browsers return a promise here, which React would treat as clean-up.
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [last?.id, last?.answer]);

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!question.trim() || busy || !ready) return;
    onAsk(question.trim());
    setQuestion("");
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <div className="chat">
      <div className="thread">
        {!exchanges.length && <Empty collection={collection} files={files} ready={ready} />}
        {exchanges.map((exchange) => (
          <article key={exchange.id} className="exchange">
            <h2 className="question">{exchange.question}</h2>
            <Answer
              exchange={exchange}
              openNumber={open?.exchangeId === exchange.id ? open.number : null}
              onOpen={(source) => onOpen(exchange.id, source)}
            />
          </article>
        ))}
        <div ref={end} />
      </div>
      <form className="ask" onSubmit={submit}>
        <textarea
          aria-label="Your question"
          placeholder={ready ? "Ask about these files" : "Add a file before asking a question"}
          rows={2}
          maxLength={1000}
          disabled={!ready}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={onKeyDown}
        />
        {busy ? (
          <button type="button" onClick={onStop}>Stop</button>
        ) : (
          <button disabled={!question.trim() || !ready}>Ask</button>
        )}
      </form>
    </div>
  );
}

function Empty({ collection, files, ready }: Pick<Props, "collection" | "files"> & { ready: boolean }) {
  if (!collection)
    return <Prompt title="Create a collection" text="A collection holds the files you want to ask about. Name one on the left to begin." />;
  if (ready)
    return <Prompt title={`Ask about ${collection.name}`} text="Each answer marks the passages it came from. Select a yellow number to read the original text." />;
  if (files.some((f) => f.status === "indexing"))
    return <Prompt title="Reading your files" text="You can ask a question as soon as the first one is ready." />;
  return <Prompt title={`Add files to ${collection.name}`} text="Answers will come only from the files you add here." />;
}

const Prompt = ({ title, text }: { title: string; text: string }) => (
  <div className="empty">
    <h2>{title}</h2>
    <p>{text}</p>
  </div>
);

type AnswerProps = {
  exchange: Exchange;
  openNumber: number | null;
  onOpen: (source: Source) => void;
};

function Answer({ exchange, openNumber, onOpen }: AnswerProps) {
  const { answer, sources, cited, state, error } = exchange;
  const place = (s: Source) => (s.page ? `${s.filename}, page ${s.page}` : s.filename);
  const mark = (source: Source, key: number) => (
    <button
      key={key}
      className="mark"
      aria-label={`Source ${source.number}: ${place(source)}`}
      aria-pressed={source.number === openNumber}
      onClick={() => onOpen(source)}
    >
      {source.number}
    </button>
  );

  return (
    <div aria-live="polite" aria-busy={state === "searching" || state === "writing"}>
      {state === "searching" && <p className="progress">Searching your files…</p>}
      {state === "writing" && !answer && <p className="progress">Writing an answer…</p>}
      {answer && (
        <p className="answer">
          {answer.split(/(\[\d+\])/).map((part, i) => {
            const source = sources.find((s) => part === `[${s.number}]`);
            return source ? mark(source, i) : part;
          })}
        </p>
      )}
      {state === "error" && <p className="answer-error" role="alert">{error}</p>}
      {state === "stopped" && <p className="note">You stopped this answer.</p>}
      {state === "done" && !cited.length && answer.trim() !== NOT_FOUND && (
        <p className="note">This answer doesn't cite a passage, so check it against your files.</p>
      )}
      {cited.length > 0 && (
        <ul className="cited" aria-label="Sources used">
          {sources.filter((s) => cited.includes(s.number)).map((s) => (
            <li key={s.number}>
              {mark(s, s.number)} {place(s)}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
