from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django import forms
from django.forms.models import BaseInlineFormSet

from apps.accounts.models import AccessGroup, ModuleAccessRule, User, UserAccessGroup, UserRole


class RequiredAccessGroupInlineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        has_group = any(
            form.cleaned_data
            and not form.cleaned_data.get("DELETE", False)
            and form.cleaned_data.get("group")
            for form in self.forms
        )
        if not has_group:
            raise forms.ValidationError("Choose at least one access group.")


class UserRoleInline(admin.TabularInline):
    model = UserRole
    extra = 0


class UserAccessGroupInline(admin.TabularInline):
    model = UserAccessGroup
    formset = RequiredAccessGroupInlineFormSet
    extra = 1


class ModuleAccessRuleInline(admin.TabularInline):
    model = ModuleAccessRule
    extra = 0


@admin.register(AccessGroup)
class AccessGroupAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "is_active")
    search_fields = ("name", "code", "description")
    list_filter = ("is_active",)
    inlines = (ModuleAccessRuleInline,)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (
        ("ERP Pulse", {"fields": ("role", "full_name")}),
    )
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("ERP Pulse", {"fields": ("role", "full_name", "created_at", "updated_at")}),
    )
    readonly_fields = ("created_at", "updated_at")
    inlines = (UserRoleInline, UserAccessGroupInline)
    list_display = ("username", "list_roles", "admin_access", "is_active")

    @admin.display(description="Roles")
    def list_roles(self, obj):
        return ", ".join(obj.role_codes)

    @admin.display(boolean=True, description="Admin access")
    def admin_access(self, obj):
        return obj.is_staff
