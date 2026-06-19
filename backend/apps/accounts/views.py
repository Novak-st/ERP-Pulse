from django.db.models import Q
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.views import APIView
from rest_framework.generics import (
    ListAPIView,
    ListCreateAPIView,
    RetrieveUpdateAPIView,
    RetrieveUpdateDestroyAPIView,
)

from apps.accounts.access import (
    action_scope,
    can_delete_in_module,
    effective_access,
    view_scope,
)
from apps.accounts.models import AccessGroup, ModuleAccessRule, User
from apps.accounts.permissions import IsDispatcher
from apps.accounts.serializers import (
    AccessGroupSerializer,
    AccessModuleSerializer,
    CurrentUserUpdateSerializer,
    PasswordChangeSerializer,
    UserAccessSerializer,
    UserAccessUpdateSerializer,
    UserSerializer,
)


class UsersAccessPermissionMixin:
    module_access_denied_message = "You cannot manage user access."

    def _require_users_access_view(self):
        if (
            view_scope(self.request.user, ModuleAccessRule.Module.USERS_ACCESS)
            == ModuleAccessRule.Scope.NONE
        ):
            raise PermissionDenied(self.module_access_denied_message)

    def _require_users_access_action(self):
        if (
            action_scope(self.request.user, ModuleAccessRule.Module.USERS_ACCESS)
            != ModuleAccessRule.Scope.ALL
        ):
            raise PermissionDenied(self.module_access_denied_message)

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self._require_users_access_view()
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            self._require_users_access_action()


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = CurrentUserUpdateSerializer(
            request.user,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserSerializer(request.user).data)


class PasswordChangeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PasswordChangeSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class AccessView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = AccessModuleSerializer(
            effective_access(request.user).values(),
            many=True,
        )
        modules = {module["module"]: module for module in serializer.data}
        return Response({"modules": modules})


class EmployeeListView(ListAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["is_active"]
    search_fields = ["username", "full_name"]
    ordering_fields = ["username", "full_name", "id"]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        module_action = request.query_params.get("module_action")
        if module_action:
            if action_scope(request.user, module_action) == ModuleAccessRule.Scope.NONE:
                raise PermissionDenied("You cannot list module employees.")
            return
        if not request.user.has_role(User.ROLE_DISPATCHER):
            raise PermissionDenied("You cannot list employees.")

    def get_queryset(self):
        queryset = User.objects.filter(
            Q(roles__role=User.ROLE_EMPLOYEE) | Q(roles__role=User.ROLE_DISPATCHER),
            is_active=True,
        )
        module_action = self.request.query_params.get("module_action")
        if module_action:
            queryset = queryset.filter(
                access_group_memberships__group__is_active=True,
                access_group_memberships__group__rules__module=module_action,
                access_group_memberships__group__rules__action_scope__in=(
                    ModuleAccessRule.Scope.OWN,
                    ModuleAccessRule.Scope.ALL,
                ),
            )
        return queryset.distinct().order_by("username")


class UserListView(ListAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["is_active"]
    search_fields = ["username", "full_name"]
    ordering_fields = ["username", "full_name", "id"]

    def get_queryset(self):
        queryset = User.objects.filter(is_active=True).order_by("username")
        primary_role = self.request.query_params.get("primary_role")
        if primary_role:
            queryset = queryset.filter(role=primary_role)
        role = self.request.query_params.get("role")
        if role:
            queryset = queryset.filter(roles__role=role)
        return queryset.distinct()


class AccessGroupListCreateView(UsersAccessPermissionMixin, ListCreateAPIView):
    serializer_class = AccessGroupSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["is_active"]
    search_fields = ["name", "code", "description"]
    ordering_fields = ["name", "code", "id"]

    def get_queryset(self):
        return AccessGroup.objects.prefetch_related("rules").order_by("name")


class AccessGroupDetailView(UsersAccessPermissionMixin, RetrieveUpdateDestroyAPIView):
    serializer_class = AccessGroupSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch", "put", "delete", "head", "options"]

    def get_queryset(self):
        return AccessGroup.objects.prefetch_related("rules").order_by("name")

    def perform_destroy(self, instance):
        if not can_delete_in_module(
            self.request.user,
            ModuleAccessRule.Module.USERS_ACCESS,
        ):
            raise PermissionDenied("You cannot delete access groups.")
        instance.delete()


class UserAccessListView(UsersAccessPermissionMixin, ListAPIView):
    serializer_class = UserAccessSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["is_active"]
    search_fields = ["username", "full_name"]
    ordering_fields = ["username", "full_name", "id"]

    def get_queryset(self):
        return (
            User.objects.prefetch_related("roles", "access_group_memberships__group")
            .filter(is_active=True)
            .order_by("full_name", "username")
        )


class UserAccessDetailView(UsersAccessPermissionMixin, RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch", "put", "head", "options"]

    def get_queryset(self):
        return User.objects.prefetch_related("roles", "access_group_memberships__group")

    def get_serializer_class(self):
        if self.request.method in ("PATCH", "PUT"):
            return UserAccessUpdateSerializer
        return UserAccessSerializer

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserAccessSerializer(instance).data)
