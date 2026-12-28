import pytest
from conftest import make_pdf
from langchain_core.messages import AIMessage, HumanMessage
from test_api import ask

import app.main
from app.answering import build_messages, parse_suggestions


def history(client, collection):
    return client.get(f"/api/collections/{collection}/exchanges").json()


@pytest.fixture
def answered(client, collection, upload, replies):
    document = upload(
        collection, "kettle.pdf", make_pdf("The kettle warranty lasts two years.")
    )
    upload(collection, "office.txt", b"The office is closed on public holidays.")
    replies.append("Two years [1].")
    ask(client, collection, "How long is the kettle warranty?")
    return document


def test_finished_answers_are_kept_with_only_the_cited_sources(
    client, collection, answered
):
    [saved] = history(client, collection)
    assert (saved["question"], saved["answer"]) == (
        "How long is the kettle warranty?",
        "Two years [1].",
    )
    [source] = saved["sources"]
    assert (source["number"], source["document_id"]) == (1, answered["id"])


def test_failed_answers_are_not_kept(client, collection, upload, replies):
    upload(collection, "a.txt", b"The warranty lasts two years.")
    replies.append(Exception("boom"))
    ask(client, collection)
    assert history(client, collection) == []


def test_deleting_a_file_removes_its_text_from_the_history(
    client, collection, answered
):
    client.delete(f"/api/documents/{answered['id']}")
    [source] = history(client, collection)[0]["sources"]
    assert source["text"] == "" and source["document_id"] is None
    assert source["filename"] == "kettle.pdf"


def test_clearing_the_chat(client, collection, answered):
    assert client.delete(f"/api/collections/{collection}/exchanges").status_code == 204
    assert history(client, collection) == []
    assert client.get("/api/collections/missing/exchanges").status_code == 404


def test_follow_up_searches_and_answers_with_the_earlier_question(
    client, collection, answered, replies, monkeypatch
):
    seen = []

    def record(question, passages, earlier):
        seen.append((question, earlier))
        return build_messages(question, passages, earlier)

    monkeypatch.setattr(app.main, "build_messages", record)
    replies.append("Because it says so [1].")
    events = ask(client, collection, "Why?")
    assert events[0][1][0]["filename"] == "kettle.pdf"
    assert seen == [("Why?", [("How long is the kettle warranty?", "Two years [1].")])]


def test_a_change_of_topic_is_still_found(client, collection, answered, replies):
    replies.append("On holidays [1].")
    events = ask(client, collection, "When is the office closed?")
    assert "office.txt" in [s["filename"] for s in events[0][1]]


def test_earlier_turns_lose_their_old_citation_numbers():
    messages = build_messages("Why?", [], [("How long?", "Two years [1][2].")])
    assert messages[1:3] == [HumanMessage("How long?"), AIMessage("Two years.")]


def test_original_file_is_served_only_for_pdfs(client, collection, answered):
    response = client.get(f"/api/documents/{answered['id']}/file")
    assert response.content.startswith(b"%PDF")
    assert response.headers["content-type"] == "application/pdf"
    text = client.get(f"/api/collections/{collection}/documents").json()[1]
    assert client.get(f"/api/documents/{text['id']}/file").status_code == 404
    assert client.get("/api/documents/missing/file").status_code == 404


def test_suggested_questions(client, collection, answered, replies):
    replies.append(
        "1. How long is the warranty?\n- When is the office closed?\n\nNot a question"
    )
    response = client.post(f"/api/collections/{collection}/suggestions")
    assert response.json() == [
        "How long is the warranty?",
        "When is the office closed?",
    ]
    replies.append(Exception("429"))
    failed = client.post(f"/api/collections/{collection}/suggestions")
    assert failed.status_code == 502 and "limit" in failed.json()["detail"]


def test_suggestions_need_a_readable_file(client, collection):
    assert client.post(f"/api/collections/{collection}/suggestions").status_code == 409


def test_at_most_three_suggestions():
    assert len(parse_suggestions("\n".join(f"Question {i}?" for i in range(9)))) == 3
