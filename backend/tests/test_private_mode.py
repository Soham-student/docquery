import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from conftest import make_pdf
from fastapi.testclient import TestClient
from langchain_ollama import ChatOllama
from test_api import ask

from app.answering import explain_error, make_model
from app.config import Settings
from app.main import create_app


def private(**changes):
    # Cloud keys and a cloud backup are set on purpose: private mode must ignore them.
    values = {
        "llm_model": "ollama:tiny:1b",
        "backup_model": "google_genai:gemini-3.8-flash",
        "google_api_key": "g",
        "groq_api_key": "g",
    }
    return Settings(_env_file=None, **{**values, **changes})


def test_a_local_model_never_falls_back_to_the_cloud():
    model = make_model(private())
    assert isinstance(model, ChatOllama)
    assert model.model == "tiny:1b"


def test_a_local_backup_is_allowed_for_a_local_model():
    model = make_model(private(backup_model="ollama:other:1b"))
    assert [type(m) for m in (model.runnable, *model.fallbacks)] == [
        ChatOllama,
        ChatOllama,
    ]


@pytest.fixture
def ollama():
    """A stand-in Ollama that records what it is asked."""
    asked = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            asked.append(
                json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            )
            self.send_response(200)
            self.end_headers()
            for text, done in (("Two years ", False), ("[1].", False), ("", True)):
                message = {"role": "assistant", "content": text}
                line = {"model": "tiny:1b", "message": message, "done": done}
                self.wfile.write(json.dumps(line).encode() + b"\n")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", asked
    server.shutdown()


def test_local_answers_are_not_limited_per_day(tmp_path, index, upload_to, ollama):
    url, asked = ollama
    settings = private(ollama_url=url, data_dir=tmp_path, daily_requests=0)
    with TestClient(create_app(settings, index)) as client:
        assert client.get("/api/health").json()["private"] is True
        collection = client.post("/api/collections", json={"name": "x"}).json()["id"]
        upload_to(
            client, collection, "a.pdf", make_pdf("The warranty lasts two years.")
        )
        events = ask(client, collection)
    assert "".join(d for n, d in events if n == "token") == "Two years [1]."
    assert asked[0]["model"] == "tiny:1b"
    assert "warranty lasts two years" in json.dumps(asked[0]["messages"])


def test_cloud_mode_says_it_is_not_private(client):
    assert client.get("/api/health").json()["private"] is False


def test_local_problems_are_explained():
    missing = Exception('model "tiny:1b" not found (status code: 404)')
    assert "download" in explain_error(missing, private())
    refused = type("ConnectError", (Exception,), {})("refused")
    assert "Ollama" in explain_error(refused, private())
    assert "internet" in explain_error(refused, private(llm_model="google_genai:x"))
