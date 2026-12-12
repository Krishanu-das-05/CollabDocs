from .models import AuditLog


def record_audit(*, actor, action, instance, workspace_id=None, changes=None):
    """Persist an audit entry. Call it inside the same atomic block as the audited action."""
    return AuditLog.objects.create(
        actor=actor,
        action=action,
        model_name=instance.__class__.__name__,
        object_id=instance.pk,
        workspace_id=workspace_id,
        changes=changes or {},
    )
