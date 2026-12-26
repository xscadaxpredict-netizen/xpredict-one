"""
The Admin panel's sections, actions and permissions as the owner set them
(C79; `permissions/0017` and `0018`, 2026-11-18).

WRITTEN AGAINST THE OWNER'S FINAL LIST, not against the migrations' own lists --
a test that read the same list it checks would pass for anything.
"""

from __future__ import annotations

import pytest

from core.permissions.models import Action, ActionKind, AppSection, Permission, Role

pytestmark = pytest.mark.django_db

# The owner's final list: permission -> (section code, action code).
FINAL = {
    "admin.organization_info.view": ("organization_info", "view"),
    "admin.application.view": ("application", "view"),
    "admin.application.create": ("application", "create"),
    "admin.application.view_users": ("application", "view_users"),
    "admin.application.view_conditional_assignment": (
        "application",
        "view_conditional_assignment",
    ),
    "admin.user.view": ("user", "view"),
    "admin.user.create": ("user", "create"),
    "admin.user.update": ("user", "update"),
    "admin.user.delete": ("user", "delete"),
    "admin.user.deactivate": ("user", "deactivate"),
    "admin.user.resend_invitation": ("user", "resend_invitation"),
    "admin.user.assign_app": ("user", "assign_app"),
    "admin.user.unassign_app": ("user", "unassign_app"),
    "admin.user.disable_app": ("user", "disable_app"),
    # The app tile's Edit (the owner, 2026-11-20, `permissions/0019`).
    "admin.user.edit_app": ("user", "edit_app"),
    "admin.admin.view": ("admin", "view"),
    "admin.admin.assign_admin": ("admin", "assign_admin"),
    "admin.admin.unassign_admin": ("admin", "unassign_admin"),
    "admin.app_admin.view": ("app_admin", "view"),
    "admin.role.view": ("role", "view"),
    "admin.role.create": ("role", "create"),
    "admin.role.update": ("role", "update"),
    "admin.role.delete": ("role", "delete"),
    # Territory Management (T2b, `permissions/0045`, 2026-12-14): moved from DMS settings.
    "admin.territory.view": ("territory", "view"),
    "admin.territory.create": ("territory", "create"),
    "admin.territory.update": ("territory", "update"),
    "admin.territory.set_status": ("territory", "set_status"),
    "admin.territory.delete": ("territory", "delete"),
    # Its People tab places people in any app (T3, `permissions/0046`, 2026-12-14).
    "admin.territory.assign_people": ("territory", "assign_people"),
    # Security & Controls -> Position (`permissions/0048`, 2026-12-17).
    "admin.position.view": ("position", "view"),
    "admin.position.create": ("position", "create"),
    "admin.position.update": ("position", "update"),
    "admin.position.delete": ("position", "delete"),
    # The geography tree (`permissions/0052`, 2026-12-22).
    "admin.geography.view": ("geography", "view"),
    "admin.geography.create": ("geography", "create"),
    "admin.geography.update": ("geography", "update"),
    "admin.geography.delete": ("geography", "delete"),
    "admin.geography.assign_territories": ("geography", "assign_territories"),
}


def tree(app: str) -> list[tuple[str, str, str, str | None]]:
    """(level, code, name, parent code), parents first, siblings in order."""
    rows = []

    def walk(parent):
        for section in AppSection.objects.filter(app_id=app, parent=parent).order_by(
            "display_order"
        ):
            rows.append((section.level, section.code, section.name, parent and parent.code))
            walk(section)

    walk(None)
    return rows


