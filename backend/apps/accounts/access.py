from dataclasses import dataclass

from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS

from apps.accounts.models import ModuleAccessRule


SCOPE_RANK = {
    ModuleAccessRule.Scope.NONE: 0,
    ModuleAccessRule.Scope.OWN: 1,
    ModuleAccessRule.Scope.ALL: 2,
}


@dataclass(frozen=True)
class ModuleAccess:
    module: str
    view_scope: str = ModuleAccessRule.Scope.NONE
    action_scope: str = ModuleAccessRule.Scope.NONE
    can_delete: bool = False

    def as_dict(self):
        return {
            "module": self.module,
            "view_scope": self.view_scope,
            "action_scope": self.action_scope,
            "can_delete": self.can_delete,
        }


def _max_scope(left, right):
    return left if SCOPE_RANK[left] >= SCOPE_RANK[right] else right


def empty_access():
    return {
        module: ModuleAccess(module=module).as_dict()
        for module, _label in ModuleAccessRule.Module.choices
    }


def effective_access(user):
    access = empty_access()
    if not user or not user.is_authenticated:
        return access

    rules = ModuleAccessRule.objects.filter(
        group__user_memberships__user=user,
        group__is_active=True,
    )
    for rule in rules:
        current = access[rule.module]
        current["view_scope"] = _max_scope(current["view_scope"], rule.view_scope)
        current["action_scope"] = _max_scope(current["action_scope"], rule.action_scope)
        current["can_delete"] = current["can_delete"] or rule.can_delete
    return access


def module_access(user, module, access=None):
    if access is None:
        access = effective_access(user)
    return access.get(module, ModuleAccess(module=module).as_dict())


def view_scope(user, module, access=None):
    return module_access(user, module, access=access)["view_scope"]


def action_scope(user, module, access=None):
    return module_access(user, module, access=access)["action_scope"]


def can_view_module(user, module, access=None):
    return view_scope(user, module, access=access) != ModuleAccessRule.Scope.NONE


def can_act_in_module(user, module, access=None):
    return action_scope(user, module, access=access) != ModuleAccessRule.Scope.NONE


def can_delete_in_module(user, module, access=None):
    return module_access(user, module, access=access)["can_delete"]


class ModuleAccessViewSetMixin:
    module = None
    module_action_denied_message = "You cannot modify this module."
    module_delete_denied_message = "You cannot delete from this module."

    def get_module_access_module(self):
        return self.module

    def get_queryset(self):
        queryset = super().get_queryset()
        module = self.get_module_access_module()
        if module and view_scope(self.request.user, module) == ModuleAccessRule.Scope.NONE:
            return queryset.none()
        return queryset

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        module = self.get_module_access_module()
        if not module or request.method in SAFE_METHODS:
            return
        if action_scope(request.user, module) == ModuleAccessRule.Scope.NONE:
            raise PermissionDenied(self.module_action_denied_message)
        if request.method == "DELETE" and not can_delete_in_module(request.user, module):
            raise PermissionDenied(self.module_delete_denied_message)

    def can_view_module(self):
        module = self.get_module_access_module()
        return bool(module) and can_view_module(self.request.user, module)
