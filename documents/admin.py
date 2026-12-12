from django.contrib import admin

from .models import Document, DocumentVersion, Tag


class ReadOnlyAdmin(admin.ModelAdmin):
    """Documents and versions are only written through the API so versioning and auditing stay intact."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Document)
class DocumentAdmin(ReadOnlyAdmin):
    list_display = ["title", "workspace", "status", "created_by", "updated_at"]
    list_filter = ["status"]
    search_fields = ["title"]
    list_select_related = ["workspace", "created_by"]


@admin.register(DocumentVersion)
class DocumentVersionAdmin(ReadOnlyAdmin):
    list_display = ["document", "version_number", "edited_by", "created_at"]
    list_select_related = ["document", "edited_by"]


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ["name", "created_at"]
    search_fields = ["name"]
