import { useEffect, useId, useState } from "react";
import type { Source } from "../api";
import type { Exchange } from "../App";
import { claimFor, inReadingOrder } from "../evidence";
import { place, SourceItem } from "./SourceItem";

const NOT_FOUND = "I couldn't find that in these files.";

/** Wide enough for the sources to sit beside the answer. Matches the breakpoint in styles.css. */
const BESIDE = "(min-width: 64rem)";

type Props = { exchange: Exchange; latest: boolean; isPrivate: boolean; fileCount: number };

export function Answer({ exchange, latest, isPrivate, fileCount }: Props) {
  const { state, error } = exchange;
  const { text: answer, cited } = inReadingOrder(exchange.answer, exchange.sources);
  const [open, setOpen] = useState<number | null>(null);
  const id = useId();
  const parts = answer.split(/(\[\d+\])/);
  const firstCited = cited[0]?.number;

  // People rarely open citations, so where there's room, show the first one without being asked.
  useEffect(() => {
    if (latest && state === "done" && firstCited && matchMedia(BESIDE).matches) setOpen(firstCited);
  }, [latest, state, firstCited]);

  const toggle = (number: number) => setOpen((current) => (current === number ? null : number));

  return (
    <article className={cited.length ? "with-sources" : undefined}>
      <div className="sheet" aria-live="polite" aria-busy={state === "searching" || state === "writing"}>
      <h2>{exchange.question}</h2>
      {state === "searching" && (
        <p className="working">Searching {fileCount === 1 ? "1 file" : `${fileCount} files`}</p>
      )}
      {state === "writing" && !answer && (
        <>
          <p className="working">Writing the answer</p>
          {isPrivate && <p className="note">Your computer is doing the work, so this can take a minute.</p>}
        </>
      )}
      {answer && (
        <p className="answer">
          {parts.map((part, i) => {
            const source = cited.find((s) => part === `[${s.number}]`);
            if (!source) return part;
            return (
              <button
                key={i}
                className="mark"
                aria-label={`Source ${source.number}: ${place(source)}`}
                aria-expanded={open === source.number}
                aria-controls={`${id}-${source.number}`}
                onClick={() => toggle(source.number)}
              >
                {source.number}
              </button>
            );
          })}
        </p>
      )}
      {state === "error" && <p className="answer-error" role="alert">{error}</p>}
      {state === "stopped" && <p className="note">You stopped this answer.</p>}
      {state === "done" && !cited.length && answer.trim() !== NOT_FOUND && (
        <p className="note">This answer doesn't cite a passage, so check it against your files.</p>
      )}
      {state === "done" && <CopyButton answer={answer} cited={cited} />}
      </div>
      {cited.length > 0 && (
        <ul className="sources" aria-label="Sources used">
          {cited.map((s) => (
            <SourceItem
              key={s.number}
              id={`${id}-${s.number}`}
              source={s}
              claim={claimFor(answer, s.number)}
              open={open === s.number}
              onToggle={() => toggle(s.number)}
            />
          ))}
        </ul>
      )}
    </article>
  );
}

function CopyButton({ answer, cited }: { answer: string; cited: Source[] }) {
  const [label, setLabel] = useState("Copy");

  async function copy() {
    const quotes = cited.map((s) => {
      const text = s.text.replace(/\s+/g, " ").trim();
      return `[${s.number}] ${place(s)}${text && `: "${text}"`}`;
    });
    try {
      await navigator.clipboard.writeText([answer, ...(quotes.length ? ["Sources", ...quotes] : [])].join("\n\n"));
      setLabel("Copied");
    } catch {
      setLabel("Couldn't copy");
    }
    setTimeout(() => setLabel("Copy"), 2000);
  }

  return (
    <button className="quiet copy" onClick={copy}>
      {label === "Copy" && cited.length ? "Copy with sources" : label}
    </button>
  );
}
