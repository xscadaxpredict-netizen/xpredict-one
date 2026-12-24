# ruff: noqa: F811 -- the fixtures are imported from the Services tests
"""
SMS FOLLOWS THE PERSON'S OWN SMS GRANT (the owner, 2026-12-24).

Until then its records followed their DMS one: somebody holding SMS alone saw
nothing, and somebody holding both saw, in SMS, what was ticked for them in
DMS. Now the place, the ticks and the position are the SMS grant's. There is
still ONE territory tree and one place per person; ticks are per app.

Pinned: what a DMS grant no longer does in SMS; the two halves that must ship
together (territories and people); customers by territory alone; owners and
technicians out of SMS's people; and SMS switched on where DMS runs.
"""

from __future__ import annotations

import importlib
from types import SimpleNamespace

import pytest
from django.apps import apps as django_apps

from conftest import TEST_TENANT_ALIAS, add_dealer, run_app_at, subscribe
from core.accounts.models import User
from core.billing.models import AppSubscription
from core.organizations.models import (
    GrantStatus,
    Membership,
    MembershipAppAccess,
    MembershipStatus,
    Organization,
    Position,
    Territory,
    TerritoryApp,
)
from core.organizations.selectors import _APPS_WITH_A_PEOPLE_TEST, resolve_visible_people
from core.organizations.services import add_territory, grant_app_access
from core.permissions.models import AppCode, Permission, Role, RolePermission
from core.permissions.registry import is_unit_aware
from products.dms.sales.models import Customer, Enquiry, ItemType, ProductCatalog
from products.sms.site_services.models import Asset
from products.sms.site_services.tests.test_requests_api import (  # noqa: F401 -- `world`: a fixture
    _as,
    _raise,
    _role,
    _tenant_rows,
    world,
)
from shared.base_models import by_territory_only

# `exact_sight`: ticks only where a test ticks, as in the app itself.
pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
    pytest.mark.usefixtures("exact_sight"),
]

CUSTOMERS = ["sms.customer.view", "sms.customer.create", "sms.customer.update"]


def at(world, tail: str) -> str:
    return f"{world['base'].removesuffix('requests')}{tail}"


def dms_at(world, tail: str) -> str:
    return f"{world['base'].removesuffix('sms/requests')}dms/{tail}"


def may(world, role_name: str, *codes: str, app: str = "sms") -> None:
    role = Role.objects.get(name=role_name, app_id=app, organization_id__isnull=False)
    for code in codes:
        RolePermission.objects.get_or_create(
            role=role, permission=Permission.objects.get(code=code)
        )


@pytest.fixture
def org(world) -> Organization:
    return Organization.objects.get(slug="requests-api-org")


@pytest.fixture
def dealer_b(org) -> Territory:
    return Territory.objects.of(org).get(name="Dealer B")


def position(org, name="Engineer") -> Position:
    return Position.objects.get(organization_id=org.id, name=name)


def give(user, org, app, place, *, role=None, held="Engineer") -> MembershipAppAccess:
    """This person holds `app` at `place` (None: nowhere) in this position, as its Admin."""
    membership, _ = Membership.objects.get_or_create(
        user=user, organization=org, defaults={"status": MembershipStatus.ACTIVE}
    )
    if place is not None:
        run_app_at(app, place)
    return grant_app_access(
        membership=membership,
        app=app,
        role=role or Role.objects.get(code=f"{app}.admin"),
        territories=[place] if place is not None else [],
        position=position(org, held),
    )


def somebody(org, name: str) -> User:
    return User.objects.create_user(
        email=f"{name.lower()}@example.com", password="password123", first_name=name
    )


def asset(world, place, maker, name) -> Asset:
    def make():
        return Asset.all_territories.create(
            territory_id=place.id,
            created_by_user_id=maker.id,
            item=ProductCatalog.all_territories.get(name="RO Plant 1000 LPH"),
            customer=world["narang"],
            name=name,
        )

    return _tenant_rows(make)


def assets_seen(world, user) -> set[str]:
    answer = _as(user).get(at(world, "assets/"))
    assert answer.status_code == 200, answer.content
    return {row["name"] for row in answer.json()}


