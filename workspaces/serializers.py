from django.contrib.auth import get_user_model
from rest_framework import serializers

from core.exceptions import ConflictError
from users.serializers import UserSummarySerializer

from .models import Workspace, WorkspaceMember

User = get_user_model()


class MemberInputSerializer(serializers.Serializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(is_active=True))
    role = serializers.ChoiceField(choices=WorkspaceMember.Role.choices, default=WorkspaceMember.Role.VIEWER)


class WorkspaceMemberSerializer(serializers.ModelSerializer):
    user = UserSummarySerializer(read_only=True)

    class Meta:
        model = WorkspaceMember
        fields = ["id", "user", "role", "joined_at"]
        read_only_fields = fields


class WorkspaceSerializer(serializers.ModelSerializer):
    owner = UserSummarySerializer(read_only=True)
    member_count = serializers.IntegerField(read_only=True)
    document_count = serializers.IntegerField(read_only=True)
    my_role = serializers.SerializerMethodField()
    members = MemberInputSerializer(many=True, write_only=True, required=False)

    class Meta:
        model = Workspace
        fields = [
            "id",
            "name",
            "description",
            "owner",
            "is_active",
            "member_count",
            "document_count",
            "my_role",
            "members",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "owner", "is_active", "created_at", "updated_at"]

    def get_my_role(self, obj):
        """Requester's role, read from the ``my_role`` subquery annotation (no extra query)."""
        return getattr(obj, "my_role", None)

    def validate_name(self, value):
        name = value.strip()
        if not name:
            raise serializers.ValidationError("Workspace name cannot be blank.")
        owner = self.instance.owner if self.instance else self.context["request"].user
        duplicates = Workspace.objects.filter(owner=owner, is_active=True, name__iexact=name)
        if self.instance:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise ConflictError(f"You already own an active workspace named '{name}'.")
        return name

    def validate_members(self, value):
        if self.instance is not None:
            raise serializers.ValidationError("Use the members endpoint to add members to an existing workspace.")
        return value
