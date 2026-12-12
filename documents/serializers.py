import re

from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from users.serializers import UserSummarySerializer
from workspaces.models import Workspace, WorkspaceMember
from workspaces.permissions import get_role, has_min_role

from .models import Document, DocumentVersion, Tag

TAG_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,49}$")
MAX_TAGS_PER_REQUEST = 20


def normalize_tag_name(value):
    name = value.strip().lower()
    if not TAG_NAME_PATTERN.match(name):
        raise serializers.ValidationError(
            f"'{value}' is not a valid tag: use 1-50 lowercase letters, digits, '-' or '_', "
            "starting with a letter or digit."
        )
    return name


class TagNameListField(serializers.ListField):
    child = serializers.CharField(max_length=50)

    def __init__(self, **kwargs):
        kwargs.setdefault("max_length", MAX_TAGS_PER_REQUEST)
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        names = [normalize_tag_name(name) for name in super().to_internal_value(data)]
        return list(dict.fromkeys(names))


class TagSerializer(serializers.ModelSerializer):
    document_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Tag
        fields = ["id", "name", "document_count", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_name(self, value):
        name = normalize_tag_name(value)
        if Tag.objects.filter(name=name).exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise serializers.ValidationError(f"Tag '{name}' already exists.")
        return name


class TagSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ["id", "name"]
        read_only_fields = fields


class DocumentTagsSerializer(serializers.Serializer):
    tags = TagNameListField(allow_empty=False)


class DocumentSerializer(serializers.ModelSerializer):
    workspace = serializers.PrimaryKeyRelatedField(queryset=Workspace.objects.filter(is_active=True))
    workspace_name = serializers.CharField(source="workspace.name", read_only=True)
    created_by = UserSummarySerializer(read_only=True)
    last_edited_by = UserSummarySerializer(read_only=True)
    tags = TagSummarySerializer(many=True, read_only=True)
    tag_names = TagNameListField(write_only=True, required=False, allow_empty=True)
    version_count = serializers.IntegerField(read_only=True)
    comment_count = serializers.IntegerField(read_only=True)
    word_count = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id",
            "workspace",
            "workspace_name",
            "title",
            "content",
            "status",
            "created_by",
            "last_edited_by",
            "tags",
            "tag_names",
            "version_count",
            "comment_count",
            "word_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_word_count(self, obj):
        return len(obj.content.split())

    def validate_title(self, value):
        title = value.strip()
        if not title:
            raise serializers.ValidationError("Title cannot be blank.")
        return title

    def validate_workspace(self, workspace):
        if self.instance is not None:
            if workspace.pk != self.instance.workspace_id:
                raise serializers.ValidationError("Documents cannot be moved to another workspace.")
            return workspace
        user = self.context["request"].user
        if get_role(user, workspace.pk) is None:
            raise serializers.ValidationError("Workspace not found.")
        if not has_min_role(user, workspace.pk, WorkspaceMember.Role.EDITOR):
            raise PermissionDenied("Viewers cannot create documents in this workspace.")
        return workspace

    def validate(self, attrs):
        archived = Document.Status.ARCHIVED
        if self.instance is not None and self.instance.status == archived and attrs.get("status", archived) == archived:
            edited = [
                field
                for field in ("title", "content")
                if field in attrs and attrs[field] != getattr(self.instance, field)
            ]
            if edited:
                raise serializers.ValidationError(
                    "Archived documents are read-only. Set status to 'draft' or 'published' to edit them."
                )
        return attrs


class DocumentVersionSerializer(serializers.ModelSerializer):
    edited_by = UserSummarySerializer(read_only=True)

    class Meta:
        model = DocumentVersion
        fields = ["id", "version_number", "title", "content", "status", "edited_by", "created_at"]
        read_only_fields = fields
