import { useId, useState } from "react";
import type { Source } from "../api";
import type { Exchange } from "../App";
import { place, SourceItem } from "./SourceItem";

const NOT_FOUND = "I couldn't find that in these files.";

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
            <SourceItem
              key={s.number}
              id={`${id}-${s.number}`}
              source={s}
              open={open === s.number}
              onToggle={() => toggle(s.number)}
            />
          ))}
        </ul>
      )}
      {state === "done" && <CopyButton answer={answer} cited={cited} />}
    </div>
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
