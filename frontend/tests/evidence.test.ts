import assert from "node:assert/strict";
import { test } from "node:test";
import { claimFor, inReadingOrder, markEvidence, tidy } from "../src/evidence.ts";

const passage = `NIST CSWP 29 The NIST

17
o GV.SC-03: Cybersecurity supply chain risk management is integrated
into processes
o GV.SC-04: Suppliers are known and prioritized by criticality`;
const marked = (claim: string) =>
  markEvidence(passage, claim).filter((p) => p.marked).map((p) => p.text.trim());

test("marks the line closest to the claim", () => {
  assert.deepEqual(marked("Suppliers must be known and ranked by how critical they are"), [
    "• GV.SC-04: Suppliers are known and prioritized by criticality",
  ]);
});

test("marks nothing when nothing is close", () => {
  assert.deepEqual(marked("The moon is made of cheese"), []);
});

test("never loses text", () => {
  assert.equal(markEvidence(passage, "x").map((p) => p.text).join(""), tidy(passage));
});

test("numbers sources in the order they are cited", () => {
  const sources = [1, 2, 3].map((number) => ({ number, name: `s${number}` }));
  assert.deepEqual(inReadingOrder("A [3]. B [2][3]. C [9].", sources), {
    text: "A [1]. B [2][1]. C [9].",
    cited: [{ number: 1, name: "s3" }, { number: 2, name: "s2" }],
  });
});

test("finds the sentences that cite a source", () => {
  assert.equal(claimFor("A first [1]. B second. [2] C third [1][3].", 2).trim(), "B second.");
  assert.equal(claimFor("No citations here.", 4), "No citations here.");
});