class TestTheirSmsPlaceAndTicks:
    def test_sms_alone_is_enough(self, world, org):
        ravi = somebody(org, "Ravi")
        give(ravi, org, "sms", world["a"], held="Service Manager")
        assert assets_seen(world, ravi) == {"Narang RO - Peenya"}

    def test_the_ticks_are_smss_not_dmss(self, world, org, dealer_b):
        """Dealer A ticked in DMS and Dealer B in SMS: SMS shows Dealer B."""
        rahul = somebody(org, "Rahul")
        root = Territory.objects.root_for(org)
        in_dms = give(rahul, org, "dms", root, held="Service Manager")
        in_sms = give(rahul, org, "sms", root, held="Service Manager")
        in_dms.view_territories.create(territory=world["a"])
        in_sms.view_territories.create(territory=dealer_b)
        asset(world, root, world["desk_a"], "Head office RO")
        asset(world, dealer_b, world["desk_b"], "Hosur RO")

        assert assets_seen(world, rahul) == {"Head office RO", "Hosur RO"}

    def test_their_dms_switched_off_changes_nothing_in_sms(self, world, org):
        ravi = somebody(org, "Ravi")
        give(ravi, org, "dms", world["a"], held="Service Manager")
        give(ravi, org, "sms", world["a"], held="Service Manager")
        MembershipAppAccess.objects.filter(membership__user=ravi, app_id="dms").update(
            status=GrantStatus.DISABLED
        )
        assert assets_seen(world, ravi) == {"Narang RO - Peenya"}

    def test_placed_nowhere_sees_nothing_and_files_nothing(self, world, org):
        ravi = somebody(org, "Ravi")
        give(ravi, org, "sms", None, held="Service Manager")
        assert assets_seen(world, ravi) == set()

        answer = _as(ravi).post(
            at(world, "customers/directory/"), {"name": "Blue Hotels"}, format="json"
        )

        assert (answer.status_code, answer.json()["code"]) == (409, "no_home")
        names = _tenant_rows(lambda: set(Customer.all_territories.values_list("name", flat=True)))
        assert names == {"Narang Plastics"}


class TestWhoseRecords:
    def test_whoever_is_below_them_in_sms(self, world):
        """The desk's asset: theirs and their manager's, not a peer's or another dealer's."""
        for role in ("Service desk", "Request viewer"):
            may(world, role, "sms.asset.view")
        assert assets_seen(world, world["desk_a"]) == {"Narang RO - Peenya"}
        assert assets_seen(world, world["boss_a"]) == {"Narang RO - Peenya"}
        assert assets_seen(world, world["peer_a"]) == set()
        assert assets_seen(world, world["desk_b"]) == set()

    def test_somebody_below_them_in_dms_only_is_not_below_them_in_sms(self, world, org):
        """
        Q160: a record whose people hold DMS and not SMS is the owner's to see,
        until they are given SMS -- which shows it again at once.
        """
        may(world, "Service desk", "sms.asset.view")
        asset(world, world["a"], world["rep_a"], "The rep's RO")
        assert "The rep's RO" not in assets_seen(world, world["boss_a"])

        give(world["rep_a"], org, "sms", world["a"])

        assert "The rep's RO" in assets_seen(world, world["boss_a"])

    def test_the_owner_sees_everything(self, world, org):
        owner = somebody(org, "Gajanan")
        Membership.objects.create(
            user=owner, organization=org, status=MembershipStatus.ACTIVE, is_owner=True
        )
        asset(world, world["a"], world["rep_a"], "The rep's RO")
        assert assets_seen(world, owner) == {"Narang RO - Peenya", "The rep's RO"}

    def test_an_app_with_a_people_test_uses_territories_too(self):
        """
        Either one alone fails open: without territories `resolve_allowed_territories()`
        filters nothing, without people `resolve_visible_people()` does.
        """
        assert {AppCode.DMS, AppCode.SMS} == _APPS_WITH_A_PEOPLE_TEST
        assert all(is_unit_aware(app) for app in _APPS_WITH_A_PEOPLE_TEST)

    def test_the_position_is_the_one_they_hold_in_sms(self, world, org):
        """Under somebody in DMS, over them in SMS: each app asks its own."""
        ravi = somebody(org, "Ravi")
        give(ravi, org, "dms", world["a"], held="Engineer")
        give(ravi, org, "sms", world["a"], held="Service Manager")
        ravis = Membership.objects.get(user=ravi)
        assert world["desk_a"].id in resolve_visible_people(ravis, "sms")
        assert resolve_visible_people(ravis, "dms") == {ravi.id}


