from django.contrib import admin

from .models import Comment


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ["document", "author", "parent", "created_at"]
    search_fields = ["content"]
    list_select_related = ["document", "author"]
