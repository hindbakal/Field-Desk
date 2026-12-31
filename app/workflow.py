"""The editorial workflow as a small, pure state machine (no database, easy to test).

draft ──submit──▶ submitted ──approve──▶ approved ──publish──▶ published
  ▲                  │
  └─request_changes──┘  (changes_requested can be edited and submitted again)
"""

from dataclasses import dataclass

from .models import Role
from .models import StoryStatus as S


class WorkflowError(Exception):
    """Raised when an action is not allowed; carries an HTTP-friendly code."""

    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class Transition:
    action: str
    sources: frozenset[S]
    target: S
    role: Role
    note_required: bool = False


TRANSITIONS: dict[str, Transition] = {
    t.action: t
    for t in (
        Transition("submit", frozenset({S.draft, S.changes_requested}), S.submitted, Role.reporter),
        Transition("request_changes", frozenset({S.submitted, S.approved}), S.changes_requested, Role.editor, note_required=True),
        Transition("approve", frozenset({S.submitted}), S.approved, Role.editor),
        Transition("publish", frozenset({S.approved}), S.published, Role.editor),
    )
}

EDITABLE_BY_REPORTER = frozenset({S.draft, S.changes_requested})


def next_status(current: S, action: str, role: Role, *, is_author: bool, note: str = "") -> S:
    transition = TRANSITIONS.get(action)
    if transition is None:
        raise WorkflowError(f"Unknown action '{action}'.", 400)
    if role != transition.role:
        raise WorkflowError(f"Only a {transition.role.value} can {action.replace('_', ' ')} a story.", 403)
    if transition.role is Role.reporter and not is_author:
        raise WorkflowError("Reporters can only submit their own stories.", 403)
    if current not in transition.sources:
        raise WorkflowError(f"A story that is '{current.value}' cannot be sent to '{action}'.")
    if transition.note_required and not note.strip():
        raise WorkflowError("Please explain what needs to change.", 422)
    return transition.target


def can_edit(status: S, role: Role, *, is_author: bool) -> bool:
    if role is Role.editor:
        return status in {S.submitted, S.approved}  # copy edits before publishing
    return is_author and status in EDITABLE_BY_REPORTER


CHECKLIST_MESSAGES = {
    "headline": "The headline needs at least 8 characters.",
    "body": "The story needs at least 30 words.",
    "media": "Attach at least one photo or video from the scene.",
}


def submit_checklist(title: str, body: str, media_count: int) -> list[str]:
    """Codes for what a story still needs before a reporter can submit it (the client translates them)."""
    problems = []
    if len(title.strip()) < 8:
        problems.append("headline")
    if len(body.split()) < 30:
        problems.append("body")
    if media_count == 0:
        problems.append("media")
    return problems
