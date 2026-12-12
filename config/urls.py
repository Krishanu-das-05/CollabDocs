from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from audit.views import AuditLogViewSet
from comments.views import CommentViewSet
from documents.views import DocumentViewSet, TagViewSet
from users.views import LoginView, UserViewSet
from workspaces.views import WorkspaceViewSet

router = DefaultRouter()
router.register("users", UserViewSet, basename="user")
router.register("workspaces", WorkspaceViewSet, basename="workspace")
router.register("documents", DocumentViewSet, basename="document")
router.register("comments", CommentViewSet, basename="comment")
router.register("tags", TagViewSet, basename="tag")
router.register("audit-logs", AuditLogViewSet, basename="auditlog")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/token/", LoginView.as_view(), name="auth-token"),
    path("api/", include(router.urls)),
]
