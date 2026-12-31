from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..deps import current_user, get_db, require_editor
from ..media import MediaError, save_upload
from ..models import MediaItem, Role, Story, StoryEvent, StoryStatus, User
from ..schemas import ActionIn, EventOut, MediaOut, StoryIn, StoryOut, StoryPatch
from ..workflow import CHECKLIST_MESSAGES, WorkflowError, can_edit, next_status, submit_checklist

router = APIRouter(prefix="/api", tags=["stories"])


def _out(story: Story) -> StoryOut:
    out = StoryOut.model_validate(story)
    out.word_count = len(story.body.split())
    out.media = [MediaOut.model_validate(m).model_copy(update={"url": f"/api/media/{m.id}"}) for m in story.media]
    out.events = [EventOut.model_validate(e).model_copy(update={"actor_name": e.actor.name}) for e in story.events]
    out.missing = submit_checklist(story.title, story.body, len(story.media))
    return out


def _load(db: Session, story_id: int, user: User) -> Story:
    story = db.scalar(
        select(Story)
        .where(Story.id == story_id)
        .options(selectinload(Story.media), selectinload(Story.events).selectinload(StoryEvent.actor))
        .execution_options(populate_existing=True)
    )
    if story is None or (user.role is Role.reporter and story.author_id != user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Story not found.")
    return story


@router.get("/stories", response_model=list[StoryOut])
def list_stories(
    status_filter: StoryStatus | None = Query(default=None, alias="status"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    query = select(Story).options(selectinload(Story.media), selectinload(Story.events).selectinload(StoryEvent.actor))
    if user.role is Role.reporter:
        query = query.where(Story.author_id == user.id)
    if status_filter is not None:
        query = query.where(Story.status == status_filter)
    return [_out(s) for s in db.scalars(query.order_by(Story.updated_at.desc())).all()]


@router.get("/review-queue", response_model=list[StoryOut])
def review_queue(_: User = Depends(require_editor), db: Session = Depends(get_db)):
    """Submitted stories first (oldest waiting first), then approved stories waiting to go live."""
    stories = db.scalars(
        select(Story)
        .where(Story.status.in_([StoryStatus.submitted, StoryStatus.approved]))
        .options(selectinload(Story.media), selectinload(Story.events).selectinload(StoryEvent.actor))
        .order_by(Story.status.desc(), Story.updated_at.asc())
    ).all()
    return [_out(s) for s in stories]


@router.post("/stories", response_model=StoryOut, status_code=201)
def create_story(data: StoryIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role is not Role.reporter:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Stories are filed by reporters.")
    story = Story(**data.model_dump(), author_id=user.id)
    db.add(story)
    db.flush()
    db.add(StoryEvent(story_id=story.id, actor_id=user.id, action="create", from_status=None, to_status=StoryStatus.draft.value))
    db.commit()
    return _out(_load(db, story.id, user))


@router.get("/stories/{story_id}", response_model=StoryOut)
def get_story(story_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _out(_load(db, story_id, user))


@router.patch("/stories/{story_id}", response_model=StoryOut)
def update_story(story_id: int, data: StoryPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    story = _load(db, story_id, user)
    if not can_edit(story.status, user.role, is_author=story.author_id == user.id):
        raise HTTPException(status.HTTP_409_CONFLICT, f"A story that is '{story.status.value}' can't be edited.")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(story, key, value)
    db.commit()
    return _out(_load(db, story_id, user))


@router.post("/stories/{story_id}/actions", response_model=StoryOut)
def act_on_story(story_id: int, data: ActionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    story = _load(db, story_id, user)
    try:
        target = next_status(story.status, data.action, user.role, is_author=story.author_id == user.id, note=data.note)
    except WorkflowError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    if data.action == "submit":
        missing = submit_checklist(story.title, story.body, len(story.media))
        if missing:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, " ".join(CHECKLIST_MESSAGES[m] for m in missing))
    previous = story.status
    story.status = target
    if data.action == "request_changes":
        story.editor_note = data.note.strip()
    if target is StoryStatus.published:
        story.published_at = datetime.now(UTC)
    db.add(
        StoryEvent(
            story_id=story.id,
            actor_id=user.id,
            action=data.action,
            from_status=previous.value,
            to_status=target.value,
            note=data.note.strip(),
        )
    )
    db.commit()
    return _out(_load(db, story_id, user))


@router.delete("/stories/{story_id}", status_code=204)
def delete_story(story_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    story = _load(db, story_id, user)
    if user.role is not Role.reporter or story.status is not StoryStatus.draft:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a reporter's own draft can be deleted.")
    media_dir: Path = request.app.state.settings.media_dir
    for item in story.media:
        (media_dir / item.stored_name).unlink(missing_ok=True)
    db.delete(story)
    db.commit()


@router.post("/stories/{story_id}/media", response_model=MediaOut, status_code=201)
def upload_media(
    story_id: int,
    request: Request,
    file: UploadFile = File(...),
    caption: str = Form(default="", max_length=300),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    story = _load(db, story_id, user)
    if not can_edit(story.status, user.role, is_author=story.author_id == user.id) or user.role is not Role.reporter:
        raise HTTPException(status.HTTP_409_CONFLICT, "Media can only be added while the reporter is working on the story.")
    settings = request.app.state.settings
    try:
        media_type, stored_name, size = save_upload(
            file.file, settings.media_dir, max_image=settings.max_image_bytes, max_video=settings.max_video_bytes
        )
    except MediaError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    item = MediaItem(
        story_id=story.id,
        kind=media_type.kind,
        mime_type=media_type.mime,
        original_name=(file.filename or "upload")[:255],
        stored_name=stored_name,
        size_bytes=size,
        caption=caption.strip(),
    )
    db.add(item)
    db.commit()
    return MediaOut.model_validate(item).model_copy(update={"url": f"/api/media/{item.id}"})


@router.get("/media/{media_id}")
def get_media(media_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = db.get(MediaItem, media_id)
    if item is None or (user.role is Role.reporter and item.story.author_id != user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found.")
    path = request.app.state.settings.media_dir / item.stored_name
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found.")
    return FileResponse(path, media_type=item.mime_type)


@router.delete("/media/{media_id}", status_code=204)
def delete_media(media_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = db.get(MediaItem, media_id)
    if item is None or item.story.author_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found.")
    if not can_edit(item.story.status, user.role, is_author=True):
        raise HTTPException(status.HTTP_409_CONFLICT, "This story is with the editor now.")
    (request.app.state.settings.media_dir / item.stored_name).unlink(missing_ok=True)
    db.delete(item)
    db.commit()
