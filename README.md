# DocQuery

Ask questions about your files and check every answer against its source.

Upload PDF, DOCX, Markdown or TXT files, ask a question, and get an answer with numbered citations. Select a citation to read the exact passage, and for PDFs, see it highlighted on the page. Your conversation is saved, and answers can be copied with their sources. If the files don't contain the answer, DocQuery is told to say so instead of guessing.

Search runs on your computer. Only your question and the best-matching passages go to a cloud model (Gemini or Groq, both with free plans).

## Run it

You need Docker and a free API key from [Google AI Studio](https://aistudio.google.com/apikey) or [Groq](https://console.groq.com/keys).

```sh
cp .env.example .env      # then add your key
docker compose up --build
```

Open http://localhost:8080. The first start downloads about 200 MB of search models.

**Privacy:** free API plans may use what you send for training. Google's free Gemini plan says it does. Don't add private files.

## How it works

```mermaid
flowchart LR
  subgraph Adding a file
    F[File] --> T[Text and page numbers] --> S[200-token passages] --> E[Meaning and keyword vectors]
  end
  E --> Q[(Qdrant)]
  subgraph Asking a question
    A[Question] --> H[Hybrid search, top 20] --> R[Rerank, top 8] --> M[Cloud model] --> C[Citation check] --> W[Streamed answer]
  end
  Q --> H
```

- **Hybrid search** combines meaning (`bge-small-en-v1.5`) with keywords (BM25), so both paraphrases and exact codes like `GV.SC-04` can be found.
- **Reranking** has a second local model (`ms-marco-MiniLM-L-6-v2`) read the question and each of 20 candidates together, then keeps the best eight.
- **Citation check** removes any citation number that doesn't match a passage the model was given. It proves the source exists, not that the model read it correctly, which is why the passage is one click away.
- **Deleting a file** also removes its quoted text from saved answers. The answers themselves stay until you clear the chat.
- **Untrusted files:** passages are marked as data and the model is told to ignore instructions inside them. This lowers the risk of prompt injection but can't rule it out.

Built with LangChain, Qdrant, FastEmbed, FastAPI, SQLite, React and TypeScript.

## Does the search work?

I measured three search methods on questions about three NIST publications (139 pages). A result counts only if one of the eight passages sent to the model contains the exact supporting quote. The 40 original questions were used while choosing settings. The 22 new ones were written afterwards, as a fairer check.

| Search | Original (40) | New (22) | Median time |
|---|---|---|---|
| Meaning only | 26 | 17 | 16 ms |
| Hybrid | 27 | 13 | 31 ms |
| **Hybrid + reranking** | **31** | **19** | **about 0.6 s** |

What this showed:

- Hybrid search with reranking finds the right passage for 50 of 62 questions (81%).
- It found the passage for every question about an exact code or name (21 of 21). Reworded questions are harder (29 of 41).
- Hybrid search without reranking did worse than meaning-only search on the new questions. Keywords help with codes, but can push good passages down when the wording differs. Reranking repairs that.

### What didn't help

| Idea | Original, top 5 (40) | New, top 5 (22) |
|---|---|---|
| **Current setup** | **31** | **16** |
| Rerank 40 candidates instead of 20 | 31 | 15 |
| Add the document title to each passage | 28 | 15 |
| Titles, and rerank 40 | 33 | 16 |
| Different search model (`arctic-embed-s`) | 30 | 16 |
| Different reranker (`jina-reranker-v1-turbo-en`) | 27 | 12 |
| Blend reranker and search order | 27 | 14 |

Titles with 40 candidates gained two on the original questions and none on the new ones, for twice the reranking time, so I left it out. The one change that did help was sending the model eight passages instead of five: 19 instead of 16 on the new questions, with no extra search time.

Reranking first took 9.8 seconds a question on a busy laptop running on battery. Halving passages from 400 to 200 tokens and using 2 processor threads instead of 16 cut that to 1.7 seconds with the same accuracy, and to about 0.6 seconds when the laptop isn't busy.

Read these numbers with care: 62 questions is a small set, so a difference of one or two means little, and the choice of eight passages was made using the new questions. Times are from an i5-13500H.

Run it yourself from `backend/`:

```sh
uv run python -m eval.run_retrieval   # search quality, no API key needed
uv run python -m eval.run_answers     # 10 real answers to read by hand, uses your quota
```

## Limits

- Scanned PDFs are rejected, since there is no text recognition.
- Tables in PDFs may lose their layout.
- Follow-ups use the last question to search and the last three answers for context, so "why?" works but a reference far back in the chat may not.
- The search models are for English.
- There are no logins. It listens only on your own computer and isn't meant to be put on the internet as it is.

## Development

```sh
docker compose up -d qdrant
cd backend && uv run uvicorn app.main:create_app --factory --reload
cd frontend && npm install && npm run dev      # http://localhost:5173
cd backend && uv run pytest                    # no API key or Docker needed
cd frontend && npm test                         # which line of a source gets marked
```

The test documents in `backend/eval/corpus` are works of the US National Institute of Standards and Technology: AI RMF 1.0 (AI 100-1), Cybersecurity Framework 2.0 (CSWP 29) and Zero Trust Architecture (SP 800-207).
