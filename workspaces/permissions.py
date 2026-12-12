"""Role-based access control for everything that lives inside a workspace."""

from rest_framework.permissions import BasePermission

from .models import WorkspaceMember

Role = WorkspaceMember.Role

_ROLE_RANK = {Role.VIEWER: 1, Role.EDITOR: 2, Role.ADMIN: 3}


def member_workspace_ids(user):
    """IDs of the active workspaces ``user`` belongs to (a lazy subquery)."""
    return WorkspaceMember.objects.filter(user=user, workspace__is_active=True).values_list("workspace_id", flat=True)


def get_role(user, workspace_id):
    return (
        WorkspaceMember.objects.filter(user=user, workspace_id=workspace_id, workspace__is_active=True)
        .values_list("role", flat=True)
        .first()
    )


def has_min_role(user, workspace_id, min_role):
    role = get_role(user, workspace_id)
    return role is not None and _ROLE_RANK[role] >= _ROLE_RANK[min_role]


class WorkspaceRoleMixin:
    """Lets a view declare the minimum workspace role per action (default: viewer)."""

    required_roles = {}

    def get_required_role(self):
        return self.required_roles.get(self.action, Role.VIEWER)

    def get_object_workspace_id(self, obj):
        return obj.workspace_id


class WorkspaceRolePermission(BasePermission):
    """Object-level check against the requester's role in the object's workspace.

    Objects outside the requester's workspaces are already excluded by the view's
    queryset (404), so a failure here means the role is too low (403).
    """

    message = "Your role in this workspace does not allow this action."

    def has_object_permission(self, request, view, obj):
        return has_min_role(request.user, view.get_object_workspace_id(obj), view.get_required_role())