class TestCustomersByTerritory:
    """In SMS everybody's, at the territories a person sees. In DMS their maker's, as before."""

    def seen(self, world, user, url):
        answer = _as(user).get(url)
        assert answer.status_code == 200, answer.content
        return {row["name"] for row in answer.json()}

    def test_a_colleagues_customer_is_seen_in_every_list(self, world):
        may(world, "Service desk", *CUSTOMERS)
        peer = world["peer_a"]
        for tail in ("customers/directory/", "customers/", "requests/choices/customer/"):
            assert self.seen(world, peer, at(world, tail)) == {"Narang Plastics"}, tail
        people = _as(peer).get(at(world, "contacts/picker/")).json()
        assert [row["name"] for row in people] == ["Priya"]

    def test_and_opened_edited_and_worked_for(self, world):
        may(world, "Service desk", *CUSTOMERS)
        peer = _as(world["peer_a"])
        one = at(world, f"customers/{world['narang'].id}/")
        assert peer.get(one).status_code == 200
        assert peer.patch(one, {"name": "Narang Polymers"}, format="json").status_code == 200
        raised = _raise(
            world, world["peer_a"], asset_ids=[], customer_id=str(world["narang"].id)
        )
        assert raised.status_code == 201, raised.json()

    def test_not_at_a_territory_they_do_not_see(self, world):
        may(world, "Service desk", *CUSTOMERS)
        there = world["desk_b"]
        assert self.seen(world, there, at(world, "customers/directory/")) == set()
        assert _as(there).get(at(world, f"customers/{world['narang'].id}/")).status_code == 404

    def test_the_rest_of_smss_records_are_still_somebodys(self, world):
        """Only customers: the colleague's request stays theirs."""
        made = _raise(world).json()
        assert _as(world["peer_a"]).get(f"{world['base']}/{made['id']}/").status_code == 404

    def test_dms_still_asks_whose_it_is(self, world, org):
        """The same person, the same customer, the other app."""
        may(world, "Service desk", *CUSTOMERS)
        give(
            world["peer_a"], org, "dms", world["a"], role=Role.objects.get(code="dms.admin")
        )
        in_sms = self.seen(world, world["peer_a"], at(world, "customers/directory/"))
        in_dms = self.seen(world, world["peer_a"], dms_at(world, "sales/customers/directory/"))
        assert in_sms == {"Narang Plastics"}
        assert in_dms == set()

    def test_nothing_is_left_behind_for_the_next_request(self, world):
        may(world, "Service desk", *CUSTOMERS)
        assert self.seen(world, world["peer_a"], at(world, "customers/")) == {"Narang Plastics"}
        assert by_territory_only.get() == frozenset()

    def test_the_counts_are_what_dms_would_show_them(self, world, org):
        """Enquiries are DMS's: none for somebody without it, theirs for somebody with."""
        may(world, "Service desk", *CUSTOMERS)

        def enquire():
            for number, maker in enumerate((world["desk_a"], world["rep_a"])):
                Enquiry.all_territories.create(
                    enquiry_no=f"ENQ/DLA/26-27/000{number + 1}",
                    territory_id=world["a"].id,
                    customer=world["narang"],
                    created_by_user_id=maker.id,
                )

        _tenant_rows(enquire)

        def counted(user) -> int:
            rows = _as(user).get(at(world, "customers/directory/")).json()
            one = _as(user).get(at(world, f"customers/{world['narang'].id}/")).json()
            assert one["enquiry_count"] == rows[0]["enquiry_count"]
            return rows[0]["enquiry_count"]

        assert counted(world["desk_a"]) == 0
        give(world["desk_a"], org, "dms", world["a"])
        assert counted(world["desk_a"]) == 1
        # Above the rep in DMS, whose enquiry it is; the desk is a peer there.
        give(world["boss_a"], org, "dms", world["a"], held="Service Manager")
        assert counted(world["boss_a"]) == 2


