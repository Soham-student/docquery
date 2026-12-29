import pytest
from langchain_core.documents import Document

FACTS = [
    "The warranty on the kettle lasts for two years.",
    "Error code QX-4471 means the water filter is blocked.",
    "Our office is closed on public holidays.",
    "Bananas are rich in potassium.",
]


def add(index, collection_id, document_id, texts):
    index.add([
        Document(t, metadata={"collection_id": collection_id, "document_id": document_id, "chunk_index": i})
        for i, t in enumerate(texts)
    ])  # fmt: skip


@pytest.mark.parametrize("mode", ["dense", "hybrid", "hybrid_rerank", "hybrid_colbert"])
def test_every_mode_finds_the_right_passage(index, mode):
    add(index, "a", "d1", FACTS)
    assert (
        index.search("a", "How long is the kettle guaranteed?", mode)[0].page_content
        == FACTS[0]
    )
    assert index.search("a", "QX-4471", mode)[0].page_content == FACTS[1]


@pytest.mark.parametrize("mode", ["dense", "hybrid", "hybrid_rerank", "hybrid_colbert"])
def test_collections_never_mix(index, mode):
    add(index, "a", "d1", FACTS[:1])
    add(index, "b", "d2", FACTS[1:])
    found = index.search("b", "How long is the kettle guaranteed?", mode)
    assert {p.metadata["collection_id"] for p in found} == {"b"}
    assert index.search("missing", "kettle", mode) == []


def test_deleting_a_document_leaves_the_others(index):
    add(index, "a", "d1", FACTS[:2])
    add(index, "a", "d2", FACTS[2:])
    index.delete_document("d1")
    assert {
        p.metadata["document_id"] for p in index.search("a", "kettle", "hybrid")
    } == {"d2"}


def test_adding_the_same_document_twice_does_not_duplicate(index):
    add(index, "a", "d1", FACTS)
    add(index, "a", "d1", FACTS)
    assert len(index.search("a", "kettle", "hybrid", k=20)) == len(FACTS)


@pytest.mark.parametrize("mode", ["hybrid_rerank", "hybrid_colbert"])
def test_a_follow_up_searches_with_and_without_the_previous_question(index, mode):
    add(index, "a", "d1", FACTS)
    found = index.search(
        "a", "Why?", mode, previous="How long is the kettle guaranteed?"
    )
    assert found[0].page_content == FACTS[0]
    found = index.search(
        "a", "What does QX-4471 mean?", mode, previous="When is the office open?"
    )
    assert FACTS[1] in [p.page_content for p in found[:2]]
