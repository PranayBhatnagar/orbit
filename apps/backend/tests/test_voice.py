"""Voice typing fallback: validation, cleanup of the model's output, and graceful failures."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers.voice import router
from services import voice_service as V

AUDIO = b"\x1aE\xdf\xa3" + b"x" * 2000        # looks like a short webm recording


@pytest.fixture
def client(monkeypatch):
    from services.task_parser_service import task_parser_service as tp
    monkeypatch.setattr(tp, "available", lambda: True)
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def _say(monkeypatch, text):
    seen = {}

    async def fake(audio, mime, language):
        seen.update(size=len(audio), mime=mime, language=language)
        return text

    monkeypatch.setattr(V, "_call_model", fake)
    return seen


def test_transcript_comes_back_as_text(client, monkeypatch):
    seen = _say(monkeypatch, "Fix the login bug by 4 p.m. tomorrow.")
    r = client.post("/voice/transcribe?lang=en-US", content=AUDIO, headers={"content-type": "audio/webm;codecs=opus"})
    assert r.status_code == 200 and r.json() == {"text": "Fix the login bug by 4 p.m. tomorrow.", "engine": "vertex_ai"}
    assert seen["mime"] == "audio/webm" and seen["size"] == len(AUDIO) and seen["language"] == "en-US"


@pytest.mark.parametrize("raw,clean", [
    ("  Hello   there  ", "Hello there"),
    ("Transcript: add a reminder", "add a reminder"),
    ('"quoted speech"', "quoted speech"),
    ("one — two", "one, two"),
    ("[silence]", ""), ("(no speech)", ""), ("", ""), (None, ""),
])
def test_clean_transcript(raw, clean):
    assert V.clean_transcript(raw) == clean


def test_silence_gives_an_empty_text_not_an_error(client, monkeypatch):
    _say(monkeypatch, "[silence]")
    assert client.post("/voice/transcribe", content=AUDIO, headers={"content-type": "audio/webm"}).json()["text"] == ""


def test_rejects_bad_requests(client, monkeypatch):
    _say(monkeypatch, "should not be called")
    ok = {"content-type": "audio/webm"}
    assert client.post("/voice/transcribe", content=b"tiny", headers=ok).status_code == 400                       # too small to hold speech
    assert client.post("/voice/transcribe", content=b"", headers=ok).status_code == 400
    assert client.post("/voice/transcribe", content=AUDIO, headers={"content-type": "text/plain"}).status_code == 415
    assert client.post("/voice/transcribe", content=AUDIO).status_code == 415                                      # no content type
    assert client.post("/voice/transcribe", content=b"x" * (V.MAX_BYTES + 1), headers=ok).status_code == 413


def test_without_the_ai_service_it_says_so(monkeypatch):
    from services.task_parser_service import task_parser_service as tp
    monkeypatch.setattr(tp, "available", lambda: False)
    app = FastAPI()
    app.include_router(router)
    r = TestClient(app).post("/voice/transcribe", content=AUDIO, headers={"content-type": "audio/webm"})
    assert r.status_code == 503 and "AI service" in r.json()["detail"]


def test_model_failures_return_a_generic_message_not_internals(client, monkeypatch):
    async def boom(audio, mime, language):
        raise RuntimeError("secret internal detail: project=abc credentials=/path/key.json")

    monkeypatch.setattr(V, "_call_model", boom)
    r = client.post("/voice/transcribe", content=AUDIO, headers={"content-type": "audio/webm"})
    assert r.status_code == 502 and "secret" not in r.text and "credentials" not in r.text
