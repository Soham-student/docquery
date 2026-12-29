/** Finds the part of a passage whose wording is closest to what the answer claims. */

const COMMON = new Set(
  "about after also and any are been before being both but can could does each for from had has have how into its more most must not only other our over should some such than that the their them then there these they this those through under was were what when where which while who will with would you your".split(" "),
);

function words(text: string): Set<string> {
  const found = text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];
  // Six letters is a rough stem, so "suppliers" meets "supplier" and "prioritized" meets "priority".
  return new Set(found.filter((w) => w.length > 2 && !COMMON.has(w)).map((w) => w.slice(0, 6)));
}

/** PDFs break lines mid-sentence and leave blank lines behind. Rejoin what belongs together. */
export function tidy(passage: string): string {
  return passage
    .replace(/[ \t]+/g, " ")
    .replace(/ ?\n ?(?=[a-z(])(?!o )/g, " ")
    .replace(/^o (?=\S)/gm, "• ")
    .replace(/\s*\n\s*/g, "\n")
    .trim();
}

/** The sentences of the answer that cite this source, or the whole answer if none stand out. */
export function claimFor(answer: string, number: number): string {
  const citing = answer.split(/(?<=[.!?](?:\s*\[\d+\])*)\s+(?!\[)/).filter((s) => s.includes(`[${number}]`));
  return (citing.length ? citing.join(" ") : answer).replace(/\[\d+\]/g, "");
}

/** Renumber sources 1, 2, 3 in the order the answer cites them, leaving out the uncited ones. */
export function inReadingOrder<T extends { number: number }>(answer: string, sources: T[]) {
  const order: number[] = [];
  const text = answer.replace(/\[(\d+)\]/g, (whole, digits: string) => {
    const number = Number(digits);
    if (!sources.some((s) => s.number === number)) return whole;
    if (!order.includes(number)) order.push(number);
    return `[${order.indexOf(number) + 1}]`;
  });
  const cited = order.map((n, i) => ({ ...sources.find((s) => s.number === n)!, number: i + 1 }));
  return { text, cited };
}

export type Part = { text: string; marked: boolean };

export function markEvidence(passage: string, claim: string): Part[] {
  const wanted = words(claim);
  const parts = tidy(passage).match(/[^\n]+?(?:[.!?](?=\s)\s*|\n|$)/g) ?? [passage];
  const scores = parts.map((part) => [...words(part)].filter((w) => wanted.has(w)).length);
  const best = Math.max(...scores);
  // One shared word proves little. Marking nothing is better than marking the wrong line.
  return parts.map((text, i) => ({
    text,
    marked: best >= 2 && scores[i]! >= Math.max(2, best * 0.75),
  }));
}
