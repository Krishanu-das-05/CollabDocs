from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated
from rest_framework.response import Response

from core.query_params import QueryParams
from workspaces.permissions import Role, WorkspaceRoleMixin, WorkspaceRolePermission, get_role

from . import services
from .models import Document
from .selectors import document_summary, documents_for, tags_for
from .serializers import (
    DocumentSerializer,
    DocumentTagsSerializer,
    DocumentVersionSerializer,
    TagSerializer,
    TagSummarySerializer,
)


class DocumentViewSet(WorkspaceRoleMixin, viewsets.ModelViewSet):
    """Documents in the requester's workspaces.

    Filters: ``search`` (title OR content, icontains), ``status`` and ``workspace``
    (comma-separated, ``in``), ``tag`` (comma-separated names), ``created_by``,
    ``created_after`` / ``created_before`` / ``updated_after`` (ISO date or datetime).
    """

    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated, WorkspaceRolePermission]
    required_roles = {
        "update": Role.EDITOR,
        "partial_update": Role.EDITOR,
        "destroy": Role.EDITOR,
        "tags": Role.EDITOR,
    }

    def get_required_role(self):
        if self.action == "tags" and self.request.method in SAFE_METHODS:
            return Role.VIEWER
        return super().get_required_role()

    def get_queryset(self):
        queryset = documents_for(self.request.user)
        if self.action != "list":
            return queryset

        params = QueryParams(self.request.query_params)
        if search := params.text("search"):
            queryset = queryset.filter(Q(title__icontains=search) | Q(content__icontains=search))
        if statuses := params.choice_list("status", Document.Status.values):
            queryset = queryset.filter(status__in=statuses)
        if workspace_ids := params.uuid_list("workspace"):
            queryset = queryset.filter(workspace_id__in=workspace_ids)
        if tag_names := params.text("tag"):
            names = [name.strip().lower() for name in tag_names.split(",") if name.strip()]
            queryset = queryset.filter(tags__name__in=names).distinct()
        if created_by := params.uuid_value("created_by"):
            queryset = queryset.filter(created_by_id=created_by)
        if created_after := params.timestamp("created_after"):
            queryset = queryset.filter(created_at__gte=created_after)
        if created_before := params.timestamp("created_before"):
            queryset = queryset.filter(created_at__lte=created_before)
        if updated_after := params.timestamp("updated_after"):
            queryset = queryset.filter(updated_at__gte=updated_after)
        return queryset

    def _respond(self, document, status_code=status.HTTP_200_OK):
        document = documents_for(self.request.user).get(pk=document.pk)
        return Response(self.get_serializer(document).data, status=status_code)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = services.create_document(author=request.user, **serializer.validated_data)
        return self._respond(document, status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        document = self.get_object()
        serializer = self.get_serializer(document, data=request.data, partial=kwargs.get("partial", False))
        serializer.is_valid(raise_exception=True)
        document = services.update_document(document=document, editor=request.user, **serializer.validated_data)
        return self._respond(document)

    def perform_destroy(self, instance):
        user = self.request.user
        if instance.created_by_id != user.pk and get_role(user, instance.workspace_id) != Role.ADMIN:
            raise PermissionDenied("Only the document's author or a workspace admin can delete it.")
        services.delete_document(document=instance, actor=user)

    @action(detail=True, methods=["get"])
    def versions(self, request, pk=None):
        versions = self.get_object().versions.select_related("edited_by")
        page = self.paginate_queryset(versions)
        return self.get_paginated_response(DocumentVersionSerializer(page, many=True).data)

    @action(detail=True, methods=["get"])
    def summary(self, request, pk=None):
        return Response(document_summary(self.get_object()))

    @action(detail=True, methods=["get", "post"])
    def tags(self, request, pk=None):
        """GET lists the document's tags; POST ``{"tags": ["python", "django"]}`` attaches them."""
        document = self.get_object()
        if request.method == "GET":
            return Response(TagSummarySerializer(document.tags.all(), many=True).data)

        serializer = DocumentTagsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tags = services.add_tags(document=document, tag_names=serializer.validated_data["tags"], actor=request.user)
        return Response(TagSummarySerializer(tags, many=True).data, status=status.HTTP_201_CREATED)


class IsStaffOrCreateOnly(BasePermission):
    """Any authenticated user can read and create tags; only staff can rename or delete them."""

    message = "Only staff users can modify or delete tags."

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or view.action == "create" or request.user.is_staff


class TagViewSet(viewsets.ModelViewSet):
    """Global tags. ``document_count`` only counts documents visible to the requester.

    Filters: ``name`` (icontains), ``min_documents`` (gte).
    """

    serializer_class = TagSerializer
    permission_classes = [IsAuthenticated, IsStaffOrCreateOnly]

    def get_queryset(self):
        queryset = tags_for(self.request.user)
        if self.action != "list":
            return queryset
        params = QueryParams(self.request.query_params)
        if name := params.text("name", max_length=50):
            queryset = queryset.filter(name__icontains=name.lower())
        if (min_documents := params.non_negative_int("min_documents")) is not None:
            queryset = queryset.filter(document_count__gte=min_documents)
        return queryset
