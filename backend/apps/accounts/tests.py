import importlib

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.contrib import admin
from django.contrib.admin.sites import AdminSite
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.test.client import RequestFactory
from rest_framework.test import APIClient

from apps.accounts.admin import UserAccessGroupInline, UserAdmin
from apps.accounts.access import (
    action_scope,
    can_act_in_module,
    can_delete_in_module,
    can_view_module,
    effective_access,
    view_scope,
)
from apps.accounts.models import (
    AccessGroup,
    EmployeeProfile,
    ModuleAccessRule,
    UserAccessGroup,
    UserRole,
)


class AuthApiTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="dispatcher",
            password="testpass123",
            role="dispatcher",
        )
        self.client = APIClient()

    def test_token_login_and_me(self):
        token_response = self.client.post(
            "/api/auth/token/",
            {"username": "dispatcher", "password": "testpass123"},
            format="json",
        )

        self.assertEqual(token_response.status_code, 200)
        self.assertIn("access", token_response.data)
        self.assertIn("refresh", token_response.data)

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token_response.data['access']}"
        )
        me_response = self.client.get("/api/auth/me/")

        self.assertEqual(me_response.status_code, 200)
        self.assertEqual(me_response.data["username"], "dispatcher")
        self.assertEqual(me_response.data["role"], "dispatcher")
        self.assertEqual(me_response.data["roles"], ["dispatcher"])

    def test_authenticated_user_can_update_own_profile(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.patch(
            "/api/auth/me/",
            {"full_name": "Ivan Dispatcher", "username": "ivan.dispatcher"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["full_name"], "Ivan Dispatcher")
        self.assertEqual(response.data["username"], "ivan.dispatcher")
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, "Ivan Dispatcher")
        self.assertEqual(self.user.username, "ivan.dispatcher")

    def test_me_update_rejects_duplicate_username(self):
        get_user_model().objects.create_user(
            username="taken",
            password="testpass123",
            role="employee",
        )
        self.client.force_authenticate(user=self.user)

        response = self.client.patch(
            "/api/auth/me/",
            {"username": "taken"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.data)

    def test_authenticated_user_can_change_own_password(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            "/api/auth/me/password/",
            {
                "current_password": "testpass123",
                "new_password": "freshpass456",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 204)
        self.assertFalse(
            self.client.login(username="dispatcher", password="testpass123")
        )
        self.assertTrue(
            self.client.login(username="dispatcher", password="freshpass456")
        )

    def test_password_change_rejects_wrong_current_password(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            "/api/auth/me/password/",
            {
                "current_password": "wrongpass",
                "new_password": "freshpass456",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("current_password", response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("testpass123"))

    def test_dispatcher_can_list_active_production_participants(self):
        employee = get_user_model().objects.create_user(
            username="employee",
            password="testpass123",
            role="employee",
            full_name="Ivan Worker",
        )
        get_user_model().objects.create_user(
            username="inactive-employee",
            password="testpass123",
            role="employee",
            is_active=False,
        )
        dispatcher = get_user_model().objects.create_user(
            username="other-dispatcher",
            password="testpass123",
            role="dispatcher",
            full_name="Olga Manager",
        )
        multi_role_employee = get_user_model().objects.create_user(
            username="multi-role-employee",
            password="testpass123",
            role="dispatcher",
            full_name="Petr Multi",
        )
        multi_role_employee.ensure_role("employee")
        self.client.force_authenticate(user=self.user)

        response = self.client.get("/api/auth/employees/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["id"] for row in response.data["results"]],
            [self.user.id, employee.id, multi_role_employee.id, dispatcher.id],
        )
        employee_row = next(row for row in response.data["results"] if row["id"] == employee.id)
        self.assertEqual(employee_row["full_name"], "Ivan Worker")

    def test_authenticated_user_can_list_active_users_filtered_by_role(self):
        logistics_user = get_user_model().objects.create_user(
            username="logistics-user",
            password="testpass123",
            role="employee",
        )
        logistics_user.ensure_role("logistics")
        get_user_model().objects.create_user(
            username="inactive-logistics",
            password="testpass123",
            role="employee",
            is_active=False,
        )
        self.client.force_authenticate(user=self.user)

        response = self.client.get("/api/auth/users/?role=logistics")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.data["results"]], [logistics_user.id])
        self.assertEqual(response.data["results"][0]["roles"], ["employee", "logistics"])

    def test_authenticated_user_can_list_active_users_filtered_by_primary_role(self):
        primary_logistics_user = get_user_model().objects.create_user(
            username="primary-logistics-user",
            password="testpass123",
            role="logistics",
        )
        access_only_user = get_user_model().objects.create_user(
            username="access-only-logistics-user",
            password="testpass123",
            role="purchaser",
        )
        access_only_user.ensure_role("logistics")
        get_user_model().objects.create_user(
            username="inactive-primary-logistics",
            password="testpass123",
            role="logistics",
            is_active=False,
        )
        self.client.force_authenticate(user=self.user)

        response = self.client.get("/api/auth/users/?primary_role=logistics")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["id"] for row in response.data["results"]],
            [primary_logistics_user.id],
        )

    def test_dispatcher_can_list_active_microelectronics_production_participants(self):
        micro_employee = get_user_model().objects.create_user(
            username="micro-employee",
            password="testpass123",
            role="employee",
        )
        general_employee = get_user_model().objects.create_user(
            username="general-employee",
            password="testpass123",
            role="employee",
        )
        dispatcher = get_user_model().objects.create_user(
            username="micro-dispatcher",
            password="testpass123",
            role="dispatcher",
        )
        readonly_employee = get_user_model().objects.create_user(
            username="micro-readonly",
            password="testpass123",
            role="employee",
        )
        micro_group = AccessGroup.objects.get(code="employee_microelectronics")
        dispatcher_group = AccessGroup.objects.get(code="dispatcher_admin")
        readonly_group = AccessGroup.objects.create(
            name="Microelectronics Readonly",
            code="microelectronics_readonly",
        )
        ModuleAccessRule.objects.create(
            group=readonly_group,
            module=ModuleAccessRule.Module.MICROELECTRONICS,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        UserAccessGroup.objects.create(user=self.user, group=dispatcher_group)
        UserAccessGroup.objects.create(user=dispatcher, group=dispatcher_group)
        UserAccessGroup.objects.create(user=micro_employee, group=micro_group)
        UserAccessGroup.objects.create(user=readonly_employee, group=readonly_group)
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            "/api/auth/employees/?module_action=microelectronics"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["id"] for row in response.data["results"]],
            [self.user.id, dispatcher.id, micro_employee.id],
        )
        self.assertNotIn(general_employee.id, [row["id"] for row in response.data["results"]])
        self.assertNotIn(readonly_employee.id, [row["id"] for row in response.data["results"]])

    def test_employee_with_module_action_can_list_microelectronics_participants(self):
        acting_employee = get_user_model().objects.create_user(
            username="micro-acting-employee",
            password="testpass123",
            role="employee",
        )
        target_employee = get_user_model().objects.create_user(
            username="micro-target-employee",
            password="testpass123",
            role="employee",
        )
        general_employee = get_user_model().objects.create_user(
            username="general-target-employee",
            password="testpass123",
            role="employee",
        )
        micro_group = AccessGroup.objects.get(code="employee_microelectronics")
        UserAccessGroup.objects.create(user=acting_employee, group=micro_group)
        UserAccessGroup.objects.create(user=target_employee, group=micro_group)
        self.client.force_authenticate(user=acting_employee)

        response = self.client.get(
            "/api/auth/employees/?module_action=microelectronics"
        )

        self.assertEqual(response.status_code, 200)
        result_ids = [row["id"] for row in response.data["results"]]
        self.assertIn(acting_employee.id, result_ids)
        self.assertIn(target_employee.id, result_ids)
        self.assertNotIn(general_employee.id, result_ids)


