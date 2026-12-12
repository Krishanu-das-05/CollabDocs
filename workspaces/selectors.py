"""Read-side queries for workspaces (annotated querysets and aggregate statistics)."""

from django.contrib.auth import get_user_model
from django.db.models import Count, OuterRef, Subquery

from documents.models import Document, Tag

from .models import Workspace, WorkspaceMember
from .permissions import member_workspace_ids

User = get_user_model()


def workspaces_for(user):
    my_role = WorkspaceMember.objects.filter(workspace=OuterRef("pk"), user=user).values("role")[:1]
    return (
        Workspace.objects.filter(id__in=member_workspace_ids(user))
        .select_related("owner")
        .annotate(
            member_count=Count("memberships", distinct=True),
            document_count=Count("documents", distinct=True),
            my_role=Subquery(my_role),
        )
        .order_by("-created_at")
    )


def _counts_by(queryset, field, choices):
    counts = dict(queryset.values(field).annotate(total=Count("pk")).values_list(field, "total"))
    return {choice: counts.get(choice, 0) for choice in choices}


def workspace_stats(workspace):
    documents = Document.objects.filter(workspace=workspace)
    totals = documents.aggregate(
        documents=Count("id", distinct=True),
        versions=Count("versions", distinct=True),
        comments=Count("comments", distinct=True),
    )
    top_contributors = (
        User.objects.filter(created_documents__workspace=workspace)
        .annotate(document_count=Count("created_documents"))
        .order_by("-document_count", "username")
        .values("id", "username", "document_count")[:5]
    )
    top_tags = (
        Tag.objects.filter(documents__workspace=workspace)
        .annotate(document_count=Count("documents"))
        .order_by("-document_count", "name")
        .values("id", "name", "document_count")[:5]
    )
    return {
        "workspace_id": workspace.pk,
        "name": workspace.name,
        "member_count": workspace.memberships.count(),
        "members_by_role": _counts_by(workspace.memberships.all(), "role", WorkspaceMember.Role.values),
        "document_count": totals["documents"],
        "documents_by_status": _counts_by(documents, "status", Document.Status.values),
        "version_count": totals["versions"],
        "comment_count": totals["comments"],
        "top_contributors": list(top_contributors),
        "top_tags": list(top_tags),
    }
