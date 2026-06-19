from django.contrib import admin
from django.db import IntegrityError
from django.test import TestCase
from rest_framework.test import APITestCase

from apps.accounts.models import AccessGroup, ModuleAccessRule, User, UserAccessGroup
from apps.warehouses.models import Warehouse


def grant_module_access(
    user,
    module,
    view_scope=ModuleAccessRule.Scope.ALL,
    action_scope=ModuleAccessRule.Scope.ALL,
    can_delete=True,
):
    group = AccessGroup.objects.create(
        name=f"{user.username}-{module}-access",
        code=f"{user.username}-{module}-access",
    )
    ModuleAccessRule.objects.create(
        group=group,
        module=module,
        view_scope=view_scope,
        action_scope=action_scope,
        can_delete=can_delete,
    )
    UserAccessGroup.objects.create(user=user, group=group)


class WarehouseModelTests(TestCase):
    def test_warehouse_string_representation_uses_code_and_name(self):
        warehouse = Warehouse.objects.create(code="MAIN", name="Main warehouse")

        self.assertEqual(str(warehouse), "MAIN - Main warehouse")

    def test_warehouse_code_is_unique(self):
        Warehouse.objects.create(code="MAIN", name="Main warehouse")

        with self.assertRaises(IntegrityError):
            Warehouse.objects.create(code="MAIN", name="Overflow warehouse")


class WarehouseAdminTests(TestCase):
    def test_warehouse_is_registered_in_admin(self):
        self.assertIn(Warehouse, admin.site._registry)

    def test_warehouse_admin_exposes_code_lookup(self):
        warehouse_admin = admin.site._registry[Warehouse]

        self.assertIn("code", warehouse_admin.list_display)
        self.assertIn("code", warehouse_admin.search_fields)


class WarehouseApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="warehouse-api",
            password="password",
            role=User.ROLE_DISPATCHER,
        )
        grant_module_access(
            self.user,
            ModuleAccessRule.Module.WAREHOUSES,
            can_delete=True,
        )
        self.client.force_authenticate(user=self.user)

    def test_search_matches_cyrillic_names_regardless_of_case(self):
        Warehouse.objects.create(code="MASK", name="Склад Масок")

        response = self.client.get("/api/warehouses/warehouses/", {"search": "мас"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["name"], "Склад Масок")

    def test_read_only_warehouses_user_can_read_but_cannot_mutate(self):
        warehouse = Warehouse.objects.create(code="RO", name="Read only")
        user = User.objects.create_user(username="warehouse-read-only", password="password")
        grant_module_access(
            user,
            ModuleAccessRule.Module.WAREHOUSES,
            action_scope=ModuleAccessRule.Scope.NONE,
            can_delete=False,
        )
        self.client.force_authenticate(user=user)

        list_response = self.client.get("/api/warehouses/warehouses/")
        detail_response = self.client.get(f"/api/warehouses/warehouses/{warehouse.id}/")
        create_response = self.client.post(
            "/api/warehouses/warehouses/",
            {"code": "BLOCKED", "name": "Blocked"},
            format="json",
        )
        update_response = self.client.patch(
            f"/api/warehouses/warehouses/{warehouse.id}/",
            {"name": "Blocked"},
            format="json",
        )
        delete_response = self.client.delete(f"/api/warehouses/warehouses/{warehouse.id}/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["count"], 1)
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(update_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)
        warehouse.refresh_from_db()
        self.assertEqual(warehouse.name, "Read only")
        self.assertFalse(Warehouse.objects.filter(code="BLOCKED").exists())

    def test_no_view_warehouses_user_sees_no_warehouses(self):
        warehouse = Warehouse.objects.create(code="NOVIEW", name="No view")
        self.client.force_authenticate(
            user=User.objects.create_user(username="warehouse-no-view", password="password")
        )

        list_response = self.client.get("/api/warehouses/warehouses/")
        detail_response = self.client.get(f"/api/warehouses/warehouses/{warehouse.id}/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["count"], 0)
        self.assertEqual(detail_response.status_code, 404)
