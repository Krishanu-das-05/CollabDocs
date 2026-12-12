from django.urls import reverse
from rest_framework import status

from core.test_utils import APITestBase


class AuditLogTests(APITestBase):
    url = reverse("auditlog-list")

    def test_members_see_workspace_logs_and_outsiders_do_not(self):
        self.make_document()
        self.login(self.viewer)
        self.assertGreater(self.client.get(self.url).data["count"], 0)
        self.login(self.outsider)
        self.assertEqual(self.client.get(self.url).data["count"], 0)

    def test_filter_by_model_and_action(self):
        document = self.make_document()
        self.login(self.owner)
        self.client.patch(reverse("document-detail", args=[document.pk]), {"content": "x"}, format="json")

        response = self.client.get(self.url, {"model_name": "document", "action": "updated"})

        self.assertEqual(response.data["count"], 1)
        entry = response.data["results"][0]
        self.assertEqual((entry["object_id"], entry["actor"]["username"]), (str(document.pk), "owner"))

    def test_invalid_action_filter_returns_400(self):
        self.login(self.owner)
        response = self.client.get(self.url, {"action": "exploded"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_logs_are_read_only(self):
        self.login(self.owner)
        response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
