from django.urls import reverse
from rest_framework import status

from core.test_utils import APITestBase


class CommentTests(APITestBase):
    url = reverse("comment-list")

    def setUp(self):
        self.document = self.make_document()

    def post(self, **payload):
        payload.setdefault("document", str(self.document.pk))
        return self.client.post(self.url, payload, format="json")

    def test_viewer_can_comment_and_reply(self):
        self.login(self.viewer)
        parent = self.post(content="Looks good")
        reply = self.post(content="Agreed", parent=parent.data["id"])

        self.assertEqual(parent.status_code, status.HTTP_201_CREATED)
        self.assertEqual(reply.data["parent"], parent.data["id"])

        response = self.client.get(self.url, {"document": str(self.document.pk), "top_level": "true"})
        self.assertEqual(response.data["count"], 1)
        top = response.data["results"][0]
        self.assertEqual(top["reply_count"], 1)
        self.assertEqual(top["replies"][0]["content"], "Agreed")

    def test_parent_from_another_document_is_rejected(self):
        self.login(self.owner)
        other = self.make_document(title="Other")
        parent = self.post(document=str(other.pk), content="Elsewhere")
        response = self.post(content="Wrong thread", parent=parent.data["id"])
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_outsider_gets_404_for_document(self):
        self.login(self.outsider)
        response = self.post(content="Hello?")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_blank_comment_rejected(self):
        self.login(self.viewer)
        self.assertEqual(self.post(content="   ").status_code, status.HTTP_400_BAD_REQUEST)

    def test_only_author_can_edit(self):
        self.login(self.viewer)
        comment_id = self.post(content="Mine").data["id"]
        detail = reverse("comment-detail", args=[comment_id])

        self.login(self.owner)
        self.assertEqual(self.client.patch(detail, {"content": "Hijack"}, format="json").status_code, 403)
        self.login(self.viewer)
        response = self.client.patch(detail, {"content": "Edited"}, format="json")
        self.assertEqual(response.data["content"], "Edited")

    def test_admin_can_delete_others_comment(self):
        self.login(self.viewer)
        comment_id = self.post(content="Spam").data["id"]
        self.login(self.editor)
        self.assertEqual(self.client.delete(reverse("comment-detail", args=[comment_id])).status_code, 403)
        self.login(self.owner)
        self.assertEqual(self.client.delete(reverse("comment-detail", args=[comment_id])).status_code, 204)
