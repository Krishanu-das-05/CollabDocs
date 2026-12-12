from unittest import mock

from django.db import IntegrityError
from django.urls import reverse
from rest_framework import status

from audit.models import AuditLog
from core.test_utils import APITestBase
from workspaces.services import create_workspace

from . import services
from .models import Document, DocumentVersion


class DocumentCreateTests(APITestBase):
    url = reverse("document-list")

    def test_create_writes_version_and_audit_log(self):
        self.login(self.editor)
        payload = {
            "workspace": str(self.workspace.pk),
            "title": "  Roadmap ",
            "content": "Q1 goals",
            "tag_names": ["Planning", "planning", "q1"],
        }
        response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["title"], "Roadmap")
        self.assertEqual(response.data["version_count"], 1)
        self.assertEqual(sorted(t["name"] for t in response.data["tags"]), ["planning", "q1"])
        log = AuditLog.objects.get(model_name="Document", object_id=response.data["id"])
        self.assertEqual((log.action, log.actor), (AuditLog.Action.CREATED, self.editor))

    def test_viewer_cannot_create(self):
        self.login(self.viewer)
        response = self.client.post(self.url, {"workspace": str(self.workspace.pk), "title": "X"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_outsider_cannot_create(self):
        self.login(self.outsider)
        response = self.client.post(self.url, {"workspace": str(self.workspace.pk), "title": "X"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_invalid_tag_name_rejected(self):
        self.login(self.editor)
        payload = {"workspace": str(self.workspace.pk), "title": "X", "tag_names": ["bad tag!"]}
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class DocumentUpdateTests(APITestBase):
    def setUp(self):
        self.document = self.make_document(content="v1")
        self.url = reverse("document-detail", args=[self.document.pk])

    def test_update_creates_new_version_and_updated_audit(self):
        self.login(self.editor)
        payload = {
            "workspace": str(self.workspace.pk),
            "title": "Design doc v2",
            "content": "v2",
            "status": "published",
        }
        response = self.client.put(self.url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["version_count"], 2)
        latest = self.document.versions.first()
        self.assertEqual((latest.version_number, latest.content, latest.edited_by), (2, "v2", self.editor))
        log = AuditLog.objects.filter(model_name="Document", object_id=self.document.pk).first()
        self.assertEqual((log.action, log.actor), (AuditLog.Action.UPDATED, self.editor))

    def test_version_failure_rolls_back_document_and_audit(self):
        self.login(self.editor)
        logs_before = AuditLog.objects.count()
        with mock.patch.object(services, "_create_version", side_effect=IntegrityError("boom")):
            response = self.client.patch(self.url, {"content": "should not persist"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.document.refresh_from_db()
        self.assertEqual(self.document.content, "v1")
        self.assertEqual(DocumentVersion.objects.filter(document=self.document).count(), 1)
        self.assertEqual(AuditLog.objects.count(), logs_before)

    def test_viewer_cannot_update(self):
        self.login(self.viewer)
        response = self.client.patch(self.url, {"content": "nope"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_cannot_move_document_between_workspaces(self):
        other = create_workspace(owner=self.owner, name="Other")
        self.login(self.owner)
        response = self.client.patch(self.url, {"workspace": str(other.pk)}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_archived_document_is_read_only(self):
        self.login(self.owner)
        self.client.patch(self.url, {"status": "archived"}, format="json")
        response = self.client.patch(self.url, {"content": "edit"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_versions_endpoint_lists_newest_first(self):
        self.login(self.owner)
        self.client.patch(self.url, {"content": "v2"}, format="json")
        response = self.client.get(reverse("document-versions", args=[self.document.pk]))
        self.assertEqual([v["version_number"] for v in response.data["results"]], [2, 1])


class DocumentDeleteTests(APITestBase):
    def test_editor_cannot_delete_someone_elses_document(self):
        document = self.make_document()
        self.login(self.editor)
        response = self.client.delete(reverse("document-detail", args=[document.pk]))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_author_deletes_and_audit_is_written(self):
        document = self.make_document(author=self.editor)
        self.login(self.editor)
        response = self.client.delete(reverse("document-detail", args=[document.pk]))

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Document.objects.filter(pk=document.pk).exists())
        self.assertTrue(AuditLog.objects.filter(object_id=document.pk, action=AuditLog.Action.DELETED).exists())


class DocumentListTests(APITestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        services.create_document(author=cls.owner, workspace=cls.workspace, title="Python guide", tag_names=["python"])
        services.create_document(
            author=cls.editor, workspace=cls.workspace, title="Ops", content="deploy python apps", status="published"
        )
        services.create_document(author=cls.owner, workspace=cls.workspace, title="Hiring", status="archived")

    def titles(self, **params):
        response = self.client.get(reverse("document-list"), params)
        return sorted(d["title"] for d in response.data["results"])

    def test_search_matches_title_or_content(self):
        self.login(self.viewer)
        self.assertEqual(self.titles(search="python"), ["Ops", "Python guide"])

    def test_filter_by_status_in_and_tag(self):
        self.login(self.viewer)
        self.assertEqual(self.titles(status="published,archived"), ["Hiring", "Ops"])
        self.assertEqual(self.titles(tag="python"), ["Python guide"])
        self.assertEqual(self.titles(created_by=str(self.editor.pk)), ["Ops"])

    def test_invalid_filter_returns_400(self):
        self.login(self.viewer)
        self.assertEqual(self.client.get(reverse("document-list"), {"workspace": "nope"}).status_code, 400)

    def test_list_query_count_is_constant(self):
        for index in range(5):
            services.create_document(author=self.owner, workspace=self.workspace, title=f"Doc {index}")
        self.login(self.viewer)
        with self.assertNumQueries(3):
            response = self.client.get(reverse("document-list"))
        self.assertEqual(response.data["count"], 8)

    def test_outsider_sees_nothing(self):
        self.login(self.outsider)
        self.assertEqual(self.titles(), [])


class DocumentTagsAndSummaryTests(APITestBase):
    def setUp(self):
        self.document = self.make_document(content="one two three")

    def test_add_tags(self):
        self.login(self.editor)
        response = self.client.post(
            reverse("document-tags", args=[self.document.pk]), {"tags": ["django", "api"]}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(sorted(t["name"] for t in response.data), ["api", "django"])
        self.assertEqual(list(Document.objects.filter(tags__name="django")), [self.document])

    def test_viewer_cannot_tag(self):
        self.login(self.viewer)
        response = self.client.post(reverse("document-tags", args=[self.document.pk]), {"tags": ["x"]}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_summary(self):
        self.login(self.owner)
        comments = reverse("comment-list")
        parent = self.client.post(comments, {"document": str(self.document.pk), "content": "Hi"}, format="json")
        self.client.post(
            comments, {"document": str(self.document.pk), "content": "Re", "parent": parent.data["id"]}, format="json"
        )

        response = self.client.get(reverse("document-summary", args=[self.document.pk]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["word_count"], 3)
        self.assertEqual(response.data["version_count"], 1)
        self.assertEqual(response.data["comments"], {"total": 2, "top_level": 1, "replies": 1, "participants": 1})
        self.assertEqual(response.data["contributors"][0]["username"], "owner")


class TagEndpointTests(APITestBase):
    def test_list_counts_only_visible_documents(self):
        self.make_document(tag_names=["python"])
        self.login(self.outsider)
        response = self.client.get(reverse("tag-list"), {"name": "PY"})
        self.assertEqual(response.data["results"][0]["document_count"], 0)

    def test_create_and_duplicate(self):
        self.login(self.viewer)
        self.assertEqual(self.client.post(reverse("tag-list"), {"name": "Backend"}).data["name"], "backend")
        self.assertEqual(self.client.post(reverse("tag-list"), {"name": "backend"}).status_code, 400)

    def test_non_staff_cannot_delete(self):
        self.make_document(tag_names=["python"])
        self.login(self.owner)
        tag_id = self.client.get(reverse("tag-list")).data["results"][0]["id"]
        self.assertEqual(self.client.delete(reverse("tag-detail", args=[tag_id])).status_code, 403)
