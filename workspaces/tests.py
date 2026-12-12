from django.urls import reverse
from rest_framework import status

from audit.models import AuditLog
from core.test_utils import APITestBase

from .models import Workspace, WorkspaceMember


class WorkspaceCreationTests(APITestBase):
    url = reverse("workspace-list")

    def test_create_adds_owner_as_admin_atomically(self):
        self.login(self.editor)
        response = self.client.post(
            self.url,
            {"name": "Design", "members": [{"user": str(self.viewer.pk), "role": "editor"}]},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["my_role"], "admin")
        self.assertEqual(response.data["member_count"], 2)
        workspace = Workspace.objects.get(pk=response.data["id"])
        self.assertEqual(workspace.memberships.get(user=self.editor).role, WorkspaceMember.Role.ADMIN)
        self.assertTrue(AuditLog.objects.filter(object_id=workspace.pk, action=AuditLog.Action.CREATED).exists())

    def test_duplicate_member_rolls_back_whole_workspace(self):
        self.login(self.editor)
        before = (Workspace.objects.count(), WorkspaceMember.objects.count(), AuditLog.objects.count())
        response = self.client.post(
            self.url,
            {"name": "Doomed", "members": [{"user": str(self.editor.pk), "role": "viewer"}]},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertIn("not created", response.data["error"]["message"])
        after = (Workspace.objects.count(), WorkspaceMember.objects.count(), AuditLog.objects.count())
        self.assertEqual(before, after)

    def test_duplicate_name_for_same_owner_conflicts(self):
        self.login(self.owner)
        response = self.client.post(self.url, {"name": "engineering"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_blank_name_is_rejected(self):
        self.login(self.owner)
        response = self.client.post(self.url, {"name": "   "}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class WorkspaceAccessTests(APITestBase):
    def test_outsider_gets_404(self):
        self.login(self.outsider)
        response = self.client.get(reverse("workspace-detail", args=[self.workspace.pk]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_filters_by_name_and_role(self):
        self.login(self.viewer)
        url = reverse("workspace-list")
        self.assertEqual(self.client.get(url, {"name": "engin"}).data["count"], 1)
        self.assertEqual(self.client.get(url, {"role": "admin"}).data["count"], 0)
        self.assertEqual(self.client.get(url, {"role": "bogus"}).status_code, status.HTTP_400_BAD_REQUEST)

    def test_only_admin_can_update(self):
        url = reverse("workspace-detail", args=[self.workspace.pk])
        self.login(self.editor)
        self.assertEqual(self.client.patch(url, {"description": "x"}, format="json").status_code, 403)
        self.login(self.owner)
        response = self.client.patch(url, {"description": "Platform team"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["description"], "Platform team")

    def test_delete_soft_deactivates(self):
        self.login(self.owner)
        response = self.client.delete(reverse("workspace-detail", args=[self.workspace.pk]))

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.workspace.refresh_from_db()
        self.assertFalse(self.workspace.is_active)
        self.assertEqual(self.client.get(reverse("workspace-list")).data["count"], 0)


class WorkspaceMemberTests(APITestBase):
    def url(self):
        return reverse("workspace-members", args=[self.workspace.pk])

    def test_admin_adds_member(self):
        self.login(self.owner)
        response = self.client.post(self.url(), {"user": str(self.outsider.pk), "role": "editor"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["role"], "editor")
        self.assertTrue(
            AuditLog.objects.filter(action=AuditLog.Action.MEMBER_ADDED, object_id=response.data["id"]).exists()
        )

    def test_duplicate_member_returns_409(self):
        self.login(self.owner)
        response = self.client.post(self.url(), {"user": str(self.editor.pk)}, format="json")

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertIn("already a member", response.data["error"]["message"])

    def test_non_admin_cannot_add_member(self):
        self.login(self.editor)
        response = self.client.post(self.url(), {"user": str(self.outsider.pk)}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_unknown_user_returns_400(self):
        self.login(self.owner)
        response = self.client.post(self.url(), {"user": "00000000-0000-0000-0000-000000000000"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_any_member_can_list_members(self):
        self.login(self.viewer)
        response = self.client.get(self.url())
        self.assertEqual(response.data["count"], 3)


class WorkspaceStatsTests(APITestBase):
    def test_stats_aggregates_counts(self):
        self.make_document(title="A", status="published", tag_names=["python"])
        doc = self.make_document(author=self.editor, title="B")
        self.login(self.viewer)
        self.client.post(reverse("comment-list"), {"document": str(doc.pk), "content": "Nice"}, format="json")

        response = self.client.get(reverse("workspace-stats", args=[self.workspace.pk]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["member_count"], 3)
        self.assertEqual(response.data["members_by_role"], {"admin": 1, "editor": 1, "viewer": 1})
        self.assertEqual(response.data["document_count"], 2)
        self.assertEqual(response.data["documents_by_status"], {"draft": 1, "published": 1, "archived": 0})
        self.assertEqual(response.data["version_count"], 2)
        self.assertEqual(response.data["comment_count"], 1)
        self.assertEqual(response.data["top_tags"][0]["name"], "python")
        self.assertEqual(len(response.data["top_contributors"]), 2)
