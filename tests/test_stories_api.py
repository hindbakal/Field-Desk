from .conftest import LONG_BODY, act, attach, new_story


def test_login_and_me(client, reporter):
    assert client.get("/api/auth/me", headers=reporter).json()["role"] == "reporter"


def test_wrong_password_and_missing_token(client):
    assert client.post("/api/auth/login", json={"email": "editor@example.com", "password": "nope"}).status_code == 401
    assert client.get("/api/stories").status_code == 401
    assert client.get("/api/stories", headers={"Authorization": "Bearer forged"}).status_code == 401


def test_full_editorial_flow(client, reporter, editor):
    story = new_story(client, reporter)
    assert story["status"] == "draft"
    assert story["missing"] == ["media"]

    refused = act(client, reporter, story["id"], "submit")  # no media yet
    assert refused.status_code == 422 and "photo or video" in refused.json()["detail"]
    attach(client, reporter, story["id"])
    assert act(client, reporter, story["id"], "submit").json()["status"] == "submitted"

    queue = client.get("/api/review-queue", headers=editor).json()
    assert [s["id"] for s in queue] == [story["id"]]

    r = act(client, editor, story["id"], "request_changes", note="Add the mayor's quote.")
    assert r.json()["status"] == "changes_requested"
    assert r.json()["editor_note"] == "Add the mayor's quote."

    patched = client.patch(f"/api/stories/{story['id']}", headers=reporter, json={"body": LONG_BODY + " Quote added."})
    assert patched.status_code == 200
    act(client, reporter, story["id"], "submit")
    act(client, editor, story["id"], "approve")
    published = act(client, editor, story["id"], "publish").json()
    assert published["status"] == "published" and published["published_at"]

    actions = [e["action"] for e in published["events"]]
    assert actions == ["create", "submit", "request_changes", "submit", "approve", "publish"]
    assert published["events"][2]["actor_name"] == "Alex Editor"


def test_reporters_only_see_their_own_stories(client, reporter, reporter2):
    story = new_story(client, reporter)
    assert client.get(f"/api/stories/{story['id']}", headers=reporter2).status_code == 404
    assert all(s["author"]["email"] == "reporter2@example.com" for s in client.get("/api/stories", headers=reporter2).json())


def test_editor_cannot_file_and_reporter_cannot_review(client, reporter, editor):
    assert client.post("/api/stories", json={"title": "x"}, headers=editor).status_code == 403
    assert client.get("/api/review-queue", headers=reporter).status_code == 403
    story = new_story(client, reporter)
    attach(client, reporter, story["id"])
    act(client, reporter, story["id"], "submit")
    assert act(client, reporter, story["id"], "approve").status_code == 403


def test_story_is_locked_while_with_the_editor(client, reporter):
    story = new_story(client, reporter)
    attach(client, reporter, story["id"])
    act(client, reporter, story["id"], "submit")
    assert client.patch(f"/api/stories/{story['id']}", headers=reporter, json={"title": "Changed"}).status_code == 409
    assert attach(client, reporter, story["id"]).status_code == 409
    assert client.delete(f"/api/stories/{story['id']}", headers=reporter).status_code == 409


def test_delete_draft_removes_its_files(client, reporter, settings):
    story = new_story(client, reporter)
    attach(client, reporter, story["id"])
    assert any(settings.media_dir.iterdir())
    assert client.delete(f"/api/stories/{story['id']}", headers=reporter).status_code == 204
    assert not any(settings.media_dir.iterdir())


def test_validation(client, reporter):
    r = client.post("/api/stories", json={"title": "x", "latitude": 120}, headers=reporter)
    assert r.status_code == 422
    r = client.post("/api/stories", json={"title": "x", "language": "de"}, headers=reporter)
    assert r.status_code == 422


def test_status_filter(client, reporter, editor):
    s1 = new_story(client, reporter)
    new_story(client, reporter, title="Second story in draft")
    attach(client, reporter, s1["id"])
    act(client, reporter, s1["id"], "submit")
    submitted = client.get("/api/stories?status=submitted", headers=editor).json()
    assert [s["id"] for s in submitted] == [s1["id"]]
