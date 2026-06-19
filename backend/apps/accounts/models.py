from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models

from apps.common.models import TimestampedModel


class User(AbstractUser, TimestampedModel):
    ROLE_DISPATCHER = "dispatcher"
    ROLE_EMPLOYEE = "employee"
    ROLE_PURCHASER = "purchaser"
    ROLE_LOGISTICS = "logistics"
    ROLE_SALES = "sales"
    ROLE_CHOICES = (
        (ROLE_DISPATCHER, "Dispatcher"),
        (ROLE_EMPLOYEE, "Employee"),
        (ROLE_PURCHASER, "Purchaser"),
        (ROLE_LOGISTICS, "Logistics"),
        (ROLE_SALES, "Sales"),
    )

    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default=ROLE_EMPLOYEE,
    )
    full_name = models.CharField(max_length=255, blank=True)

    @property
    def role_codes(self):
        if not self.pk:
            return [self.role]
        roles = list(
            self.roles.order_by("role").values_list("role", flat=True)
        )
        return roles or [self.role]

    def has_role(self, role):
        if not self.pk:
            return self.role == role
        return self.roles.filter(role=role).exists() or self.role == role

    def ensure_role(self, role):
        UserRole.objects.get_or_create(user=self, role=role)
        self.sync_employee_profile()

    def remove_role(self, role):
        self.roles.filter(role=role).delete()
        if self.role == role:
            replacement_role = (
                self.roles.order_by("role").values_list("role", flat=True).first()
            )
            if replacement_role:
                self.role = replacement_role
                super().save(update_fields=["role", "updated_at"])
            else:
                UserRole.objects.get_or_create(user=self, role=self.role)
        self.sync_employee_profile()

    def sync_employee_profile(self):
        if self.has_role(self.ROLE_EMPLOYEE):
            EmployeeProfile.objects.get_or_create(user=self)
        else:
            EmployeeProfile.objects.filter(user=self).delete()

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        UserRole.objects.get_or_create(user=self, role=self.role)
        self.sync_employee_profile()

    def __str__(self):
        return self.full_name or self.username


class UserRole(TimestampedModel):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="roles",
    )
    role = models.CharField(max_length=20, choices=User.ROLE_CHOICES)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "role"],
                name="unique_user_role",
            )
        ]
        ordering = ["role"]

    def __str__(self):
        return f"{self.user}: {self.role}"


class EmployeeProfile(TimestampedModel):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="employee_profile",
    )
    position = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    def clean(self):
        super().clean()
        user = getattr(self, "user", None)
        if user is not None and not user.has_role(User.ROLE_EMPLOYEE):
            raise ValidationError(
                {"user": "Employee profile can only be assigned to employee users."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user} profile"


class AccessGroup(TimestampedModel):
    name = models.CharField(max_length=120, unique=True)
    code = models.SlugField(max_length=80, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ModuleAccessRule(TimestampedModel):
    class Module(models.TextChoices):
        PRODUCTION = "production", "Production"
        MICROELECTRONICS = "microelectronics", "Microelectronics"
        PURCHASES = "purchases", "Purchases"
        LOGISTICS = "logistics", "Logistics"
        REPAIRS = "repairs", "Repairs"
        INVENTORY = "inventory", "Inventory"
        CATALOG = "catalog", "Catalog"
        SPECIFICATIONS = "specifications", "Specifications"
        WAREHOUSES = "warehouses", "Warehouses"
        RECEIPTS = "receipts", "Receipts"
        CHATS = "chats", "Chats"
        USERS_ACCESS = "users_access", "Users access"

    class Scope(models.TextChoices):
        NONE = "none", "None"
        OWN = "own", "Own"
        ALL = "all", "All"

    group = models.ForeignKey(
        AccessGroup,
        on_delete=models.CASCADE,
        related_name="rules",
    )
    module = models.CharField(max_length=40, choices=Module.choices)
    view_scope = models.CharField(
        max_length=10,
        choices=Scope.choices,
        default=Scope.NONE,
    )
    action_scope = models.CharField(
        max_length=10,
        choices=Scope.choices,
        default=Scope.NONE,
    )
    can_delete = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["group", "module"],
                name="unique_access_rule_per_group_module",
            )
        ]
        ordering = ["group__name", "module"]

    def __str__(self):
        return f"{self.group}: {self.module}"


class UserAccessGroup(TimestampedModel):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="access_group_memberships",
    )
    group = models.ForeignKey(
        AccessGroup,
        on_delete=models.CASCADE,
        related_name="user_memberships",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "group"],
                name="unique_user_access_group",
            )
        ]
        ordering = ["group__name"]

    def __str__(self):
        return f"{self.user}: {self.group}"
