from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status

from core.test_utils import TEST_PASSWORD, APITestBase

User = get_user_model()


class UserRegistrationTests(APITestBase):
    url = reverse("user-list")

    def test_register_creates_user_with_argon2_hash(self):
        payload = {"username": "newbie", "email": "Newbie@Example.com", "password": TEST_PASSWORD}
        response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertNotIn("password", response.data)
        self.assertEqual(response.data["email"], "newbie@example.com")
        self.assertTrue(User.objects.get(username="newbie").password.startswith("argon2"))

    def test_register_rejects_duplicate_email_case_insensitively(self):
        payload = {"username": "dup", "email": "OWNER@example.com", "password": TEST_PASSWORD}
        response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", response.data["error"]["details"])

    def test_register_rejects_weak_password(self):
        payload = {"username": "weak", "email": "weak@example.com", "password": "123"}
        response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data["error"]["details"])


class UserDirectoryTests(APITestBase):
    def test_requires_authentication(self):
        response = self.client.get(reverse("user-list"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_returns_token(self):
        response = self.client.post(
            reverse("auth-token"), {"username": "owner", "password": TEST_PASSWORD}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("token", response.data)

    def test_email_is_only_visible_to_self(self):
        self.login(self.editor)
        own = self.client.get(reverse("user-detail", args=[self.editor.pk]))
        other = self.client.get(reverse("user-detail", args=[self.owner.pk]))

        self.assertEqual(own.data["email"], "editor@example.com")
        self.assertNotIn("email", other.data)
        self.assertEqual(other.data["workspace_count"], 1)

    def test_search_filters_by_username(self):
        self.login(self.owner)
        response = self.client.get(reverse("user-list"), {"search": "edit"})
        self.assertEqual([u["username"] for u in response.data["results"]], ["editor"])

    def test_unknown_user_returns_404(self):
        self.login(self.owner)
        response = self.client.get(reverse("user-detail", args=["00000000-0000-0000-0000-000000000000"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn("message", response.data["error"])
