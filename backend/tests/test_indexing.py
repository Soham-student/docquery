from app.indexing import split_pages
from app.parsing import Page


def test_passages_fit_the_embedding_model_and_keep_their_source(models):
    text = " ".join(f"Sentence number {i} explains the warranty." for i in range(400))
    passages = split_pages([Page(text, 7)], "col", "doc", "a.pdf", models.count_tokens)
    assert len(passages) > 1
    assert all(models.count_tokens(p.page_content) <= 512 for p in passages)
    assert [p.metadata["chunk_index"] for p in passages] == list(range(len(passages)))
    assert passages[0].metadata == {
        "collection_id": "col", "document_id": "doc", "filename": "a.pdf", "page": 7, "chunk_index": 0,
    }  # fmt: skip


def test_count_tokens_is_not_truncated(models):
    assert models.count_tokens("word " * 1000) > 900
