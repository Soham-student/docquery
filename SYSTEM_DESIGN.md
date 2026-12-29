# DocQuery system design

How DocQuery works, why it is built this way, and where it would break. For setup and results, see the [README](README.md).

**Contents:** [Goals](#1-goals) · [Overview](#2-overview) · [Adding a file](#3-adding-a-file) · [Answering a question](#4-answering-a-question) · [Data](#5-data) · [API](#6-api) · [Decisions](#7-key-decisions) · [Failures](#8-when-things-fail) · [Security](#9-security-and-privacy) · [Testing](#10-testing) · [Scaling](#11-scaling)

## 1. Goals

| Goal | How it is met |
|---|---|
| Answers a reader can check | Every citation opens the exact passage, and PDFs show it on the page |
| No invented sources | Citation numbers are checked against the passages the model was given |
| Files stay on the user's computer | Reading, indexing and search run locally. Only passages go to the cloud model |
| Runs on an ordinary laptop | No GPU. Built and measured on an i5-13500H with 16 GB of memory |
| Free to run | One model request per answer, a daily limit, and a backup model |
| Choices backed by numbers | The main search settings were measured on questions with known answers |

**Not goals:** many users, logins, public hosting, languages other than English.

## 2. Overview

```mermaid
flowchart LR
  user([Browser]) -->|port 8080| web[nginx<br/>React app]
  ai([Claude or another<br/>AI app]) -->|MCP| mcp[MCP server<br/>read only]
  web -->|/api| api[FastAPI backend]
  mcp -->|/api| api
  api --> sql[(SQLite<br/>files, chats, usage)]
  api --> disk[(Disk<br/>original files)]
  api --> qdrant[(Qdrant<br/>passages and vectors)]
  api -->|question, recent chat<br/>and 8 passages| llm{{Gemini or Groq}}
  subgraph laptop [Your computer]
    web
    mcp
    api
    sql
    disk
    qdrant
  end
```

| Part | Job | Why this one |
|---|---|---|
| React, TypeScript, nginx | Interface, streaming, PDF highlighting | nginx also passes `/api` on, so the browser sees one site |
| FastAPI | API, indexing, search, answers | Python has the best tools for documents and models |
| Qdrant | Stores passages and three kinds of vector | Meaning, keyword and ColBERT search in one request, on the laptop |
| SQLite | Collections, file status, chats, daily usage | One file, no server, enough for one user |
| FastEmbed (ONNX) | Runs the search models | Much smaller than PyTorch, and made for CPUs |
| Gemini, or Groq | Writes the answer | Better answers than a model this laptop could run |

## 3. Adding a file

```mermaid
sequenceDiagram
  actor U as User
  participant A as API
  participant S as SQLite
  participant W as Indexing worker
  participant Q as Qdrant
  U->>A: Upload file
  A->>A: Check type, size and duplicates
  A->>S: Save as "indexing"
  A-->>U: 202 Accepted
  A->>W: Add to queue
  W->>W: Read text, using OCR for scanned pages
  W->>S: Progress, such as "page 3 of 20"
  W->>W: Split into 200-token passages
  W->>Q: Store text and vectors
  W->>S: "ready", or "failed" with a reason
  U->>A: Check status every 1.5 s
```

- **One file at a time.** Embedding is heavy, and searches need the processor too.
- **Passages** are 200 tokens with 30 shared between neighbours, and never cross a page, so each has one page number.
- **OCR runs only on pages that have a picture and no text**, up to 50 a file.
- **Passage ids come from the file id and position**, so indexing a file twice overwrites instead of duplicating.
- **Deleting while indexing:** the record goes first. When the worker finishes, it sees the record is gone and removes what it wrote.

## 4. Answering a question

```mermaid
flowchart LR
  q[Question] --> d[Meaning search<br/>bge-small]
  q --> k[Keyword search<br/>BM25]
  d --> f[Merge rankings<br/>top 20]
  k --> f
  f --> c[ColBERT rerank<br/>top 8]
  c --> m{{Cloud model}}
  m --> v[Remove citations<br/>that don't exist]
  v --> s[Stream to browser]
```

Everything before the cloud model runs locally and takes about 0.25 seconds, with a single request to Qdrant.

1. **Meaning search** finds passages that say the same thing in other words. **Keyword search** finds exact codes such as `GV.SC-04`.
2. **Reciprocal rank fusion** merges the two lists by position, because their scores aren't comparable.
3. **ColBERT** compares each word of the question with each word of the 20 candidates. Passage vectors were made at upload, so only the question is processed now.
4. **The model** gets the eight best passages, numbered and marked as untrusted, plus the last three questions and answers.
5. **The citation check** runs on the stream. Text is held back only while it might still become a citation, so the answer keeps flowing.
6. **The browser** renumbers sources in reading order and marks the sentence whose words best match the claim. If nothing is close, it says so.

**Follow-ups:** "Why?" alone finds nothing useful, so search runs twice, with and without the previous question, and ColBERT ranks the combined candidates. This costs no extra model request.

## 5. Data

```mermaid
erDiagram
  COLLECTIONS ||--o{ DOCUMENTS : contains
  COLLECTIONS ||--o{ EXCHANGES : has
  DOCUMENTS ||--o{ PASSAGES : "split into"
  COLLECTIONS {
    text id PK
    text name
  }
  DOCUMENTS {
    text id PK
    text collection_id FK
    text filename
    text sha256 "unique in a collection"
    text status "indexing, ready or failed"
    text progress
    text error
    int passages
  }
  EXCHANGES {
    int id PK
    text collection_id FK
    text question
    text answer
    json sources "cited passages only"
  }
  USAGE {
    text day PK
    int requests
  }
  PASSAGES {
    uuid id PK "kept in Qdrant"
    text page_content
    json metadata "collection, file, page"
    vector dense "384 numbers"
    vector sparse "BM25"
    vector late "96 numbers per token"
  }
```

SQLite is the source of truth and the original files are kept, so **the Qdrant index can always be rebuilt**. On startup, if the index is missing or from an older version, every ready file is indexed again.

Deleting a file removes its record, passages, stored copy and any quoted text in saved answers.

## 6. API

| Method and path | Purpose |
|---|---|
| `GET /api/health` | Status, model and search mode |
| `GET, POST /api/collections` | List or create collections |
| `DELETE /api/collections/{id}` | Delete a collection and everything in it |
| `GET, POST /api/collections/{id}/documents` | List files with their status, or upload one |
| `DELETE /api/documents/{id}` | Delete a file |
| `GET /api/documents` | Every file, across collections |
| `GET /api/documents/{id}/file` | The original file. PDFs and text open in the browser, DOCX downloads |
| `POST /api/collections/{id}/ask` | Ask a question. Replies with server-sent events |
| `GET /api/collections/{id}/search?q=` | Passages only, with no model request |
| `GET, DELETE /api/collections/{id}/exchanges` | Read or clear the chat |
| `POST /api/collections/{id}/suggestions` | Up to three starter questions |

`ask` sends `sources`, then many `token` events, then `done` or `error`.

## 7. Key decisions

| Decision | Instead of | Why | Cost |
|---|---|---|---|
| ColBERT reranking | MiniLM, a cross-encoder | 0.25 s against 1.55 s, finding 48 against 50 of 62 | Files take about twice as long to add |
| 200-token passages | 400 tokens | Same accuracy, half the reranking work | More passages to store |
| Eight passages per answer | Five | Found 19 of 22 new questions, not 16 (MiniLM) | About 600 more tokens a question |
| Qdrant | Pinecone | Local, no account, ColBERT built in | You run a container |
| SQLite | Postgres | One user, no server to manage | One writer at a time |
| Server-sent events | WebSockets | Answers flow one way, over plain HTTP | None that matters here |
| Fast model first, stronger one as backup | The reverse | The stronger one allowed 20 free requests a day and was often busy | Slightly less capable model |
| No agents or knowledge graph | LangGraph, GraphRAG | More requests and waiting for questions that mostly need one lookup | Weaker on questions that join many facts |

The README lists six more ideas that were measured and left out.

## 8. When things fail

| Failure | What happens |
|---|---|
| Damaged, empty, locked or oversized file | Refused or marked failed, with the reason |
| Answer model busy or over its limit | The backup model takes over if no text has arrived yet |
| Connection drops before any text | Tried three times, waiting 1 and then 3 seconds |
| Connection drops midway | An error is shown. Text is never repeated or saved half-finished |
| Daily limit reached | Refused before contacting the model |
| Search finds the wrong passages | The model is told to say it can't find the answer |
| Backend restarts while indexing | The file is marked failed and the user is asked to upload it again |
| Qdrant's data is lost | Rebuilt from the original files at the next start |

## 9. Security and privacy

- **What leaves the computer:** the question, up to three earlier questions and answers, and eight passages. For suggested questions, eight sample passages. Free model plans may train on this.
- **Prompt injection:** passages are labelled as untrusted, can't close their own label, and the model is told to ignore instructions in them. The model has no tools, so a successful attack could spoil an answer but not take an action.
- **Opening originals:** text files are served as plain text only, so a web page hidden in one can't run.
- **Uploads:** type and size limits, a cap on how far a DOCX may unpack, and generated names on disk.
- **Network:** ports open only on `127.0.0.1`. **There are no logins, so it must not be put online as it is.**
- **API key:** stays in `.env`, which git ignores, and is never sent to the browser.
- **MCP server:** can only list and search.

## 10. Testing

| Level | What it covers |
|---|---|
| Backend tests | Real search models and OCR with a stand-in answer model, so no key is needed |
| Interface tests | Which sentence gets marked, and how sources are numbered |
| MCP check | Starts the server and calls it as an AI app would |
| Search quality gate | Fails if fewer than 46 of 62 passages are found |
| Container build | Builds the images and loads OCR inside them |

GitHub Actions runs all of these on every change. Answer quality is checked by hand on ten questions, because a second model as judge would use up the free limit and needs checking itself.

## 11. Scaling

This design suits one person with hundreds of files. These are the first things that would need to change:

```mermaid
flowchart LR
  now[Today<br/>one user] --> team[A team<br/>logins, Postgres,<br/>job queue] --> many[Public service<br/>object storage, Qdrant cluster,<br/>GPU for models, paid model plan]
```

| Limit | First sign | Change |
|---|---|---|
| One indexing worker | Uploads wait behind each other | A job queue with separate workers |
| No logins | Anyone who can reach it sees everything | Accounts, with every query filtered by owner |
| SQLite's single writer | "Database is locked" errors | Postgres |
| Models inside the API | Searches slow down together | A separate model service, on a GPU if needed |
| Free model plan | Daily limit reached | A paid plan with limits for each user |

**Known weak spot:** reworded questions, where search finds 27 of 41. The likely next gain is a stronger embedding model, tested on questions that haven't been used for tuning.
