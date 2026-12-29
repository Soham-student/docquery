export type Collection = { id: string; name: string };

export type FileRecord = {
  id: string;
  collection_id: string;
  created_at: string;
  filename: string;
  status: "indexing" | "ready" | "failed";
  error: string | null;
  progress: string | null;
  passages: number;
};

export type Source = {
  number: number;
  document_id: string | null; // null once the file is deleted
  filename: string;
  page: number | null;
  text: string;
};

export type SavedExchange = { id: number; question: string; answer: string; sources: Source[] };

type AskEvent =
  | { name: "sources"; data: Source[] }
  | { name: "token"; data: string }
  | { name: "done"; data: { cited: number[] } }
  | { name: "error"; data: { message: string } };

export const fileUrl = (id: string) => `/api/documents/${id}/file`;

async function request(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch (error) {
    if (init?.signal?.aborted) throw error;
    throw new Error("Can't reach the DocQuery server. Check that it is running.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(
      typeof body?.detail === "string"
        ? body.detail
        : `The server returned an error (${response.status}). Try again.`,
    );
  }
  return response;
}

const postJson = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  isPrivate: async (): Promise<boolean> => (await (await request("/health")).json()).private === true,
  collections: async (): Promise<Collection[]> => (await request("/collections")).json(),
  createCollection: async (name: string): Promise<Collection> =>
    (await request("/collections", postJson({ name }))).json(),
  deleteCollection: (id: string) => request(`/collections/${id}`, { method: "DELETE" }),
  library: async (): Promise<FileRecord[]> => (await request("/documents")).json(),
  upload: (collectionId: string, file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request(`/collections/${collectionId}/documents`, { method: "POST", body });
  },
  exchanges: async (collectionId: string): Promise<SavedExchange[]> =>
    (await request(`/collections/${collectionId}/exchanges`)).json(),
  clearExchanges: (collectionId: string) =>
    request(`/collections/${collectionId}/exchanges`, { method: "DELETE" }),
  suggest: async (collectionId: string): Promise<string[]> =>
    (await request(`/collections/${collectionId}/suggestions`, { method: "POST" })).json(),
  deleteFile: (id: string) => request(`/documents/${id}`, { method: "DELETE" }),
};

export async function* ask(
  collectionId: string,
  question: string,
  signal: AbortSignal,
): AsyncGenerator<AskEvent> {
  const response = await request(`/collections/${collectionId}/ask`, {
    ...postJson({ question }),
    signal,
  });
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += value;
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop()!;
    for (const block of blocks) {
      const [name, data] = block.split("\ndata: ");
      yield { name: name!.replace("event: ", ""), data: JSON.parse(data!) } as AskEvent;
    }
  }
}
