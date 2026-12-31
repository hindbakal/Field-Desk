import io
import struct

import pytest

from app.media import MediaError, save_upload, sniff

from .conftest import JPEG, MP4, PNG, attach, new_story


@pytest.mark.parametrize(
    "head,kind,mime",
    [
        (JPEG, "image", "image/jpeg"),
        (PNG, "image", "image/png"),
        (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image", "image/webp"),
        (MP4, "video", "video/mp4"),
        (struct.pack(">I", 20) + b"ftypqt  ", "video", "video/quicktime"),
    ],
)
def test_sniff_known_types(head, kind, mime):
    found = sniff(head[:32])
    assert (found.kind, found.mime) == (kind, mime)


def test_sniff_rejects_other_files():
    assert sniff(b"%PDF-1.7 ...") is None
    assert sniff(b"MZ\x90\x00 an exe") is None


def test_save_stops_at_the_limit_and_cleans_up(tmp_path):
    big = io.BytesIO(JPEG + b"\x00" * 5000)
    with pytest.raises(MediaError) as exc:
        save_upload(big, tmp_path, max_image=1024, max_video=4096, chunk=512)
    assert exc.value.status_code == 413
    assert list(tmp_path.iterdir()) == []


def test_upload_and_download(client, reporter, editor):
    story = new_story(client, reporter)
    r = attach(client, reporter, story["id"])
    assert r.status_code == 201
    media = r.json()
    assert media["kind"] == "image" and media["caption"] == "At the scene"
    assert client.get(media["url"], headers=editor).content == JPEG


def test_renamed_file_is_rejected(client, reporter):
    story = new_story(client, reporter)
    r = attach(client, reporter, story["id"], content=b"%PDF-1.7 not a photo", name="photo.jpg")
    assert r.status_code == 415


def test_video_has_its_own_limit(client, reporter):
    story = new_story(client, reporter)
    assert attach(client, reporter, story["id"], content=MP4, name="clip.mp4").status_code == 201
    too_big = MP4 + b"\x00" * 5000
    assert attach(client, reporter, story["id"], content=too_big, name="long.mp4").status_code == 413


def test_other_reporter_cannot_see_media(client, reporter, reporter2):
    story = new_story(client, reporter)
    url = attach(client, reporter, story["id"]).json()["url"]
    assert client.get(url, headers=reporter2).status_code == 404
