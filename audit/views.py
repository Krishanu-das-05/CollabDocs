from django.db.models import Q
from rest_framework import viewsets

from core.query_params import QueryParams
from workspaces.permissions import member_workspace_ids

from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Audit trail for the requester's workspaces plus their own actions.

    Filters: ``model_name``, ``action`` (comma-separated, ``in``), ``actor``, ``object_id``,
    ``workspace`` (UUIDs), ``since`` / ``until`` (ISO date or datetime).
    """

    serializer_class = AuditLogSerializer

    def get_queryset(self):
        user = self.request.user
        queryset = AuditLog.objects.filter(
            Q(workspace_id__in=member_workspace_ids(user)) | Q(actor=user)
        ).select_related("actor")
        if self.action != "list":
            return queryset

        params = QueryParams(self.request.query_params)
        if model_name := params.text("model_name", max_length=50):
            queryset = queryset.filter(model_name__iexact=model_name)
        if actions := params.choice_list("action", AuditLog.Action.values):
            queryset = queryset.filter(action__in=actions)
        if actor_id := params.uuid_value("actor"):
            queryset = queryset.filter(actor_id=actor_id)
        if object_id := params.uuid_value("object_id"):
            queryset = queryset.filter(object_id=object_id)
        if workspace_id := params.uuid_value("workspace"):
            queryset = queryset.filter(workspace_id=workspace_id)
        if since := params.timestamp("since"):
            queryset = queryset.filter(timestamp__gte=since)
        if until := params.timestamp("until"):
            queryset = queryset.filter(timestamp__lte=until)
        return queryset
