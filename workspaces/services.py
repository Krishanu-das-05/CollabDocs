"""Write operations for workspaces. Each one is atomic together with its audit entry."""

from django.db import IntegrityError, transaction

from audit.models import AuditLog
from audit.services import record_audit
from core.exceptions import ConflictError

from .models import Workspace, WorkspaceMember


def create_workspace(*, owner, name, description="", members=()):
    """Create a workspace, add the owner as admin and add any initial members.

    Everything runs in one transaction: if any member insert violates the
    ``unique_workspace_member`` constraint, the workspace itself is rolled back too.
    """
    try:
        with transaction.atomic():
            workspace = Workspace.objects.create(owner=owner, name=name, description=description)
            WorkspaceMember.objects.create(workspace=workspace, user=owner, role=WorkspaceMember.Role.ADMIN)
            for member in members:
                WorkspaceMember.objects.create(workspace=workspace, user=member["user"], role=member["role"])
            record_audit(
                actor=owner,
                action=AuditLog.Action.CREATED,
                instance=workspace,
                workspace_id=workspace.pk,
                changes={"name": name, "initial_members": [str(m["user"].pk) for m in members]},
            )
    except IntegrityError as exc:
        raise ConflictError(
            "A user appears more than once in the workspace members (the owner is added automatically). "
            "The workspace was not created."
        ) from exc
    return workspace


def add_member(*, workspace, user, role, added_by):
    try:
        with transaction.atomic():
            membership = WorkspaceMember.objects.create(workspace=workspace, user=user, role=role)
            record_audit(
                actor=added_by,
                action=AuditLog.Action.MEMBER_ADDED,
                instance=membership,
                workspace_id=workspace.pk,
                changes={"user": str(user.pk), "role": role},
            )
    except IntegrityError as exc:
        raise ConflictError(f"User '{user.username}' is already a member of this workspace.") from exc
    return membership


@transaction.atomic
def update_workspace(*, workspace, actor, **changes):
    for field, value in changes.items():
        setattr(workspace, field, value)
    workspace.save()
    record_audit(
        actor=actor,
        action=AuditLog.Action.UPDATED,
        instance=workspace,
        workspace_id=workspace.pk,
        changes={field: str(value) for field, value in changes.items()},
    )
    return workspace


@transaction.atomic
def deactivate_workspace(*, workspace, actor):
    workspace.is_active = False
    workspace.save(update_fields=["is_active", "updated_at"])
    record_audit(actor=actor, action=AuditLog.Action.DELETED, instance=workspace, workspace_id=workspace.pk)
