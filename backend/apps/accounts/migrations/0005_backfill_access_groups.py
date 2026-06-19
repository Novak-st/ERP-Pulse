from django.db import migrations


ROLE_TO_GROUP = {
    "dispatcher": "dispatcher_admin",
    "employee": "employee_general",
    "sales": "sales",
    "purchaser": "purchaser",
    "logistics": "logistics",
}


def backfill_access_groups(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    UserRole = apps.get_model("accounts", "UserRole")
    AccessGroup = apps.get_model("accounts", "AccessGroup")
    UserAccessGroup = apps.get_model("accounts", "UserAccessGroup")

    groups = {
        code: group_id
        for group_id, code in AccessGroup.objects.filter(
            code__in=ROLE_TO_GROUP.values()
        ).values_list("id", "code")
    }
    missing_group_codes = set(ROLE_TO_GROUP.values()) - set(groups)
    if missing_group_codes:
        raise RuntimeError(
            "Missing access groups for backfill: "
            f"{', '.join(sorted(missing_group_codes))}"
        )

    roles_by_user_id = {}
    for user_id, role in UserRole.objects.values_list("user_id", "role"):
        roles_by_user_id.setdefault(user_id, set()).add(role)

    for user_id, role in User.objects.values_list("id", "role"):
        role_codes = set(roles_by_user_id.get(user_id, set()))
        if role:
            role_codes.add(role)
        for role_code in role_codes:
            group_code = ROLE_TO_GROUP.get(role_code)
            group_id = groups.get(group_code)
            if group_id is not None:
                UserAccessGroup.objects.get_or_create(
                    user_id=user_id,
                    group_id=group_id,
                )


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0004_access_groups"),
    ]

    operations = [
        migrations.RunPython(backfill_access_groups, noop_reverse),
    ]
