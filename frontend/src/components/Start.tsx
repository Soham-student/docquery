import { Passage } from "./Passage";

type Props = { reading: boolean; progress: string | null; onAdd: () => void };

export function Start({ reading, progress, onAdd }: Props) {
  return (
    <main className="start">
      <div>
        <h2>Ask your files. Check the answer.</h2>
        <p>Add some documents, ask a question, and see the exact lines the answer came from.</p>
        {reading ? (
          <div role="status">
            <p className="working">{progress ?? "Reading your files"}</p>
            <p className="note">You can ask a question as soon as the first one is ready.</p>
          </div>
        ) : (
          <>
            <button className="primary" onClick={onAdd}>Add files</button>
            <p className="note">Or drop them anywhere. PDF, DOCX, Markdown or TXT, up to 20 MB.</p>
          </>
        )}
      </div>
      <figure>
        <div className="sheet">
          <h3>How long is the warranty?</h3>
          <p className="answer">
            Two years from the day you bought it <span className="mark">1</span>
          </p>
        </div>
        <div className="slip open">
          <p className="source">
            <span className="mark">1</span> kettle-manual.pdf, page 12
          </p>
          <div className="passage">
            <Passage
              text="Keep your receipt in a safe place. The warranty covers every part for two years from the day you bought the kettle. Limescale is not covered."
              claim="warranty two years from the day you bought"
            />
          </div>
        </div>
        <figcaption>An example answer and its source</figcaption>
      </figure>
    </main>
  );
}
