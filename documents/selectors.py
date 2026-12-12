"""Read-side queries for documents and tags."""

from django.db.models import Count, Q

from comments.models import Comment
from workspaces.permissions import member_workspace_ids

from .models import Document, Tag


def documents_for(user):
    return (
        Document.objects.filter(workspace_id__in=member_workspace_ids(user))
        .select_related("workspace", "created_by", "last_edited_by")
        .prefetch_related("tags")
        .annotate(
            version_count=Count("versions", distinct=True),
            comment_count=Count("comments", distinct=True),
        )
        .order_by("-updated_at")
    )


def tags_for(user):
    visible = Q(documents__workspace_id__in=member_workspace_ids(user))
    return Tag.objects.annotate(document_count=Count("documents", filter=visible, distinct=True)).order_by("name")


def document_summary(document):
    comment_totals = Comment.objects.filter(document=document).aggregate(
        total=Count("id"),
        top_level=Count("id", filter=Q(parent__isnull=True)),
        replies=Count("id", filter=Q(parent__isnull=False)),
        participants=Count("author", distinct=True),
    )
    contributors = (
        document.versions.filter(edited_by__isnull=False)
        .values("edited_by", "edited_by__username")
        .annotate(edits=Count("id"))
        .order_by("-edits", "edited_by__username")
    )
    latest = document.versions.select_related("edited_by").first()
    return {
        "document_id": document.pk,
        "title": document.title,
        "status": document.status,
        "workspace_id": document.workspace_id,
        "word_count": len(document.content.split()),
        "version_count": document.versions.count(),
        "latest_version": latest.version_number if latest else None,
        "last_edited_by": latest.edited_by.username if latest and latest.edited_by else None,
        "last_edited_at": latest.created_at if latest else None,
        "tags": list(document.tags.values_list("name", flat=True)),
        "comments": comment_totals,
        "contributors": [
            {"user_id": row["edited_by"], "username": row["edited_by__username"], "edits": row["edits"]}
            for row in contributors
        ],
    }