class TestTheOwnerOfARecord:
    def test_an_owner_from_the_other_app_is_kept_when_nobody_changed_it(self, world):
        """
        The form sends the owner it shows. The rep holds DMS alone, so could not
        be CHOSEN here -- but the desk is only correcting a phone number.
        """
        may(world, "Service desk", *CUSTOMERS)
        rep = world["rep_a"]
        _tenant_rows(
            lambda: Customer.all_territories.filter(pk=world["narang"].pk).update(
                owner_user_id=rep.id
            )
        )
        one = at(world, f"customers/{world['narang'].id}/")
        body = {"mobile": "9000000001", "owner_user_id": str(rep.id)}

        saved = _as(world["desk_a"]).patch(one, body, format="json")

        assert saved.status_code == 200, saved.json()
        assert (saved.json()["mobile"], saved.json()["owner"]["id"]) == ("9000000001", str(rep.id))

    def test_but_somebody_outside_sms_is_not_newly_chosen(self, world):
        may(world, "Service desk", *CUSTOMERS)
        one = at(world, f"customers/{world['narang'].id}/")
        body = {"mobile": "9000000001", "owner_user_id": str(world["rep_a"].id)}
        refused = _as(world["desk_a"]).patch(one, body, format="json")
        assert refused.status_code == 422
        assert [e["field"] for e in refused.json()["errors"]] == ["owner_user_id"]

    @pytest.mark.parametrize("app", ["dms/sales", "accounts"])
    def test_the_same_the_other_way_round(self, world, org, app):
        """Owned by the desk, who holds SMS alone; edited in DMS, and in Accounts."""
        subscribe(org, "accounts")
        boss = somebody(org, "Sunita")
        Membership.objects.create(
            user=boss, organization=org, status=MembershipStatus.ACTIVE, is_owner=True
        )
        one = f"/api/v1/orgs/{org.slug}/{app}/customers/{world['narang'].id}/"
        body = {"mobile": "9000000002", "owner_user_id": str(world["desk_a"].id)}
        _tenant_rows(
            lambda: Customer.all_territories.filter(pk=world["narang"].pk).update(
                owner_user_id=world["desk_a"].id
            )
        )
        assert _as(boss).patch(one, body, format="json").status_code == 200

    def test_the_choices_are_smss_people(self, world, org):
        may(world, "Service desk", *CUSTOMERS)
        ids = {
            row["id"]
            for row in _as(world["desk_a"]).get(at(world, "owner-choices/")).json()
        }
        assert str(world["peer_a"].id) in ids
        assert str(world["rep_a"].id) not in ids


class TestWhereSmsRuns:
    def test_a_picker_for_a_record_where_sms_does_not_run_is_not_found(self, world, org):
        dms_only = add_dealer(organization=org, name="Dealer C", code="DLC")
        run_app_at("dms", dms_only)
        may(world, "Service desk", "sms.work_order.view")
        url = at(world, "work-orders/choices/item/")
        assert _as(world["desk_a"]).get(f"{url}?territory={world['a'].id}").status_code == 200
        assert _as(world["desk_a"]).get(f"{url}?territory={dms_only.id}").status_code == 404

    def test_the_owner_files_an_item_where_sms_runs_only(self, world, org):
        owner = somebody(org, "Gajanan")
        Membership.objects.create(
            user=owner, organization=org, status=MembershipStatus.ACTIVE, is_owner=True
        )
        dms_only = add_dealer(organization=org, name="Dealer C", code="DLC")
        run_app_at("dms", dms_only)

        def new(place, name):
            return _as(owner).post(
                at(world, "items/"),
                {
                    "name": name,
                    "item_type": ItemType.SERVICE,
                    "is_sellable": "true",
                    "base_price": "500",
                    "territory": str(place.id),
                },
            )

        assert new(world["a"], "Annual check").status_code == 201
        assert new(dms_only, "Other check").status_code == 404

    def test_somebody_with_no_sms_territory_is_told_which_app(self, world, org):
        ravi = somebody(org, "Ravi")
        give(ravi, org, "sms", None)
        answer = _as(ravi).post(
            at(world, "items/"),
            {"name": "X", "item_type": ItemType.SERVICE, "is_sellable": "true", "base_price": "5"},
        )
        assert answer.status_code == 409
        assert answer.json()["detail"] == (
            "You have no territory in SMS yet, so there is nowhere to file an item."
        )


class TestSwitchedOnWhereDmsRuns:
    """`organizations/0047`."""

    @staticmethod
    def run():
        migration = importlib.import_module(
            "core.organizations.migrations.0047_sms_where_dms_runs"
        )
        migration.switch_on(django_apps, SimpleNamespace())

    @staticmethod
    def running(app, org) -> set[str]:
        return set(
            TerritoryApp.objects.filter(app_id=app, territory__organization=org).values_list(
                "territory__name", flat=True
            )
        )

    def test_at_every_territory_with_dms_and_no_other(self, world, org):
        branch = add_territory(
            organization=org, kind="branch", name="Branch A", parent_id=world["a"].id, code="BRA"
        )
        run_app_at("dms", branch)
        elsewhere = add_dealer(organization=org, name="Dealer C", code="DLC")
        TerritoryApp.objects.filter(territory=elsewhere).delete()
        TerritoryApp.objects.filter(app_id="sms").delete()

        self.run()
        self.run()  # safe to repeat

        assert self.running("sms", org) == self.running("dms", org)
        assert "Branch A" in self.running("sms", org)
        assert "Dealer C" not in self.running("sms", org)

    def test_not_for_an_organisation_without_sms(self, world, org):
        TerritoryApp.objects.filter(app_id="sms").delete()
        AppSubscription.objects.filter(organization=org, app_id="sms").delete()
        self.run()
        assert self.running("sms", org) == set()
