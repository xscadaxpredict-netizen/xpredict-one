"""
DATA SHARING DOWN, PIECE 2a (who-sees-what step 2, the owner 2026-12-09/11):
the table, the one service that changes it (`set_sharing()`) and the one
reader (`shared_down_to()`). Nothing here changes who sees a RECORD -- 2b does.

The tree every test builds (DMS's, one organisation):

    Apex (the root)
    ├── North (region)
    │   └── Delhi Motors (dealer)
    │       └── Delhi East (branch)
    └── South (region)
        └── Chennai Motors (dealer)

A territory shares a sub-module with the people placed BELOW it -- its whole
subtree -- never sideways (that is step 3's sharing rules), never upwards.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from django.db import IntegrityError, transaction

from conftest import TEST_TENANT_ALIAS, add_dealer, code_for
from core.accounts.models import User
from core.organizations.exceptions import SharingLevelUnknownError, SharingSectionUnknownError
from core.organizations.models import (
    ActivationCode,
    GrantStatus,
    Membership,
    MembershipAppAccess,
    SharingLevel,
    Territory,
    TerritoryKind,
    TerritorySharing,
)
from core.organizations.selectors import GRANTS_PREFETCH, shared_down_to, sharing_of
from core.organizations.services import (
    add_position,
    add_territory,
    close_territory,
    grant_app_access,
    reopen_territory,
    set_sharing,
    sign_up,
)
from core.permissions.models import AppCode, AppSection, Role
from shared.exceptions import NotFoundError

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

READ, READ_WRITE, READ_WRITE_DELETE = (
    SharingLevel.READ,
    SharingLevel.READ_WRITE,
    SharingLevel.READ_WRITE_DELETE,
)


def found(code="CODE-SHARE", name="Apex Motors", email="owner@apex.test"):
    ActivationCode.objects.create(code=code)
    return sign_up(
        activation_code=code,
        organization_name=name,
        email=email,
        password="correct horse battery staple",
    )


def region(org, name, parent=None):
    return add_territory(
        organization=org,
        kind=TerritoryKind.REGION,
        name=name,
        code=code_for(name),
        parent_id=parent.pk if parent else None,
    )


def world(code="CODE-SHARE", domain="apex.test"):
    org = found(code=code, name=f"Apex {domain}", email=f"owner@{domain}").organization
    north = region(org, "North")
    delhi = add_dealer(organization=org, name="Delhi Motors", parent_id=north.pk)
    delhi_east = add_territory(
        organization=org,
        kind=TerritoryKind.BRANCH,
        name="Delhi East",
        code=code_for("Delhi East"),
        parent_id=delhi.pk,
    )
    south = region(org, "South")
    chennai = add_dealer(organization=org, name="Chennai Motors", parent_id=south.pk)
    return SimpleNamespace(
        org=org,
        root=Territory.objects.root_for(org, AppCode.DMS),
        north=north,
        delhi=delhi,
        delhi_east=delhi_east,
        south=south,
        chennai=chennai,
        position=add_position(organization=org, name="Rep"),
        domain=domain,
    )


def person(w, name, *places) -> Membership:
    user = User.objects.create_user(email=f"{name}@{w.domain}", password="x" * 20)
    membership = Membership.objects.create(user=user, organization=w.org)
    grant_app_access(
        membership=membership,
        app=AppCode.DMS,
        role=Role.objects.get(code="dms.manager"),
        territories=list(places),
        position=w.position,
    )
    return fresh(membership)


def fresh(membership) -> Membership:
    return Membership.objects.prefetch_related(*GRANTS_PREFETCH).get(pk=membership.pk)


def share(w, territory, section, level):
    return set_sharing(
        organization=w.org, territory_id=territory.pk, section_code=section, level=level
    )


class TestSetSharing:
    def test_a_level_is_set_and_changed_on_one_row(self):
        w = world()
        share(w, w.north, "enquiry", READ)
        share(w, w.north, "enquiry", READ_WRITE)
        assert TerritorySharing.objects.filter(territory=w.north).count() == 1
        assert sharing_of(w.north) == {"enquiry": READ_WRITE}

    def test_who_changed_it_is_kept(self):
        w = world()
        owner = Membership.objects.get(organization=w.org, is_owner=True)
        row = set_sharing(
            organization=w.org,
            territory_id=w.north.pk,
            section_code="work_order",
            level=READ_WRITE_DELETE,
            actor_user_id=owner.user_id,
        )
        assert row.created_by_user_id == owner.user_id
        assert row.updated_by_user_id == owner.user_id

    @pytest.mark.parametrize("private", [None, "", "private"])
    def test_private_is_no_row(self, private):
        w = world()
        share(w, w.north, "enquiry", READ)
        assert share(w, w.north, "enquiry", private) is None
        assert not TerritorySharing.objects.filter(territory=w.north).exists()
        assert sharing_of(w.north) == {}

    def test_the_organisation_itself_may_share(self):
        w = world()
        share(w, w.root, "customer", READ)
        assert sharing_of(w.root) == {"customer": READ}

    @pytest.mark.parametrize("section", ["item", "bank_account", "user", "no_such_thing"])
    def test_a_sub_module_not_on_the_list_is_refused(self, section):
        w = world()
        with pytest.raises(SharingSectionUnknownError):
            share(w, w.north, section, READ)
        assert not TerritorySharing.objects.exists()

    def test_an_unknown_level_is_refused(self):
        w = world()
        with pytest.raises(SharingLevelUnknownError):
            share(w, w.north, "enquiry", "everything")

    def test_a_territory_of_another_apps_tree_is_refused(self):
        w = world()
        admin_root = Territory.objects.root_for(w.org, AppCode.ADMIN)
        with pytest.raises(SharingSectionUnknownError):
            share(w, admin_root, "enquiry", READ)
        assert not TerritorySharing.objects.exists()

    def test_another_organisations_territory_is_not_found(self):
        w = world()
        other = world(code="CODE-OTHER", domain="other.test")
        with pytest.raises(NotFoundError):
            set_sharing(
                organization=w.org,
                territory_id=other.north.pk,
                section_code="enquiry",
                level=READ,
            )
        assert not TerritorySharing.objects.exists()

    def test_the_database_holds_one_row_per_territory_and_sub_module(self):
        w = world()
        share(w, w.north, "enquiry", READ)
        section = AppSection.objects.get(app_id=AppCode.DMS, code="enquiry")
        with pytest.raises(IntegrityError), transaction.atomic():
            TerritorySharing.objects.create(territory=w.north, section=section, level=READ)

    def test_deleting_a_territory_deletes_its_rows(self):
        w = world()
        share(w, w.delhi_east, "enquiry", READ)
        Territory.objects.filter(pk=w.delhi_east.pk).delete()
        assert not TerritorySharing.objects.exists()

    def test_every_sub_module_on_the_list_is_in_the_section_tree(self):
        w = world()
        for section in (
            "customer",
            "enquiry",
            "quotation",
            "order",
            "techno_commercial",
            "purchase_order",
            "asset",
            "request",
            "work_order",
            "service_appointment",
            "amc_plan",
            "maintenance_schedule",
            "service_report",
        ):
            share(w, w.north, section, READ)
        assert len(sharing_of(w.north)) == 13


class TestSharedDownTo:
    def test_territories_above_share_down_and_a_sibling_does_not(self):
        w = world()
        share(w, w.north, "enquiry", READ)
        share(w, w.root, "quotation", READ_WRITE)
        share(w, w.south, "enquiry", READ_WRITE_DELETE)  # Delhi's region's sibling
        ravi = person(w, "ravi", w.delhi)
        assert shared_down_to(ravi, AppCode.DMS) == {
            "enquiry": {w.north.pk: READ},
            "quotation": {w.root.pk: READ_WRITE},
        }

    def test_below_reaches_the_whole_subtree(self):
        w = world()
        share(w, w.north, "enquiry", READ)
        share(w, w.delhi, "work_order", READ_WRITE)
        at_branch = person(w, "asha", w.delhi_east)
        assert shared_down_to(at_branch, AppCode.DMS) == {
            "enquiry": {w.north.pk: READ},
            "work_order": {w.delhi.pk: READ_WRITE},
        }

    def test_nothing_comes_up_from_below(self):
        w = world()
        share(w, w.delhi_east, "enquiry", READ)
        ravi = person(w, "ravi", w.delhi)
        assert shared_down_to(ravi, AppCode.DMS) == {}

    def test_a_territory_inside_their_own_area_is_left_out(self):
        # Placed at North and at Delhi East: Delhi is above Delhi East but
        # inside North's area -- its records are already theirs.
        w = world()
        share(w, w.delhi, "enquiry", READ)
        share(w, w.root, "enquiry", READ)
        meera = person(w, "meera", w.north, w.delhi_east)
        assert shared_down_to(meera, AppCode.DMS) == {"enquiry": {w.root.pk: READ}}

    def test_a_closed_territory_shares_nothing_until_reopened(self):
        w = world()
        share(w, w.north, "enquiry", READ)
        ravi = person(w, "ravi", w.delhi)
        close_territory(territory=w.north)
        assert shared_down_to(fresh(ravi), AppCode.DMS) == {}
        assert sharing_of(w.north) == {"enquiry": READ}  # kept
        reopen_territory(territory=Territory.objects.get(pk=w.north.pk))
        assert shared_down_to(fresh(ravi), AppCode.DMS) == {"enquiry": {w.north.pk: READ}}

    def test_the_owner_and_somebody_at_the_root_get_nothing_extra(self):
        w = world()
        share(w, w.root, "enquiry", READ)
        owner = fresh(Membership.objects.get(organization=w.org, is_owner=True))
        at_root = person(w, "fleet", w.root)
        assert shared_down_to(owner, AppCode.DMS) == {}
        assert shared_down_to(at_root, AppCode.DMS) == {}

    def test_no_grant_or_a_disabled_grant_gets_nothing(self):
        w = world()
        share(w, w.north, "enquiry", READ)
        ravi = person(w, "ravi", w.delhi)
        MembershipAppAccess.objects.filter(membership=ravi).update(status=GrantStatus.DISABLED)
        assert shared_down_to(fresh(ravi), AppCode.DMS) == {}
        MembershipAppAccess.objects.filter(membership=ravi).delete()
        assert shared_down_to(fresh(ravi), AppCode.DMS) == {}

    def test_another_organisations_sharing_never_counts(self):
        # Pins the organisation filter. Two organisations' paths never share a
        # prefix today, so no revert makes this fail (as `with_subtrees()`).
        w = world()
        other = world(code="CODE-OTHER", domain="other.test")
        share(other, other.root, "enquiry", READ_WRITE_DELETE)
        share(other, other.north, "enquiry", READ_WRITE_DELETE)
        ravi = person(w, "ravi", w.delhi)
        assert shared_down_to(ravi, AppCode.DMS) == {}
