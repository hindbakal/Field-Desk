"""Demo accounts and sample stories, so the app can be tried in one minute. All data is fictional."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Role, Story, StoryEvent, StoryStatus, User
from .security import hash_password

DEMO_PASSWORD = "demo1234"  # noqa: S105 (public demo accounts only)
DEMO_USERS = [
    ("reporter@example.com", "Sam Reporter", Role.reporter),
    ("reporter2@example.com", "Lina Reporter", Role.reporter),
    ("editor@example.com", "Alex Editor", Role.editor),
]


def seed(db: Session) -> None:
    if db.scalar(select(User).limit(1)) is not None:
        return
    users = {}
    for email, name, role in DEMO_USERS:
        users[email] = User(email=email, name=name, role=role, password_hash=hash_password(DEMO_PASSWORD))
        db.add(users[email])
    db.flush()
    reporter = users["reporter@example.com"]
    sample = Story(
        title="Spring flood watch along the Red River",
        body=(
            "Water levels on the Red River rose again overnight, and the city opened two sandbag stations "
            "for residents in low-lying streets. Volunteers worked through the morning while crews checked "
            "the dikes. This is a sample story created for the Field Desk demo."
        ),
        place="Winnipeg, MB",
        latitude=49.8951,
        longitude=-97.1384,
        language="en",
        status=StoryStatus.draft,
        author_id=reporter.id,
    )
    db.add(sample)
    db.flush()
    db.add(StoryEvent(story_id=sample.id, actor_id=reporter.id, action="create", to_status="draft"))
    db.commit()
