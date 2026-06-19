from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.accounts.views import (
    AccessGroupDetailView,
    AccessGroupListCreateView,
    AccessView,
    EmployeeListView,
    MeView,
    PasswordChangeView,
    UserAccessDetailView,
    UserAccessListView,
    UserListView,
)


urlpatterns = [
    path("token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("access/", AccessView.as_view(), name="access"),
    path("access-groups/", AccessGroupListCreateView.as_view(), name="access-groups"),
    path(
        "access-groups/<int:pk>/",
        AccessGroupDetailView.as_view(),
        name="access-group-detail",
    ),
    path("user-access/", UserAccessListView.as_view(), name="user-access"),
    path(
        "user-access/<int:pk>/",
        UserAccessDetailView.as_view(),
        name="user-access-detail",
    ),
    path("me/", MeView.as_view(), name="me"),
    path("me/password/", PasswordChangeView.as_view(), name="me-password"),
    path("users/", UserListView.as_view(), name="users"),
    path("employees/", EmployeeListView.as_view(), name="employees"),
]