class UserRoleMembershipTests(TestCase):
    def test_new_user_gets_legacy_role_membership(self):
        user = get_user_model().objects.create_user(
            username="legacy-dispatcher",
            password="testpass123",
            role="dispatcher",
        )

        self.assertTrue(user.has_role("dispatcher"))
        self.assertEqual(user.role_codes, ["dispatcher"])
        self.assertTrue(
            UserRole.objects.filter(user=user, role="dispatcher").exists()
        )

    def test_new_user_does_not_get_access_group_automatically(self):
        user = get_user_model().objects.create_user(
            username="new-employee-without-access",
            password="testpass123",
            role="employee",
        )

        self.assertFalse(user.access_group_memberships.exists())

    def test_user_can_have_multiple_roles(self):
        user = get_user_model().objects.create_user(
            username="multi",
            password="testpass123",
            role="employee",
        )

        user.ensure_role("dispatcher")
        user.ensure_role("logistics")

        self.assertTrue(user.has_role("employee"))
        self.assertTrue(user.has_role("dispatcher"))
        self.assertTrue(user.has_role("logistics"))
        self.assertFalse(user.has_role("purchaser"))
        self.assertEqual(user.role_codes, ["dispatcher", "employee", "logistics"])

    def test_employee_profile_follows_employee_role_membership(self):
        user = get_user_model().objects.create_user(
            username="role-profile",
            password="testpass123",
            role="dispatcher",
        )

        self.assertFalse(EmployeeProfile.objects.filter(user=user).exists())

        user.ensure_role("employee")

        self.assertTrue(EmployeeProfile.objects.filter(user=user).exists())

        user.remove_role("employee")

        self.assertFalse(EmployeeProfile.objects.filter(user=user).exists())

    def test_removing_legacy_role_switches_default_to_remaining_role(self):
        user = get_user_model().objects.create_user(
            username="remove-legacy-role",
            password="testpass123",
            role="employee",
        )
        user.ensure_role("dispatcher")

        user.remove_role("employee")
        user.refresh_from_db()

        self.assertFalse(user.has_role("employee"))
        self.assertTrue(user.has_role("dispatcher"))
        self.assertEqual(user.role, "dispatcher")


