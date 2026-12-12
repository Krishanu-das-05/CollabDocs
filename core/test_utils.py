from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from documents.services import create_document
from workspaces.models import WorkspaceMember
from workspaces.services import add_member, create_workspace

User = get_user_model()

TEST_PASSWORD = "FAKE-test-Passw0rd!"


class APITestBase(APITestCase):
    """Common fixtures: an owner (admin), an editor, a viewer and an outsider."""

    @classmethod
    def setUpTestData(cls):
        cls.owner = cls.make_user("owner")
        cls.editor = cls.make_user("editor")
        cls.viewer = cls.make_user("viewer")
        cls.outsider = cls.make_user("outsider")
        cls.workspace = create_workspace(owner=cls.owner, name="Engineering")
        add_member(workspace=cls.workspace, user=cls.editor, role=WorkspaceMember.Role.EDITOR, added_by=cls.owner)
        add_member(workspace=cls.workspace, user=cls.viewer, role=WorkspaceMember.Role.VIEWER, added_by=cls.owner)

    @staticmethod
    def make_user(username):
        return User.objects.create_user(username=username, email=f"{username}@example.com", password=TEST_PASSWORD)

    def make_document(self, author=None, **fields):
        fields.setdefault("title", "Design doc")
        return create_document(author=author or self.owner, workspace=fields.pop("workspace", self.workspace), **fields)

    def login(self, user):
        self.client.force_authenticate(user)
