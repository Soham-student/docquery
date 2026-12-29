import pytest
from conftest import make_pdf
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from test_api import ask

import app.db
from app.config import Settings
from app.main import create_app


class Model:
    asked = 0

    def stream(self, messages):
        Model.asked += 1
        yield AIMessage("Two years [1].")

    def invoke(self, messages):
        Model.asked += 1
        return AIMessage("How long is the warranty?")


@pytest.fixture
def limited(tmp_path, index):
    Model.asked = 0
    settings = Settings(_env_file=None, data_dir=tmp_path, daily_requests=2)
    with TestClient(create_app(settings, index, Model)) as client:
        yield client


def test_the_model_is_never_asked_past_the_daily_limit(limited, upload_to, monkeypatch):
    collection = limited.post("/api/collections", json={"name": "x"}).json()["id"]
    upload_to(limited, collection, "a.pdf", make_pdf("The warranty lasts two years."))
    suggestions = f"/api/collections/{collection}/suggestions"

    assert limited.post(suggestions).status_code == 200
    assert ask(limited, collection)[-1][0] == "done"
    name, data = ask(limited, collection)[-1]
    assert name == "error" and "daily limit of 2" in data["message"]
    refused = limited.post(suggestions)
    assert refused.status_code == 502 and "daily limit" in refused.json()["detail"]
    assert Model.asked == 2

    monkeypatch.setattr(app.db, "today", lambda: "2999-01-01")
    assert ask(limited, collection)[-1][0] == "done"
