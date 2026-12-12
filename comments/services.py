from django.db import transaction

from audit.models import AuditLog
from audit.services import record_audit

from .models import Comment


def create_comment(*, author, document, content, parent=None):
    with transaction.atomic():
        comment = Comment.objects.create(document=document, author=author, content=content, parent=parent)
        record_audit(
            actor=author,
            action=AuditLog.Action.CREATED,
            instance=comment,
            workspace_id=document.workspace_id,
            changes={"document": str(document.pk), "parent": str(parent.pk) if parent else None},
        )
    return comment


def update_comment(*, comment, actor, content):
    with transaction.atomic():
        comment.content = content
        comment.save(update_fields=["content", "updated_at"])
        record_audit(
            actor=actor,
            action=AuditLog.Action.UPDATED,
            instance=comment,
            workspace_id=comment.document.workspace_id,
        )
    return comment


def delete_comment(*, comment, actor):
    with transaction.atomic():
        record_audit(
            actor=actor,
            action=AuditLog.Action.DELETED,
            instance=comment,
            workspace_id=comment.document.workspace_id,
        )
        comment.delete()