class UserEmployeeProfileInvariantTests(TestCase):
    def test_employee_user_gets_profile_on_create(self):
        user = get_user_model().objects.create_user(
            username="employee",
            password="testpass123",
            role="employee",
        )

        self.assertTrue(
            EmployeeProfile.objects.filter(user=user).exists(),
            "Employee users should automatically get an employee profile.",
        )

    def test_dispatcher_user_does_not_get_profile_on_create(self):
        user = get_user_model().objects.create_user(
            username="dispatcher-no-profile",
            password="testpass123",
            role="dispatcher",
        )

        self.assertFalse(EmployeeProfile.objects.filter(user=user).exists())

    def test_saving_employee_role_creates_missing_profile(self):
        user = get_user_model().objects.create_user(
            username="promoted-employee",
            password="testpass123",
            role="dispatcher",
        )

        user.ensure_role("employee")

        self.assertTrue(EmployeeProfile.objects.filter(user=user).exists())

    def test_switching_to_dispatcher_deletes_existing_profile(self):
        user = get_user_model().objects.create_user(
            username="demoted-dispatcher",
            password="testpass123",
            role="employee",
        )

        user.ensure_role("dispatcher")
        user.role = "dispatcher"
        user.save()
        user.remove_role("employee")

        self.assertFalse(EmployeeProfile.objects.filter(user=user).exists())

    def test_cannot_create_profile_for_non_employee_user(self):
        user = get_user_model().objects.create_user(
            username="direct-profile-dispatcher",
            password="testpass123",
            role="dispatcher",
        )

        with self.assertRaises(ValidationError):
            EmployeeProfile.objects.create(user=user)


