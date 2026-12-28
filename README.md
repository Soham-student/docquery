# DocQuery

Ask questions about your files and check every answer against its source.

Upload PDF, DOCX, Markdown or TXT files, ask a question, and get an answer with numbered citations. Select a citation to read the exact passage, with its file and page. If the files don't contain the answer, DocQuery is told to say so instead of guessing.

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
    A[Question] --> H[Hybrid search, top 20] --> R[Rerank, top 5] --> M[Cloud model] --> C[Citation check] --> W[Streamed answer]
  end
  Q --> H
```

- **Hybrid search** combines meaning (`bge-small-en-v1.5`) with keywords (BM25), so both paraphrases and exact codes like `GV.SC-04` can be found.
- **Reranking** has a second local model (`ms-marco-MiniLM-L-6-v2`) read the question and each of 20 candidates together, then keeps the best five.
- **Citation check** removes any citation number that doesn't match a passage the model was given. It proves the source exists, not that the model read it correctly, which is why the passage is one click away.
- **Untrusted files:** passages are marked as data and the model is told to ignore instructions inside them. This lowers the risk of prompt injection but can't rule it out.

Built with LangChain, Qdrant, FastEmbed, FastAPI, SQLite, React and TypeScript.

## Does the search work?

I measured three search methods on 40 questions about three NIST publications (139 pages). A result counts only if one of the top five passages contains the exact supporting quote. "Exact" questions use a code or name from the text; "meaning" questions are deliberately reworded.

| Search | Found in top 5 | Exact (15) | Meaning (25) | MRR@5 | Median time |
|---|---|---|---|---|---|
| Meaning only | 24/40 | 12 | 12 | 0.33 | 43 ms |
| Hybrid | 26/40 | 15 | 11 | 0.45 | 84 ms |
| **Hybrid + reranking** | **31/40** | **15** | **16** | **0.63** | **1,744 ms** |

What this showed:

- Keywords fixed every exact question that meaning-only search missed.
- Reranking found five more answers for about 1.7 seconds. The cloud model takes time to reply anyway, so it is on by default. Set `SEARCH_MODE=hybrid` to turn it off.
- Reranking first took 9.8 seconds a question. Halving passages from 400 to 200 tokens and using 2 processor threads instead of all 16 cut that to 1.7 seconds with the same 31/40.

Read these numbers with care: 40 questions is a small set, some are vague on purpose, and passage size was chosen using the same questions. Times are from a laptop (i5-13500H) running on battery.

Run it yourself from `backend/`:

```sh
uv run python -m eval.run_retrieval   # search quality, no API key needed
uv run python -m eval.run_answers     # 10 real answers to read by hand, uses your quota
```

## Limits

- Scanned PDFs are rejected, since there is no text recognition.
- Tables in PDFs may lose their layout.
- Each question stands alone; follow-ups like "why?" don't see earlier answers.
- The search models are for English.
- There are no logins. It listens only on your own computer and isn't meant to be put on the internet as it is.

## Development

```sh
docker compose up -d qdrant
cd backend && uv run uvicorn app.main:create_app --factory --reload
cd frontend && npm install && npm run dev      # http://localhost:5173
cd backend && uv run pytest                    # no API key or Docker needed
```

The test documents in `backend/eval/corpus` are works of the US National Institute of Standards and Technology: AI RMF 1.0 (AI 100-1), Cybersecurity Framework 2.0 (CSWP 29) and Zero Trust Architecture (SP 800-207).
