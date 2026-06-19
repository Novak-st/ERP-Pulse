from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password

from apps.accounts.models import (
    AccessGroup,
    ModuleAccessRule,
    User,
    UserAccessGroup,
)


class AccessModuleSerializer(serializers.Serializer):
    module = serializers.CharField()
    view_scope = serializers.ChoiceField(choices=ModuleAccessRule.Scope.choices)
    action_scope = serializers.ChoiceField(choices=ModuleAccessRule.Scope.choices)
    can_delete = serializers.BooleanField()


class UserSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()

    def get_roles(self, obj):
        return obj.role_codes

    class Meta:
        model = User
        fields = ("id", "username", "full_name", "role", "roles", "is_active")


class CurrentUserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("username", "full_name")

    def validate_username(self, value):
        queryset = User.objects.filter(username=value)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("A user with that username already exists.")
        return value


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_current_password(self, value):
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate_new_password(self, value):
        validate_password(value, self.context["request"].user)
        return value


class ModuleAccessRuleAdminSerializer(serializers.ModelSerializer):
    module_label = serializers.CharField(source="get_module_display", read_only=True)

    class Meta:
        model = ModuleAccessRule
        fields = (
            "id",
            "module",
            "module_label",
            "view_scope",
            "action_scope",
            "can_delete",
        )
        read_only_fields = ("id", "module_label")


class AccessGroupSerializer(serializers.ModelSerializer):
    rules = ModuleAccessRuleAdminSerializer(many=True, required=False)

    class Meta:
        model = AccessGroup
        fields = ("id", "name", "code", "description", "is_active", "rules")

    def create(self, validated_data):
        rules_data = validated_data.pop("rules", [])
        group = AccessGroup.objects.create(**validated_data)
        self._sync_rules(group, rules_data)
        return group

    def update(self, instance, validated_data):
        rules_data = validated_data.pop("rules", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save()
        if rules_data is not None:
            self._sync_rules(instance, rules_data)
        return instance

    def _sync_rules(self, group, rules_data):
        supplied_modules = {rule["module"] for rule in rules_data}
        for rule_data in rules_data:
            ModuleAccessRule.objects.update_or_create(
                group=group,
                module=rule_data["module"],
                defaults={
                    "view_scope": rule_data.get("view_scope", ModuleAccessRule.Scope.NONE),
                    "action_scope": rule_data.get("action_scope", ModuleAccessRule.Scope.NONE),
                    "can_delete": rule_data.get("can_delete", False),
                },
            )
        for module, _label in ModuleAccessRule.Module.choices:
            if module not in supplied_modules:
                ModuleAccessRule.objects.get_or_create(
                    group=group,
                    module=module,
                    defaults={
                        "view_scope": ModuleAccessRule.Scope.NONE,
                        "action_scope": ModuleAccessRule.Scope.NONE,
                        "can_delete": False,
                    },
                )


class UserAccessSerializer(UserSerializer):
    access_group_ids = serializers.SerializerMethodField()
    access_groups = serializers.SerializerMethodField()

    def get_access_group_ids(self, obj):
        return list(
            obj.access_group_memberships.order_by("group__name").values_list(
                "group_id",
                flat=True,
            )
        )

    def get_access_groups(self, obj):
        memberships = obj.access_group_memberships.select_related("group").order_by(
            "group__name"
        )
        return [
            {
                "id": membership.group_id,
                "name": membership.group.name,
                "code": membership.group.code,
                "is_active": membership.group.is_active,
            }
            for membership in memberships
        ]

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ("access_group_ids", "access_groups")


class UserAccessUpdateSerializer(serializers.Serializer):
    access_group_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=True,
    )

    def validate_access_group_ids(self, value):
        group_ids = set(value)
        existing_ids = set(
            AccessGroup.objects.filter(id__in=group_ids).values_list("id", flat=True)
        )
        missing_ids = sorted(group_ids - existing_ids)
        if missing_ids:
            raise serializers.ValidationError(
                f"Unknown access group ids: {', '.join(map(str, missing_ids))}"
            )
        return list(group_ids)

    def update(self, instance, validated_data):
        group_ids = validated_data["access_group_ids"]
        UserAccessGroup.objects.filter(user=instance).exclude(
            group_id__in=group_ids,
        ).delete()
        existing_group_ids = set(
            UserAccessGroup.objects.filter(user=instance).values_list("group_id", flat=True)
        )
        for group_id in group_ids:
            if group_id not in existing_group_ids:
                UserAccessGroup.objects.create(user=instance, group_id=group_id)
        return instance

    def create(self, validated_data):
        raise NotImplementedError
