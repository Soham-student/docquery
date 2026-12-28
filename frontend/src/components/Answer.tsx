import { useId, useState } from "react";
import type { Source } from "../api";
import type { Exchange } from "../App";

const NOT_FOUND = "I couldn't find that in these files.";

const place = (s: Source) => (s.page ? `${s.filename}, page ${s.page}` : s.filename);

export function Answer({ exchange }: { exchange: Exchange }) {
  const { answer, sources, state, error } = exchange;
  const [open, setOpen] = useState<number | null>(null);
  const id = useId();
  const parts = answer.split(/(\[\d+\])/);
  const cited = sources.filter((s) => parts.includes(`[${s.number}]`));
  const toggle = (number: number) => setOpen((current) => (current === number ? null : number));

  return (
    <div aria-live="polite" aria-busy={state === "searching" || state === "writing"}>
      {state === "searching" && <p className="note">Searching your files…</p>}
      {state === "writing" && !answer && <p className="note">Writing an answer…</p>}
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
      {cited.length > 0 && (
        <ul className="sources" aria-label="Sources used">
          {cited.map((s) => (
            <li key={s.number}>
              <button
                className="source"
                aria-expanded={open === s.number}
                aria-controls={`${id}-${s.number}`}
                onClick={() => toggle(s.number)}
              >
                <span className="mark">{s.number}</span> {place(s)}
              </button>
              <blockquote id={`${id}-${s.number}`} hidden={open !== s.number}>
                <span className="highlight">{s.text}</span>
              </blockquote>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
