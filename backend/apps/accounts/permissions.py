from rest_framework.permissions import IsAuthenticated

from apps.accounts.models import User


class IsDispatcher(IsAuthenticated):
    def has_permission(self, request, view):
        return (
            super().has_permission(request, view)
            and request.user.has_role(User.ROLE_DISPATCHER)
        )
