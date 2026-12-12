from django.db.models import Count, Prefetch
from rest_framework import status, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from core.query_params import QueryParams
from workspaces.permissions import Role, get_role, member_workspace_ids

from . import services
from .models import Comment
from .serializers import CommentSerializer


class CommentViewSet(viewsets.ModelViewSet):
    """Threaded comments on documents in the requester's workspaces.

    Filters: ``document``, ``author``, ``parent`` (UUIDs), ``top_level`` (true/false),
    ``search`` (content icontains), ``created_after`` / ``created_before``.
    Only the author can edit a comment; the author or a workspace admin can delete it.
    """

    serializer_class = CommentSerializer

    def get_queryset(self):
        replies = Comment.objects.select_related("author").order_by("created_at")
        queryset = (
            Comment.objects.filter(document__workspace_id__in=member_workspace_ids(self.request.user))
            .select_related("author", "document")
            .prefetch_related(Prefetch("replies", queryset=replies))
            .annotate(reply_count=Count("replies"))
            .order_by("created_at")
        )
        if self.action != "list":
            return queryset

        params = QueryParams(self.request.query_params)
        if document_id := params.uuid_value("document"):
            queryset = queryset.filter(document_id=document_id)
        if author_id := params.uuid_value("author"):
            queryset = queryset.filter(author_id=author_id)
        if parent_id := params.uuid_value("parent"):
            queryset = queryset.filter(parent_id=parent_id)
        if (top_level := params.boolean("top_level")) is not None:
            queryset = queryset.filter(parent__isnull=top_level)
        if search := params.text("search"):
            queryset = queryset.filter(content__icontains=search)
        if created_after := params.timestamp("created_after"):
            queryset = queryset.filter(created_at__gte=created_after)
        if created_before := params.timestamp("created_before"):
            queryset = queryset.filter(created_at__lte=created_before)
        return queryset

    def _respond(self, comment, status_code=status.HTTP_200_OK):
        comment = self.get_queryset().get(pk=comment.pk)
        return Response(self.get_serializer(comment).data, status=status_code)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        comment = services.create_comment(author=request.user, **serializer.validated_data)
        return self._respond(comment, status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        comment = self.get_object()
        if comment.author_id != request.user.pk:
            raise PermissionDenied("Only the author can edit this comment.")
        serializer = self.get_serializer(comment, data=request.data, partial=kwargs.get("partial", False))
        serializer.is_valid(raise_exception=True)
        services.update_comment(
            comment=comment, actor=request.user, content=serializer.validated_data.get("content", comment.content)
        )
        return self._respond(comment)

    def perform_destroy(self, instance):
        user = self.request.user
        if instance.author_id != user.pk and get_role(user, instance.document.workspace_id) != Role.ADMIN:
            raise PermissionDenied("Only the author or a workspace admin can delete this comment.")
        services.delete_comment(comment=instance, actor=user)
