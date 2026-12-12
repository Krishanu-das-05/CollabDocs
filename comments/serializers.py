from rest_framework import serializers
from rest_framework.exceptions import NotFound

from documents.models import Document
from users.serializers import UserSummarySerializer
from workspaces.permissions import member_workspace_ids

from .models import Comment


class CommentReplySerializer(serializers.ModelSerializer):
    author = UserSummarySerializer(read_only=True)

    class Meta:
        model = Comment
        fields = ["id", "author", "content", "parent", "created_at", "updated_at"]
        read_only_fields = fields


class CommentSerializer(serializers.ModelSerializer):
    document = serializers.UUIDField(source="document_id")
    parent = serializers.UUIDField(source="parent_id", required=False, allow_null=True)
    author = UserSummarySerializer(read_only=True)
    reply_count = serializers.IntegerField(read_only=True)
    replies = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = ["id", "document", "parent", "author", "content", "reply_count", "replies", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None:
            fields["document"].read_only = True
            fields["parent"].read_only = True
        return fields

    def get_replies(self, obj):
        """Direct replies, served from the ``replies`` prefetch set up by the view."""
        return CommentReplySerializer(obj.replies.all(), many=True).data

    def validate_content(self, value):
        content = value.strip()
        if not content:
            raise serializers.ValidationError("Comment cannot be blank.")
        return content

    def validate(self, attrs):
        if self.instance is not None:
            return attrs

        user = self.context["request"].user
        try:
            document = Document.objects.get(pk=attrs.pop("document_id"), workspace_id__in=member_workspace_ids(user))
        except Document.DoesNotExist as exc:
            raise NotFound("Document not found.") from exc

        parent = None
        if parent_id := attrs.pop("parent_id", None):
            try:
                parent = Comment.objects.get(pk=parent_id, document=document)
            except Comment.DoesNotExist as exc:
                raise serializers.ValidationError({"parent": "Parent comment not found on this document."}) from exc
        return {**attrs, "document": document, "parent": parent}
