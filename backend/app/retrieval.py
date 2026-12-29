"""Search: local embedding models plus Qdrant."""

import uuid
from collections.abc import Callable
from functools import cached_property
from itertools import zip_longest
from pathlib import Path

from fastembed import TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_qdrant import FastEmbedSparse, QdrantVectorStore, RetrievalMode
from qdrant_client import QdrantClient, models
from tokenizers import Tokenizer

from app.config import SearchMode

DENSE_MODEL = "BAAI/bge-small-en-v1.5"
DENSE_SIZE = 384
SPARSE_MODEL = "Qdrant/bm25"
RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"

STORE = "passages"
CANDIDATES = 20
PASSAGES = 8

# Measured on a 12-core laptop: 2 threads rerank more than twice as fast as the default of all cores.
THREADS = 2


class DenseEmbeddings(Embeddings):
    def __init__(self, model: TextEmbedding):
        self.model = model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self.model.embed(texts, batch_size=8)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self.model.query_embed(text))).tolist()


class Models:
    """The local models, downloaded to cache_dir on first use."""

    def __init__(self, cache_dir: Path):
        self.cache_dir = str(cache_dir)
        model = TextEmbedding(DENSE_MODEL, cache_dir=self.cache_dir, threads=THREADS)
        self.dense = DenseEmbeddings(model)
        self.sparse = FastEmbedSparse(SPARSE_MODEL, cache_dir=self.cache_dir)
        # The model's own tokenizer stops counting at 512, so count with a copy that doesn't.
        tokenizer = Tokenizer.from_str(model.model.tokenizer.to_str())
        tokenizer.no_truncation()
        tokenizer.no_padding()
        self.count_tokens: Callable[[str], int] = lambda text: len(
            tokenizer.encode(text).ids
        )

    @cached_property
    def reranker(self) -> TextCrossEncoder:
        return TextCrossEncoder(RERANK_MODEL, cache_dir=self.cache_dir, threads=THREADS)


def _where(field: str, value: str) -> models.Filter:
    return models.Filter(
        must=[
            models.FieldCondition(
                key=f"metadata.{field}", match=models.MatchValue(value=value)
            )
        ]
    )


class SearchIndex:
    def __init__(self, client: QdrantClient, local_models: Models):
        self.client = client
        self.models = local_models
        if not client.collection_exists(STORE):
            client.create_collection(
                STORE,
                vectors_config={
                    "dense": models.VectorParams(
                        size=DENSE_SIZE, distance=models.Distance.COSINE
                    )
                },
                sparse_vectors_config={
                    # BM25 needs word rarity, which Qdrant works out at search time.
                    "sparse": models.SparseVectorParams(modifier=models.Modifier.IDF)
                },
            )
            for field in ("collection_id", "document_id"):
                client.create_payload_index(
                    STORE, f"metadata.{field}", models.PayloadSchemaType.KEYWORD
                )
        self._dense = self._store(RetrievalMode.DENSE)
        self._hybrid = self._store(RetrievalMode.HYBRID)

    def _store(self, mode: RetrievalMode) -> QdrantVectorStore:
        return QdrantVectorStore(
            self.client, STORE, embedding=self.models.dense, sparse_embedding=self.models.sparse,
            retrieval_mode=mode, vector_name="dense", sparse_vector_name="sparse",
        )  # fmt: skip

    def add(self, passages: list[Document]) -> None:
        # Fixed ids make a repeated add overwrite instead of duplicate.
        ids = [
            str(
                uuid.uuid5(uuid.NAMESPACE_OID, f"{m['document_id']}:{m['chunk_index']}")
            )
            for m in (p.metadata for p in passages)
        ]
        self._hybrid.add_documents(passages, ids=ids)

    def sample(self, collection_id: str, count: int) -> list[Document]:
        """Passages from across the collection. Ids are hashes, so their order is arbitrary."""
        points, _ = self.client.scroll(
            STORE, _where("collection_id", collection_id), limit=count
        )
        return [
            Document(p.payload["page_content"], metadata=p.payload["metadata"])
            for p in points
        ]

    def delete_document(self, document_id: str) -> None:
        self.client.delete(
            STORE, models.FilterSelector(filter=_where("document_id", document_id))
        )

    def delete_collection(self, collection_id: str) -> None:
        self.client.delete(
            STORE, models.FilterSelector(filter=_where("collection_id", collection_id))
        )

    def search(
        self,
        collection_id: str,
        question: str,
        mode: SearchMode,
        k: int = PASSAGES,
        previous: str = "",
    ) -> list[Document]:
        """`previous` is the question before this one, so that "why?" finds something."""
        store = self._dense if mode == "dense" else self._hybrid
        limit = CANDIDATES if mode == "hybrid_rerank" else k
        where = _where("collection_id", collection_id)
        if previous:
            # Half with the earlier question and half without, in case the topic changed.
            combined = f"{previous} {question}"
            half = (limit + 1) // 2
            pairs = zip_longest(
                store.similarity_search(question, half, filter=where),
                store.similarity_search(combined, half, filter=where),
            )
            unique = {p.metadata["_id"]: p for pair in pairs for p in pair if p}
            found, question = list(unique.values()), combined
        else:
            found = store.similarity_search(question, limit, filter=where)
        if mode != "hybrid_rerank" or not found:
            return found
        scores = self.models.reranker.rerank(question, [p.page_content for p in found])
        ranked = sorted(zip(scores, found), key=lambda pair: pair[0], reverse=True)
        return [passage for _, passage in ranked[:k]]
