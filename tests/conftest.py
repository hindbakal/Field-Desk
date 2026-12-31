import io
import struct

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200
MP4 = struct.pack(">I", 24) + b"ftypisom" + b"\x00" * 400
LONG_BODY = " ".join(["word"] * 40)


@pytest.fixture
def settings(tmp_path):
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        media_dir=tmp_path / "media",
        max_image_bytes=1024,
        max_video_bytes=4096,
        seed_demo_data=True,
    )


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


def login(client, email):
    r = client.post("/api/auth/login", json={"email": email, "password": "demo1234"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture
def reporter(client):
    return login(client, "reporter@example.com")


@pytest.fixture
def reporter2(client):
    return login(client, "reporter2@example.com")


@pytest.fixture
def editor(client):
    return login(client, "editor@example.com")


def new_story(client, headers, **extra):
    data = {"title": "Bridge reopens after repairs", "body": LONG_BODY, "place": "Winnipeg, MB", **extra}
    r = client.post("/api/stories", json=data, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def attach(client, headers, story_id, content=JPEG, name="scene.jpg"):
    return client.post(
        f"/api/stories/{story_id}/media",
        headers=headers,
        files={"file": (name, io.BytesIO(content), "application/octet-stream")},
        data={"caption": "At the scene"},
    )


def act(client, headers, story_id, action, note=""):
    return client.post(f"/api/stories/{story_id}/actions", json={"action": action, "note": note}, headers=headers)
