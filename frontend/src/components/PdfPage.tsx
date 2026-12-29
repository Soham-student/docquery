import { getDocument, GlobalWorkerOptions, Util } from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { fileUrl } from "../api";
import { useEffect, useRef, useState } from "react";

GlobalWorkerOptions.workerSrc = workerUrl;

type Item = { str: string; transform: number[]; width: number; height: number };

const squash = (text: string) => text.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");

/** Which text items on the page belong to the passage, ignoring spacing and punctuation. */
export function matchItems(items: string[], passage: string): Set<number> {
  let page = "";
  const owner: number[] = [];
  items.forEach((text, i) => {
    const clean = squash(text);
    page += clean;
    for (let n = 0; n < clean.length; n++) owner.push(i);
  });
  const found = new Set<number>();
  const mark = (text: string) => {
    const at = text ? page.indexOf(text) : -1;
    if (at < 0) return false;
    owner.slice(at, at + text.length).forEach((i) => found.add(i));
    return true;
  };
  // Columns and tables can be read in a different order, so fall back to single lines.
  if (!mark(squash(passage)))
    passage.split("\n").map(squash).filter((line) => line.length >= 12).forEach(mark);
  return found;
}

type Props = { documentId: string; page: number; passage: string };

export function PdfPage({ documentId, page, passage }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [state, setState] = useState<"loading" | "marked" | "unmarked" | "failed">("loading");

  useEffect(() => {
    let current = true;
    const loading = getDocument({ url: fileUrl(documentId) });
    (async () => {
      const pdfPage = await (await loading.promise).getPage(page);
      const target = canvas.current;
      if (!current || !target) return;
      const sharpness = Math.min(window.devicePixelRatio || 1, 2);
      const width = target.parentElement!.clientWidth;
      const scale = (width / pdfPage.getViewport({ scale: 1 }).width) * sharpness;
      const viewport = pdfPage.getViewport({ scale });
      target.width = viewport.width;
      target.height = viewport.height;
      await pdfPage.render({ canvas: target, viewport }).promise;
      const items = (await pdfPage.getTextContent()).items.filter((i) => "str" in i) as Item[];
      if (!current) return;
      const matched = matchItems(items.map((i) => i.str), passage);
      const context = target.getContext("2d")!;
      context.setTransform(1, 0, 0, 1, 0, 0);
      context.globalCompositeOperation = "multiply"; // like a real marker: ink stays readable
      context.fillStyle = "#ffe14d";
      let first = Infinity;
      for (const i of matched) {
        const item = items[i]!;
        const [a, b, c, d, x, y] = Util.transform(viewport.transform, item.transform) as number[];
        const size = Math.hypot(c!, d!);
        context.save();
        context.translate(x!, y!);
        context.rotate(Math.atan2(b!, a!));
        context.fillRect(0, -size, item.width * scale, size * 1.25);
        context.restore();
        first = Math.min(first, y! - size);
      }
      setState(matched.size ? "marked" : "unmarked");
      if (matched.size) {
        const box = target.parentElement!;
        box.scrollTop = Math.max(0, first / sharpness - 40);
      }
    })().catch(() => current && setState("failed"));
    return () => {
      current = false;
      void loading.destroy();
    };
  }, [documentId, page, passage]);

  return (
    <>
      {state === "loading" && <p className="note">Opening the page…</p>}
      {state === "failed" && <p className="note">This page couldn't be opened. The text above is still exact.</p>}
      {state === "unmarked" && <p className="note">The passage is on this page, but can't be highlighted. Scanned pages have no text to mark.</p>}
      <div className="pdf" tabIndex={0} role="group" aria-label={`Page ${page}`} hidden={state === "failed"}>
        <canvas ref={canvas} role="img" aria-label={`Page ${page} of the PDF. The passage is quoted above.`} />
      </div>
    </>
  );
}