class AccessGroupModelTests(TestCase):
    def test_effective_access_groups_can_be_assigned_to_user(self):
        user = get_user_model().objects.create_user(
            username="access-user",
            password="testpass123",
            role="employee",
        )
        group = AccessGroup.objects.create(
            name="Production Viewer",
            code="production_viewer",
            description="Read-only production access",
        )
        ModuleAccessRule.objects.create(
            group=group,
            module=ModuleAccessRule.Module.PRODUCTION,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
            can_delete=False,
        )
        UserAccessGroup.objects.create(user=user, group=group)

        self.assertEqual(
            user.access_group_memberships.get().group.code,
            "production_viewer",
        )
        self.assertEqual(group.rules.get().view_scope, ModuleAccessRule.Scope.ALL)

    def test_access_rule_is_unique_per_group_and_module(self):
        group = AccessGroup.objects.create(
            name="Purchaser Test",
            code="purchaser_test",
            description="Purchasing access",
        )
        ModuleAccessRule.objects.create(
            group=group,
            module=ModuleAccessRule.Module.PURCHASES,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            ModuleAccessRule.objects.create(
                group=group,
                module=ModuleAccessRule.Module.PURCHASES,
                view_scope=ModuleAccessRule.Scope.OWN,
                action_scope=ModuleAccessRule.Scope.OWN,
            )

    def test_user_access_group_is_unique_per_user_and_group(self):
        user = get_user_model().objects.create_user(
            username="unique-access-user",
            password="testpass123",
            role="employee",
        )
        group = AccessGroup.objects.create(
            name="Unique Membership Group",
            code="unique_membership_group",
            description="Membership uniqueness test",
        )
        UserAccessGroup.objects.create(user=user, group=group)

        with self.assertRaises(IntegrityError), transaction.atomic():
            UserAccessGroup.objects.create(user=user, group=group)

    def test_seeded_access_groups_and_rules_exist(self):
        required_codes = {
            "dispatcher_admin",
            "employee_general",
            "employee_microelectronics",
            "sales",
            "purchaser",
            "logistics",
            "viewer",
        }
        actual_codes = set(AccessGroup.objects.values_list("code", flat=True))

        self.assertTrue(required_codes.issubset(actual_codes))

        dispatcher_users_rule = ModuleAccessRule.objects.get(
            group__code="dispatcher_admin",
            module=ModuleAccessRule.Module.USERS_ACCESS,
        )
        self.assertEqual(dispatcher_users_rule.view_scope, ModuleAccessRule.Scope.ALL)
        self.assertEqual(dispatcher_users_rule.action_scope, ModuleAccessRule.Scope.ALL)
        self.assertFalse(dispatcher_users_rule.can_delete)

        viewer_production_rule = ModuleAccessRule.objects.get(
            group__code="viewer",
            module=ModuleAccessRule.Module.PRODUCTION,
        )
        self.assertEqual(viewer_production_rule.view_scope, ModuleAccessRule.Scope.ALL)
        self.assertEqual(viewer_production_rule.action_scope, ModuleAccessRule.Scope.NONE)
        self.assertFalse(viewer_production_rule.can_delete)


class DefaultAccessGroupAssignmentTests(TestCase):
    def run_access_group_backfill(self):
        migration = importlib.import_module(
            "apps.accounts.migrations.0005_backfill_access_groups"
        )
        migration.backfill_access_groups(django_apps, None)

    def group_codes_for(self, user):
        return sorted(
            user.access_group_memberships.values_list("group__code", flat=True)
        )

    def test_backfill_assigns_dispatcher_access_group_from_legacy_role(self):
        user = get_user_model().objects.create_user(
            username="dispatcher-access",
            password="testpass123",
            role="dispatcher",
        )
        UserRole.objects.filter(user=user, role="dispatcher").delete()

        self.assertFalse(user.access_group_memberships.exists())

        self.run_access_group_backfill()

        self.assertEqual(self.group_codes_for(user), ["dispatcher_admin"])

    def test_backfill_assigns_access_groups_from_normalized_roles_idempotently(self):
        user = get_user_model().objects.create_user(
            username="sales-purchaser",
            password="testpass123",
            role="sales",
        )
        user.ensure_role("purchaser")

        self.assertFalse(user.access_group_memberships.exists())

        self.run_access_group_backfill()
        self.run_access_group_backfill()

        self.assertEqual(self.group_codes_for(user), ["purchaser", "sales"])
        self.assertEqual(user.access_group_memberships.count(), 2)

    def test_backfill_fails_when_expected_seed_group_is_missing(self):
        AccessGroup.objects.filter(code="logistics").delete()

        with self.assertRaisesMessage(
            RuntimeError,
            "Missing access groups for backfill: logistics",
        ):
            self.run_access_group_backfill()


class EffectiveAccessTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_effective_access_merges_group_rules_by_highest_scope(self):
        user = get_user_model().objects.create_user(
            username="merged-access",
            password="testpass123",
            role="employee",
        )
        read_group = AccessGroup.objects.create(
            name="Read production",
            code="read_production",
        )
        own_group = AccessGroup.objects.create(
            name="Own production",
            code="own_production",
        )
        ModuleAccessRule.objects.create(
            group=read_group,
            module=ModuleAccessRule.Module.PRODUCTION,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        ModuleAccessRule.objects.create(
            group=own_group,
            module=ModuleAccessRule.Module.PRODUCTION,
            view_scope=ModuleAccessRule.Scope.OWN,
            action_scope=ModuleAccessRule.Scope.OWN,
        )
        UserAccessGroup.objects.create(user=user, group=read_group)
        UserAccessGroup.objects.create(user=user, group=own_group)

        access = effective_access(user)

        self.assertEqual(access["production"]["view_scope"], "all")
        self.assertEqual(access["production"]["action_scope"], "own")
        self.assertFalse(access["production"]["can_delete"])

    def test_access_endpoint_returns_effective_module_access(self):
        user = get_user_model().objects.create_user(
            username="access-api",
            password="testpass123",
            role="employee",
        )
        group = AccessGroup.objects.create(name="Viewer Test", code="viewer-test")
        ModuleAccessRule.objects.create(
            group=group,
            module=ModuleAccessRule.Module.REPAIRS,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        UserAccessGroup.objects.create(user=user, group=group)
        self.client.force_authenticate(user=user)

        response = self.client.get("/api/auth/access/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["modules"]["repairs"]["view_scope"], "all")
        self.assertEqual(response.data["modules"]["repairs"]["action_scope"], "none")

    def test_effective_access_ignores_inactive_groups(self):
        user = get_user_model().objects.create_user(
            username="inactive-access",
            password="testpass123",
            role="employee",
        )
        group = AccessGroup.objects.create(
            name="Inactive Production",
            code="inactive-production",
            is_active=False,
        )
        ModuleAccessRule.objects.create(
            group=group,
            module=ModuleAccessRule.Module.PRODUCTION,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
            can_delete=True,
        )
        UserAccessGroup.objects.create(user=user, group=group)

        access = effective_access(user)

        self.assertEqual(access["production"]["view_scope"], "none")
        self.assertEqual(access["production"]["action_scope"], "none")
        self.assertFalse(access["production"]["can_delete"])

    def test_effective_access_merges_can_delete_with_or_behavior(self):
        user = get_user_model().objects.create_user(
            username="delete-access",
            password="testpass123",
            role="employee",
        )
        no_delete_group = AccessGroup.objects.create(
            name="No Delete Production",
            code="no-delete-production",
        )
        delete_group = AccessGroup.objects.create(
            name="Delete Production",
            code="delete-production",
        )
        ModuleAccessRule.objects.create(
            group=no_delete_group,
            module=ModuleAccessRule.Module.PRODUCTION,
            can_delete=False,
        )
        ModuleAccessRule.objects.create(
            group=delete_group,
            module=ModuleAccessRule.Module.PRODUCTION,
            can_delete=True,
        )
        UserAccessGroup.objects.create(user=user, group=no_delete_group)
        UserAccessGroup.objects.create(user=user, group=delete_group)

        access = effective_access(user)

        self.assertTrue(access["production"]["can_delete"])

    def test_effective_access_includes_default_entry_for_every_module(self):
        user = get_user_model().objects.create_user(
            username="default-access",
            password="testpass123",
            role="employee",
        )

        access = effective_access(user)

        self.assertEqual(
            set(access.keys()),
            {module for module, _label in ModuleAccessRule.Module.choices},
        )
        for module, _label in ModuleAccessRule.Module.choices:
            self.assertEqual(access[module]["module"], module)
            self.assertEqual(access[module]["view_scope"], "none")
            self.assertEqual(access[module]["action_scope"], "none")
            self.assertFalse(access[module]["can_delete"])

    def test_access_endpoint_requires_authentication(self):
        response = self.client.get("/api/auth/access/")

        self.assertEqual(response.status_code, 401)

    def test_access_helpers_accept_precomputed_access(self):
        user = get_user_model().objects.create_user(
            username="precomputed-access",
            password="testpass123",
            role="employee",
        )
        access = {
            ModuleAccessRule.Module.PRODUCTION: {
                "module": ModuleAccessRule.Module.PRODUCTION,
                "view_scope": ModuleAccessRule.Scope.ALL,
                "action_scope": ModuleAccessRule.Scope.OWN,
                "can_delete": True,
            }
        }

        with self.assertNumQueries(0):
            self.assertEqual(
                view_scope(user, ModuleAccessRule.Module.PRODUCTION, access=access),
                ModuleAccessRule.Scope.ALL,
            )
            self.assertEqual(
                action_scope(user, ModuleAccessRule.Module.PRODUCTION, access=access),
                ModuleAccessRule.Scope.OWN,
            )
            self.assertTrue(
                can_view_module(user, ModuleAccessRule.Module.PRODUCTION, access=access)
            )
            self.assertTrue(
                can_act_in_module(user, ModuleAccessRule.Module.PRODUCTION, access=access)
            )
            self.assertTrue(
                can_delete_in_module(
                    user,
                    ModuleAccessRule.Module.PRODUCTION,
                    access=access,
                )
            )


class AccessManagementApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def make_user_access_admin(self, *, action_scope_value=ModuleAccessRule.Scope.ALL, can_delete=False):
        user = get_user_model().objects.create_user(
            username=f"access-admin-{action_scope_value}-{can_delete}",
            password="testpass123",
            role="employee",
        )
        group = AccessGroup.objects.create(
            name=f"Users access {action_scope_value} {can_delete}",
            code=f"users_access_{action_scope_value}_{int(can_delete)}",
        )
        ModuleAccessRule.objects.create(
            group=group,
            module=ModuleAccessRule.Module.USERS_ACCESS,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=action_scope_value,
            can_delete=can_delete,
        )
        UserAccessGroup.objects.create(user=user, group=group)
        return user

    def test_user_without_users_access_cannot_view_management_api(self):
        user = get_user_model().objects.create_user(
            username="no-users-access",
            password="testpass123",
            role="employee",
        )
        self.client.force_authenticate(user=user)

        response = self.client.get("/api/auth/access-groups/")

        self.assertEqual(response.status_code, 403)

    def test_read_only_users_access_can_view_but_not_change_groups(self):
        user = self.make_user_access_admin(
            action_scope_value=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=user)

        list_response = self.client.get("/api/auth/access-groups/")
        create_response = self.client.post(
            "/api/auth/access-groups/",
            {"name": "Blocked", "code": "blocked", "rules": []},
            format="json",
        )

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(create_response.status_code, 403)

    def test_users_access_admin_can_assign_groups_to_user(self):
        admin_user = self.make_user_access_admin()
        target = get_user_model().objects.create_user(
            username="target-user",
            password="testpass123",
            role="employee",
        )
        assigned_group = AccessGroup.objects.create(
            name="Assigned Access",
            code="assigned_access",
        )
        self.client.force_authenticate(user=admin_user)

        response = self.client.patch(
            f"/api/auth/user-access/{target.id}/",
            {"access_group_ids": [assigned_group.id]},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["access_group_ids"], [assigned_group.id])
        self.assertEqual(
            list(target.access_group_memberships.values_list("group_id", flat=True)),
            [assigned_group.id],
        )

    def test_users_access_admin_can_update_group_rules(self):
        admin_user = self.make_user_access_admin()
        group = AccessGroup.objects.create(
            name="Editable Access",
            code="editable_access",
        )
        self.client.force_authenticate(user=admin_user)

        response = self.client.patch(
            f"/api/auth/access-groups/{group.id}/",
            {
                "rules": [
                    {
                        "module": ModuleAccessRule.Module.PRODUCTION,
                        "view_scope": ModuleAccessRule.Scope.ALL,
                        "action_scope": ModuleAccessRule.Scope.OWN,
                        "can_delete": False,
                    }
                ]
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        rule = ModuleAccessRule.objects.get(
            group=group,
            module=ModuleAccessRule.Module.PRODUCTION,
        )
        self.assertEqual(rule.view_scope, ModuleAccessRule.Scope.ALL)
        self.assertEqual(rule.action_scope, ModuleAccessRule.Scope.OWN)

    def test_group_delete_requires_delete_access(self):
        admin_user = self.make_user_access_admin(can_delete=False)
        group = AccessGroup.objects.create(
            name="Protected Access",
            code="protected_access",
        )
        self.client.force_authenticate(user=admin_user)

        response = self.client.delete(f"/api/auth/access-groups/{group.id}/")

        self.assertEqual(response.status_code, 403)
        self.assertTrue(AccessGroup.objects.filter(id=group.id).exists())


class UserAdminConfigurationTests(TestCase):
    def test_add_form_exposes_role_and_full_name_fields(self):
        site = AdminSite()
        admin = UserAdmin(get_user_model(), site)
        request = RequestFactory().get("/admin/accounts/user/add/")
        request.user = get_user_model().objects.create_superuser(
            username="admin",
            password="testpass123",
            email="admin@example.com",
        )

        form_class = admin.get_form(request, obj=None)

        self.assertIn("role", form_class.base_fields)
        self.assertIn("full_name", form_class.base_fields)

    def test_user_admin_exposes_role_memberships_inline(self):
        site = AdminSite()
        admin = UserAdmin(get_user_model(), site)
        user = get_user_model().objects.create_user(
            username="admin-role-display",
            password="testpass123",
            role="dispatcher",
        )

        self.assertEqual(admin.list_roles(user), "dispatcher")
        self.assertTrue(
            any(inline.model is UserRole for inline in admin.inlines),
            "User admin should expose normalized role memberships inline.",
        )

    def test_user_admin_list_uses_clear_role_and_access_columns(self):
        site = AdminSite()
        user_admin = UserAdmin(get_user_model(), site)

        self.assertEqual(
            user_admin.list_display,
            ("username", "list_roles", "admin_access", "is_active"),
        )
        self.assertNotIn("role", user_admin.list_display)
        self.assertEqual(user_admin.admin_access.short_description, "Admin access")

    def test_employee_profile_is_not_exposed_as_separate_admin_section(self):
        self.assertNotIn(EmployeeProfile, admin.site._registry)


class AccessAdminConfigurationTests(TestCase):
    def test_user_admin_exposes_access_groups_inline(self):
        site = AdminSite()
        user_admin = UserAdmin(get_user_model(), site)

        self.assertTrue(
            any(inline.model is UserAccessGroup for inline in user_admin.inlines),
            "User admin should expose access group memberships inline.",
        )

    def test_user_access_group_inline_requires_at_least_one_group(self):
        site = AdminSite()
        inline = UserAccessGroupInline(get_user_model(), site)
        request = RequestFactory().get("/admin/accounts/user/add/")
        request.user = get_user_model().objects.create_superuser(
            username="admin-access-inline",
            password="testpass123",
            email="admin-inline@example.com",
        )
        formset_class = inline.get_formset(request, obj=None)
        prefix = formset_class.get_default_prefix()
        formset = formset_class(
            data={
                f"{prefix}-TOTAL_FORMS": "0",
                f"{prefix}-INITIAL_FORMS": "0",
                f"{prefix}-MIN_NUM_FORMS": "0",
                f"{prefix}-MAX_NUM_FORMS": "1000",
            },
            instance=get_user_model()(username="missing-access-group"),
        )

        self.assertFalse(formset.is_valid())
        self.assertIn(
            "Choose at least one access group.",
            formset.non_form_errors(),
        )
