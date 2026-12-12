from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.query_params import QueryParams

from . import services
from .models import WorkspaceMember
from .permissions import Role, WorkspaceRoleMixin, WorkspaceRolePermission
from .selectors import workspace_stats, workspaces_for
from .serializers import MemberInputSerializer, WorkspaceMemberSerializer, WorkspaceSerializer


class WorkspaceViewSet(WorkspaceRoleMixin, viewsets.ModelViewSet):
    """Workspaces the requester belongs to.

    Filters: ``name`` (icontains), ``role`` (comma-separated, the requester's role),
    ``created_after`` / ``created_before`` (ISO date or datetime).
    """

    serializer_class = WorkspaceSerializer
    permission_classes = [IsAuthenticated, WorkspaceRolePermission]
    required_roles = {"update": Role.ADMIN, "partial_update": Role.ADMIN, "destroy": Role.ADMIN}

    def get_required_role(self):
        if self.action == "members" and self.request.method == "POST":
            return Role.ADMIN
        return super().get_required_role()

    def get_object_workspace_id(self, obj):
        return obj.pk

    def get_queryset(self):
        queryset = workspaces_for(self.request.user)
        if self.action != "list":
            return queryset

        params = QueryParams(self.request.query_params)
        if name := params.text("name", max_length=150):
            queryset = queryset.filter(name__icontains=name)
        if roles := params.choice_list("role", WorkspaceMember.Role.values):
            queryset = queryset.filter(my_role__in=roles)
        if created_after := params.timestamp("created_after"):
            queryset = queryset.filter(created_at__gte=created_after)
        if created_before := params.timestamp("created_before"):
            queryset = queryset.filter(created_at__lte=created_before)
        return queryset

    def _respond(self, workspace, status_code=status.HTTP_200_OK):
        workspace = self.get_queryset().get(pk=workspace.pk)
        return Response(self.get_serializer(workspace).data, status=status_code)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        workspace = services.create_workspace(owner=request.user, **serializer.validated_data)
        return self._respond(workspace, status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        workspace = self.get_object()
        serializer = self.get_serializer(workspace, data=request.data, partial=kwargs.get("partial", False))
        serializer.is_valid(raise_exception=True)
        services.update_workspace(workspace=workspace, actor=request.user, **serializer.validated_data)
        return self._respond(workspace)

    def perform_destroy(self, instance):
        services.deactivate_workspace(workspace=instance, actor=self.request.user)

    @action(detail=True, methods=["get", "post"])
    def members(self, request, pk=None):
        """GET lists members; POST ``{"user": <uuid>, "role": "editor"}`` adds one (admin only, 409 if duplicate)."""
        workspace = self.get_object()
        if request.method == "GET":
            memberships = workspace.memberships.select_related("user").order_by("joined_at")
            page = self.paginate_queryset(memberships)
            return self.get_paginated_response(WorkspaceMemberSerializer(page, many=True).data)

        serializer = MemberInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = services.add_member(workspace=workspace, added_by=request.user, **serializer.validated_data)
        return Response(WorkspaceMemberSerializer(membership).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def stats(self, request, pk=None):
        return Response(workspace_stats(self.get_object()))
