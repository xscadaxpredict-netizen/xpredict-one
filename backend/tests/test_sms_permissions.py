"""
SMS'S OWN PERMISSIONS AND ITS TWO BUILT-IN ROLES (`permissions/0056`, the owner
2026-12-24: SMS works like DMS; `0058`, 2026-12-26: starting a visit).

WRITTEN OUT, not read from the migration: a test that read the list it checks
would pass for anything.
"""

from __future__ import annotations

import importlib

import pytest
from django.apps import apps as django_apps
from django.urls import get_resolver

from conftest import TEST_TENANT_ALIAS, joined
from core.billing.models import AppSubscription
from core.organizations.api.base import WRITE_METHODS, OrgScopedAPIView
from core.organizations.exceptions import OwnerRoleNotGivenError
from core.organizations.models import ActivationCode, Membership, MembershipAppAccess
from core.organizations.selectors import apps_open_to, invitable_roles
from core.organizations.services import grant_app_access, sign_up
from core.permissions import catalogue
from core.permissions.models import OWNER_ROLE_CODES, AppSection, Permission, Role
from tests.test_app_access import ORG_ROUTES

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

BASIC = ["view", "create", "update", "delete"]
#: Every section with permissions, in the order of the menu: its actions.
SECTIONS = {
    "dashboard": ["view"],
    "item": ["view", "create", "update", "deactivate"],
    "customer": ["view", "create", "update"],
    "asset": BASIC,
    "request": [*BASIC, "cancel"],
    "work_order": [*BASIC, "cancel"],
    "service_appointment": [*BASIC, "start", "cancel"],
    "service_report": ["view", "create", "update", "sign", "reopen"],
    "amc_plan": [*BASIC, "cancel"],
    "maintenance_schedule": [*BASIC, "cancel"],
    "user": ["view", "create", "update", "deactivate", "delete"],
    "role": BASIC,
    "amc_type": BASIC,
}
EVERY = {f"sms.{section}.{action}" for section, actions in SECTIONS.items() for action in actions}


def held(code: str) -> set[str]:
    return set(Role.objects.get(code=code).permissions.values_list("code", flat=True))


class TestWhatShips:
    def test_these_and_no_others(self):
        assert len(EVERY) == 56
        assert set(Permission.objects.filter(app_id="sms").values_list("code", flat=True)) == EVERY

    def test_the_tree_is_the_menu(self):
        def under(parent):
            rows = AppSection.objects.filter(app_id="sms", parent=parent).order_by("display_order")
            return [(row.name, under(row)) if parent is None else row.name for row in rows]

        assert under(None) == [
            ("Home", ["Dashboard"]),
            ("Items", ["Items"]),
            ("Customers", ["Customers"]),
            (
                "Services",
                [
                    "Assets",
                    "Requests",
                    "Work Orders",
                    "Service Appointments",
                    "Service Reports",
                    "AMC Plans",
                    "Scheduled Maintenance",
                ],
            ),
            ("Users & Roles", ["Users", "Roles"]),
            ("Masters", ["AMC Types"]),
        ]

    def test_each_hangs_off_its_section_with_its_action(self):
        for permission in Permission.objects.filter(app_id="sms").select_related("section"):
            _, section, action = permission.code.split(".")
            assert (permission.section.code, permission.section.app_id) == (section, "sms")
            assert permission.action_id == action

    def test_the_catalogue_people_read_says_the_same(self):
        rows = {
            (p.code, p.app_id, p.module, p.group, p.label)
            for p in Permission.objects.filter(app_id="sms")
        }
        assert rows == {tuple(row) for row in catalogue.PERMISSIONS if row[1] == "sms"}

    def test_dms_has_none_of_services_left(self):
        moved = [s for s in SECTIONS if s not in ("dashboard", "item", "customer", "amc_type")]
        moved = [s for s in moved if s not in ("user", "role")]
        assert not AppSection.objects.filter(app_id="dms", code__in=["services", *moved]).exists()
        for section in moved:
            assert not Permission.objects.filter(code__startswith=f"dms.{section}.").exists()


class TestTheTwoBuiltIns:
    @pytest.mark.parametrize("code", ["sms.owner", "sms.admin"])
    def test_each_holds_every_sms_permission(self, code):
        """A later migration adding an SMS permission must add it here too."""
        assert held(code) == EVERY

    def test_no_role_of_another_app_holds_one(self):
        for role in Role.objects.exclude(app_id="sms"):
            assert not held(role.code) & EVERY, role.code


@pytest.fixture
def org():
    ActivationCode.objects.create(code="CODE-SMS")
    return sign_up(
        activation_code="CODE-SMS",
        organization_name="Apex Water",
        email="owner@apex.test",
        password="correct horse battery staple",
    ).organization


