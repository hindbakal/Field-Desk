import pytest

from app.models import Role
from app.models import StoryStatus as S
from app.workflow import WorkflowError, can_edit, next_status, submit_checklist


def test_happy_path():
    s = next_status(S.draft, "submit", Role.reporter, is_author=True)
    s = next_status(s, "approve", Role.editor, is_author=False)
    assert next_status(s, "publish", Role.editor, is_author=False) is S.published


def test_changes_requested_can_be_resubmitted():
    s = next_status(S.submitted, "request_changes", Role.editor, is_author=False, note="Add a quote")
    assert s is S.changes_requested
    assert next_status(s, "submit", Role.reporter, is_author=True) is S.submitted


@pytest.mark.parametrize(
    "current,action,role,code",
    [
        (S.draft, "publish", Role.editor, 409),  # cannot skip review
        (S.submitted, "approve", Role.reporter, 403),  # reporters do not approve
        (S.draft, "submit", Role.editor, 403),
        (S.published, "request_changes", Role.editor, 409),
        (S.draft, "fly", Role.editor, 400),
    ],
)
def test_refused_transitions(current, action, role, code):
    with pytest.raises(WorkflowError) as exc:
        next_status(current, action, role, is_author=True, note="x")
    assert exc.value.status_code == code


def test_request_changes_needs_a_note():
    with pytest.raises(WorkflowError) as exc:
        next_status(S.submitted, "request_changes", Role.editor, is_author=False, note="  ")
    assert exc.value.status_code == 422


def test_reporter_cannot_submit_someone_elses_story():
    with pytest.raises(WorkflowError):
        next_status(S.draft, "submit", Role.reporter, is_author=False)


def test_edit_rules():
    assert can_edit(S.draft, Role.reporter, is_author=True)
    assert not can_edit(S.submitted, Role.reporter, is_author=True)
    assert not can_edit(S.draft, Role.reporter, is_author=False)
    assert can_edit(S.submitted, Role.editor, is_author=False)
    assert not can_edit(S.published, Role.editor, is_author=False)


def test_submit_checklist():
    assert submit_checklist("Short", "too few words", 0) == ["headline", "body", "media"]
    assert submit_checklist("A long enough headline", " ".join(["w"] * 30), 1) == []
