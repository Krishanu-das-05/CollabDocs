"""Write operations for documents.

Every document save happens inside ``transaction.atomic()`` together with the new
``DocumentVersion`` and the ``AuditLog`` entry written by the post_save signal, so
either all three are committed or none are.
"""

from django.db import transaction

from audit.models import AuditLog
from audit.services import record_audit

from .models import Document, DocumentVersion, Tag


def _resolve_tags(names):
    return [Tag.objects.get_or_create(name=name)[0] for name in names]


def _create_version(document, editor):
    version_number = document.versions.count() + 1
    return DocumentVersion.objects.create(
        document=document,
        version_number=version_number,
        title=document.title,
        content=document.content,
        status=document.status,
        edited_by=editor,
    )


def create_document(*, author, workspace, title, content="", status=Document.Status.DRAFT, tag_names=None):
    with transaction.atomic():
        document = Document.objects.create(
            workspace=workspace,
            title=title,
            content=content,
            status=status,
            created_by=author,
            last_edited_by=author,
        )
        if tag_names:
            document.tags.set(_resolve_tags(tag_names))
        _create_version(document, author)
    return document


def update_document(*, document, editor, tag_names=None, **changes):
    changes.pop("workspace", None)
    with transaction.atomic():
        # Row lock serialises concurrent edits so version numbers stay unique and gap-free.
        document = Document.objects.select_for_update().get(pk=document.pk)
        for field, value in changes.items():
            setattr(document, field, value)
        document.last_edited_by = editor
        document.save()
        if tag_names is not None:
            document.tags.set(_resolve_tags(tag_names))
        _create_version(document, editor)
    return document


def delete_document(*, document, actor):
    with transaction.atomic():
        record_audit(
            actor=actor,
            action=AuditLog.Action.DELETED,
            instance=document,
            workspace_id=document.workspace_id,
            changes={"title": document.title},
        )
        document.delete()


def add_tags(*, document, tag_names, actor):
    with transaction.atomic():
        tags = _resolve_tags(tag_names)
        document.tags.add(*tags)
        record_audit(
            actor=actor,
            action=AuditLog.Action.TAGGED,
            instance=document,
            workspace_id=document.workspace_id,
            changes={"tags": tag_names},
        )
    return document.tags.all()