class TestTheActions:
    def test_the_four_basic_then_the_specials(self):
        assert list(Action.objects.values_list("code", "kind")) == [
            ("view", ActionKind.BASIC),
            ("create", ActionKind.BASIC),
            ("update", ActionKind.BASIC),
            ("delete", ActionKind.BASIC),
            ("view_users", ActionKind.SPECIAL),
            ("view_conditional_assignment", ActionKind.SPECIAL),
            ("deactivate", ActionKind.SPECIAL),
            ("resend_invitation", ActionKind.SPECIAL),
            ("assign_app", ActionKind.SPECIAL),
            ("unassign_app", ActionKind.SPECIAL),
            ("disable_app", ActionKind.SPECIAL),
            ("assign_admin", ActionKind.SPECIAL),
            ("unassign_admin", ActionKind.SPECIAL),
            ("edit_app", ActionKind.SPECIAL),
            # DMS's, from `permissions/0029` (2026-11-28; `test_dms_sections.py`).
            ("add_followup", ActionKind.SPECIAL),
            ("edit_followup", ActionKind.SPECIAL),
            ("delete_followup", ActionKind.SPECIAL),
            ("assign", ActionKind.SPECIAL),
            ("send", ActionKind.SPECIAL),
            ("download", ActionKind.SPECIAL),
            ("print", ActionKind.SPECIAL),
            ("confirm", ActionKind.SPECIAL),
            # Starting a visit, in SMS (`permissions/0058`, 2026-12-26).
            ("start", ActionKind.SPECIAL),
            ("record_payout", ActionKind.SPECIAL),
            ("set_status", ActionKind.SPECIAL),
            # The sales order flow (`permissions/0030`): unconfirm became void.
            ("reject", ActionKind.SPECIAL),
            ("void", ActionKind.SPECIAL),
            # Services -> Requests (`permissions/0033`, 2026-12-01).
            ("cancel", ActionKind.SPECIAL),
            # Services -> Service Reports (`permissions/0041`, 2026-12-08).
            ("sign", ActionKind.SPECIAL),
            ("reopen", ActionKind.SPECIAL),
            # Territory Management's People tab (`permissions/0046`, T3, 2026-12-14).
            ("assign_people", ActionKind.SPECIAL),
            # Geography's Assign territories (`permissions/0052`, 2026-12-22).
            ("assign_territories", ActionKind.SPECIAL),
        ]


class TestTheAdminPanelsSections:
    def test_are_the_owners_tree(self):
        assert tree("admin") == [
            ("module", "organization", "Organization", None),
            ("sub_module", "profile", "Profile", "organization"),
            ("tab", "organization_info", "Organization Info", "profile"),
            ("module", "app_management", "App Management", None),
            ("sub_module", "application", "Applications", "app_management"),
            ("module", "user_management", "User Management", None),
            ("sub_module", "user", "Users", "user_management"),
            ("sub_module", "admins_and_roles", "Admins and Roles", "user_management"),
            ("tab", "admin", "Admins", "admins_and_roles"),
            ("tab", "app_admin", "App Admins", "admins_and_roles"),
            ("tab", "role", "Roles", "admins_and_roles"),
            # Security & Controls -> Territory Management (T2b, `permissions/0045`, 2026-12-14).
            ("module", "security_and_controls", "Security & Controls", None),
            ("sub_module", "territory", "Territory Management", "security_and_controls"),
            # Security & Controls -> Position (`permissions/0048`, 2026-12-17).
            ("sub_module", "position", "Position", "security_and_controls"),
            ("sub_module", "geography", "Geography", "security_and_controls"),
        ]


class TestThePermissions:
    def test_are_the_owners_final_list_each_linked(self):
        linked = {
            p.code: (p.section.code, p.action_id)
            for p in Permission.objects.filter(
                app_id="admin", section__isnull=False
            ).select_related("section")
        }

        assert linked == FINAL

    def test_the_old_names_are_gone(self):
        old = [
            "admin.person.view",
            "admin.person.invite",
            "admin.person.update",
            "admin.person.remove",
            "admin.person.delete",
            "admin.person.set_status",
            "admin.person.resend_invitation",
            "admin.organization.view",
        ]

        assert not Permission.objects.filter(code__in=old).exists()

    def test_every_admin_panel_permission_is_on_the_tree(self):
        """
        Dealers and Territories were the last unlinked ones; they went with the
        Dealers screen (`permissions/0026`, 2026-11-25).
        """
        assert not Permission.objects.filter(app_id="admin", section__isnull=True).exists()


class TestWhoHoldsThem:
    def test_the_organisation_admin_holds_every_one(self):
        held = set(
            Role.objects.get(code="admin.org_admin").permissions.values_list("code", flat=True)
        )

        assert set(FINAL) <= held

    def test_a_dealer_admin_cannot_change_somebodys_app_role(self):
        """
        `edit_app` is NOT the dealer admin's: holding `admin.user.update` (fix
        a name) used to be enough to change somebody's role in an app.
        """
        assert not (
            Role.objects.get(code="dms.system_admin")
            .permissions.filter(code="admin.user.edit_app")
            .exists()
        )

    def test_a_dealer_admin_keeps_exactly_the_users_permissions_it_had(self):
        held = set(
            Role.objects.get(code="dms.system_admin")
            .permissions.filter(app_id="admin")
            .values_list("code", flat=True)
        )

        assert held == {
            "admin.user.view",
            "admin.user.create",
            "admin.user.update",
            "admin.user.delete",
            "admin.user.deactivate",
            "admin.user.resend_invitation",
        }