class TestANewOrganisation:
    """Sign-up gives SMS with DMS (the owner, 2026-12-24): Services live there."""

    def test_has_sms_and_its_owner_holds_sms_owner(self, org):
        owner = Membership.objects.get(organization=org, is_owner=True)
        # Every app is on for a new organisation (2026-12-26); SMS with its own Owner role.
        assert {"dms", "sms"} <= apps_open_to(owner)
        grant = MembershipAppAccess.objects.get(membership=owner, app_id="sms")
        assert grant.roles.get().role.code == "sms.owner"
        assert grant.territories.get().territory.is_root

    def test_sms_owner_is_the_owners_alone(self, org):
        with pytest.raises(OwnerRoleNotGivenError):
            grant_app_access(
                membership=joined(org, "asha@apex.test"),
                app="sms",
                role=Role.objects.get(code="sms.owner"),
                territories=[],
            )
        owner = Membership.objects.get(organization=org, is_owner=True)
        offered = {role.code for role in invitable_roles(org, "sms", owner)}
        assert "sms.admin" in offered
        assert not offered & OWNER_ROLE_CODES


class TestAnOrganisationThatHadSmsAlready:
    """`organizations/0046`: its owner is given SMS Owner, as sign-up gives a new one's."""

    def run(self):
        module = importlib.import_module("core.organizations.migrations.0046_owners_hold_sms_owner")
        module.give(django_apps, None)

    def held(self, owner):
        return [
            (grant.roles.get().role.code, grant.territories.get().territory.is_root)
            for grant in MembershipAppAccess.objects.filter(membership=owner, app_id="sms")
        ]

    def test_its_owner_is_given_it_once(self, org):
        owner = Membership.objects.get(organization=org, is_owner=True)
        MembershipAppAccess.objects.filter(membership=owner, app_id="sms").delete()
        asha = joined(org, "asha@apex.test")

        self.run()
        self.run()

        assert self.held(owner) == [("sms.owner", True)]
        assert self.held(asha) == []

    def test_nobody_else_and_no_organisation_without_sms(self, org):
        owner = Membership.objects.get(organization=org, is_owner=True)
        MembershipAppAccess.objects.filter(membership=owner, app_id="sms").delete()
        AppSubscription.objects.filter(organization=org, app_id="sms").delete()
        asha = joined(org, "asha@apex.test")

        self.run()

        assert self.held(owner) == self.held(asha) == []


class TestStartingAVisitGetsItsOwn:
    """`permissions/0058`: whoever could start a visit by editing it still can."""

    START, UPDATE = "sms.service_appointment.start", "sms.service_appointment.update"

    def role(self, org, name, *actions):
        role = Role.objects.create(
            code=f"sms.{name}", name=name, app_id="sms", level="org", organization_id=org.id
        )
        for action in actions:
            code = f"sms.service_appointment.{action}"
            role.role_permissions.create(permission=Permission.objects.get(code=code))
        return role

    def test_every_role_that_edits_visits_is_given_it_and_no_other(self, org):
        module = importlib.import_module("core.permissions.migrations.0058_start_a_visit")
        module.backward(django_apps, None)
        assert not Permission.objects.filter(code=self.START).exists()
        self.role(org, "dispatcher", "view", "update")
        self.role(org, "reader", "view", "cancel")

        module.forward(django_apps, None)
        module.forward(django_apps, None)

        assert held("sms.dispatcher") >= {self.START, self.UPDATE}
        assert self.START not in held("sms.reader")
        assert held("sms.owner") == held("sms.admin") == EVERY


class TestEveryAddressAsks:
    """No SMS address is open to whoever merely holds SMS (C66: a slip would be silent)."""

    #: They ask in the handler: WHICH permission depends on what is sent.
    BY_CONTENT = frozenset({
        "SmsRequestStatusView",
        "SmsWorkOrderStatusView",
        "SmsAppointmentStatusView",
        "SmsAmcPlanStatusView",
        "SmsMaintenanceScheduleStatusView",
    })

    def views(self):
        return {
            view
            for route, view in ORG_ROUTES
            if "org_slug>/sms/" in route and issubclass(view, OrgScopedAPIView)
        }

    def test_the_walk_finds_them(self):
        assert get_resolver()
        # SMS's own 49, and the 13 of its Users & Roles (`app_settings_urls("sms")`).
        assert len(self.views()) == 62

    def test_each_names_a_permission_to_look(self):
        for view in self.views():
            asked = [*view.required_permissions, *view.required_any_permission]
            assert asked, view.__name__
            assert set(asked) <= EVERY, view.__name__

    def test_each_names_another_to_change(self):
        for view in self.views():
            for method in WRITE_METHODS:
                if not hasattr(view, method.lower()):
                    continue
                own = [*view.required_permissions, *view.method_permissions.get(method, [])]
                changes = [code for code in own if not code.endswith(".view")]
                assert changes or view.__name__ in self.BY_CONTENT, (view.__name__, method)
                assert set(own) <= EVERY, view.__name__
