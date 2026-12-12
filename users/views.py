from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from rest_framework import mixins, viewsets
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.permissions import AllowAny
from rest_framework.throttling import ScopedRateThrottle

from core.query_params import QueryParams

from .serializers import UserRegistrationSerializer, UserSerializer

User = get_user_model()


class UserViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Registration (public) plus read-only user directory.

    Filters: ``search`` (username / name, case-insensitive), ``joined_after``, ``joined_before``.
    """

    throttle_scope = "auth"

    def get_permissions(self):
        if self.action == "create":
            return [AllowAny()]
        return super().get_permissions()

    def get_throttles(self):
        return [ScopedRateThrottle()] if self.action == "create" else []

    def get_serializer_class(self):
        return UserRegistrationSerializer if self.action == "create" else UserSerializer

    def get_queryset(self):
        queryset = (
            User.objects.filter(is_active=True)
            .annotate(workspace_count=Count("memberships", filter=Q(memberships__workspace__is_active=True)))
            .order_by("username")
        )
        if self.action != "list":
            return queryset

        params = QueryParams(self.request.query_params)
        if search := params.text("search", max_length=150):
            queryset = queryset.filter(
                Q(username__icontains=search) | Q(first_name__icontains=search) | Q(last_name__icontains=search)
            )
        if joined_after := params.timestamp("joined_after"):
            queryset = queryset.filter(date_joined__gte=joined_after)
        if joined_before := params.timestamp("joined_before"):
            queryset = queryset.filter(date_joined__lte=joined_before)
        return queryset


class LoginView(ObtainAuthToken):
    """Exchange username/password for an API token."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"
