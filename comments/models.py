from django.conf import settings
from django.db import models

from core.models import TimeStampedModel


class Comment(TimeStampedModel):
    document = models.ForeignKey("documents.Document", on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comments")
    content = models.TextField(max_length=5000)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="replies")

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Comment by {self.author} on {self.document}"

    @property
    def is_reply(self):
        return self.parent_id is not None
