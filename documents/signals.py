from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from audit.models import AuditLog
from audit.services import record_audit

from .models import Document


@receiver(pre_save, sender=Document, dispatch_uid="documents.capture_adding_state")
def capture_adding_state(sender, instance, **kwargs):
    # Django flips ``_state.adding`` to False before post_save fires, so capture it here.
    instance._was_adding = instance._state.adding


@receiver(post_save, sender=Document, dispatch_uid="documents.audit_document_save")
def audit_document_save(sender, instance, **kwargs):
    """Write an AuditLog entry for every Document save, inside the caller's transaction."""
    created = getattr(instance, "_was_adding", kwargs["created"])
    record_audit(
        actor=instance.created_by if created else instance.last_edited_by or instance.created_by,
        action=AuditLog.Action.CREATED if created else AuditLog.Action.UPDATED,
        instance=instance,
        workspace_id=instance.workspace_id,
        changes={"title": instance.title, "status": instance.status},
    )
