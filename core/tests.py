from django.urls import reverse

from core.test_utils import APITestBase


class RequestLoggingMiddlewareTests(APITestBase):
    def test_logs_method_path_status_and_duration(self):
        self.login(self.owner)
        with self.assertLogs("collabdocs.requests", level="INFO") as captured:
            self.client.get(reverse("workspace-list"))

        self.assertRegex(captured.output[0], r"GET /api/workspaces/ 200 \d+\.\d{2}ms")
