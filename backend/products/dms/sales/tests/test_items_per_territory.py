"""
R3 (the owner, 2026-12-18; 02 "R3 SHAPE"): ITEMS BELONG TO A TERRITORY.

- Who sees which: the owner every item; at the organisation, the organisation's
  own (shared or not); at a territory, its own and the organisation's SHARED
  ones; placed nowhere, the shared ones only. Ticks never widen items.
- The owner's New Item may be filed at any territory; anybody else's goes where
  they work. Only an organisation item is shared.
- Names: unique per territory; never a shared organisation item's name; an
  organisation item is not shared under a name a territory uses.
- A line takes only an item that fits its record's territory; lines already on
  the record keep theirs; an item the person cannot see is "not found".
- Pickers narrow to a record's territory with `?territory=`.
- `dms_sales/0052` starts every existing organisation item shared.
"""

from __future__ import annotations

import importlib
import uuid
from types import SimpleNamespace

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, add_dealer
from core.accounts.models import User
from core.billing.models import AppSubscription, SubscriptionStatus
from core.organizations.models import (
    Membership,
    MembershipStatus,
    Organization,
    OrganizationStatus,
    Territory,
)
from core.organizations.services import grant_app_access
from core.permissions.models import AppCode, Role
from products.shared.exceptions import ItemNotForThisTerritoryError
from products.shared.models import ProductCatalog
from products.shared.services import items as item_services
from shared.base_models import ItemPlace, item_scope, people_scope, territory_scope
from shared.exceptions import NotFoundError
from tests.old_places import apps_before_the_move

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


def _person(org, email, place):
    user = User.objects.create_user(email=email, password="password123")
    membership = Membership.objects.create(
        user=user, organization=org, status=MembershipStatus.ACTIVE
    )
    grant_app_access(
        membership=membership,
        app=AppCode.DMS,
        role=Role.objects.get(code="dms.admin"),
        territories=[place] if place else [],
    )
    return user


@pytest.fixture
def world():
    org = Organization.objects.create(
        name="Items Org",
        slug="items-org",
        db_name=TEST_TENANT_ALIAS,
        db_host="127.0.0.1",
        db_port=3306,
        status=OrganizationStatus.ACTIVE,
    )
    AppSubscription.objects.create(
        organization=org, app_id=AppCode.DMS, status=SubscriptionStatus.ACTIVE
    )
    owner = User.objects.create_user(email="owner@items.test", password="password123")
    Membership.objects.create(
        user=owner, organization=org, status=MembershipStatus.ACTIVE, is_owner=True
    )
    root = Territory.objects.root_for(org)
    dealer_a = add_dealer(organization=org, name="Dealer A")
    dealer_b = add_dealer(organization=org, name="Dealer B")
    return {
        "org": org,
        "owner": owner,
        "root": root,
        "a": dealer_a,
        "b": dealer_b,
        "olga": _person(org, "olga@items.test", root),
        "asha": _person(org, "asha@items.test", dealer_a),
        "bala": _person(org, "bala@items.test", dealer_b),
        "neel": _person(org, "neel@items.test", None),
        "base": f"/api/v1/orgs/{org.slug}/dms/sales",
    }


def _as(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _item(territory=None, name="Pump", shared=False, **extra):
    """An item filed directly (as a script would), in the test tenant."""
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        with territory_scope(None), people_scope(None), item_scope(None):
            return item_services.create_item(
                territory_id=territory.pk if territory else None,
                actor_user_id=uuid.uuid4(),
                name=name,
                base_price=1,
                shared=shared,
                **extra,
            )
    finally:
        current_tenant_db.reset(token)


def _stored(pk) -> ProductCatalog:
    """The item as stored, read in the test tenant."""
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        return ProductCatalog.all_territories.get(pk=pk)
    finally:
        current_tenant_db.reset(token)


def _names(client, url):
    resp = client.get(url)
    assert resp.status_code == status.HTTP_200_OK, resp.content
    return {row["name"] for row in resp.json()}


@pytest.fixture
def catalogue(world):
    return {
        "shared": _item(name="Shared membrane", shared=True),
        "own": _item(name="Head office toner"),
        "a": _item(world["a"], name="A visit"),
        "b": _item(world["b"], name="B visit"),
    }


class TestWhoSeesWhich:
    def test_the_owner_sees_every_item(self, world, catalogue):
        assert _names(_as(world["owner"]), f"{world['base']}/items/") == {
            "Shared membrane", "Head office toner", "A visit", "B visit",
        }

    def test_a_territory_sees_its_own_and_the_shared_ones(self, world, catalogue):
        assert _names(_as(world["asha"]), f"{world['base']}/items/") == {
            "Shared membrane", "A visit",
        }

    def test_the_organisation_sees_only_its_own(self, world, catalogue):
        assert _names(_as(world["olga"]), f"{world['base']}/items/") == {
            "Shared membrane", "Head office toner",
        }

    def test_placed_nowhere_sees_only_the_shared(self, world, catalogue):
        assert _names(_as(world["neel"]), f"{world['base']}/items/") == {"Shared membrane"}

    def test_a_shared_item_is_read_only_from_a_territory(self, world, catalogue):
        resp = _as(world["asha"]).patch(
            f"{world['base']}/items/{catalogue['shared'].pk}/", {"base_price": "2"}, format="json"
        )
        assert resp.status_code == status.HTTP_403_FORBIDDEN

        row = _as(world["asha"]).get(f"{world['base']}/items/{catalogue['shared'].pk}/").json()
        assert row["editable"] is False
        assert _as(world["asha"]).get(f"{world['base']}/items/{catalogue['a'].pk}/").json()[
            "editable"
        ] is True

    def test_a_neighbours_item_does_not_exist(self, world, catalogue):
        resp = _as(world["asha"]).get(f"{world['base']}/items/{catalogue['b'].pk}/")
        assert resp.status_code == status.HTTP_404_NOT_FOUND


class TestWhereANewItemGoes:
    def _new(self, user, world, **extra):
        body = {"name": "Filter", "base_price": "10", **extra}
        return _as(user).post(f"{world['base']}/items/", body, format="json")

    def test_the_owner_may_file_it_at_a_territory(self, world):
        resp = self._new(world["owner"], world, territory=str(world["a"].pk))
        assert resp.status_code == status.HTTP_201_CREATED, resp.content
        filed = _stored(resp.json()["id"])
        assert filed.territory_id == world["a"].pk

    def test_the_owner_naming_the_root_files_it_at_the_organisation(self, world):
        resp = self._new(world["owner"], world, territory=str(world["root"].pk), shared=True)
        item = _stored(resp.json()["id"])
        assert (item.territory_id, item.shared) == (None, True)

    def test_anybody_elses_goes_where_they_work(self, world):
        resp = self._new(world["asha"], world)
        filed = _stored(resp.json()["id"])
        assert filed.territory_id == world["a"].pk

    def test_naming_another_territory_is_not_found(self, world):
        resp = self._new(world["asha"], world, territory=str(world["b"].pk))
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_only_an_organisation_item_is_shared(self, world):
        resp = self._new(world["asha"], world, shared=True)
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_another_organisations_territory_is_not_found(self, world):
        resp = self._new(world["owner"], world, territory=str(uuid.uuid4()))
        assert resp.status_code == status.HTTP_404_NOT_FOUND


class TestNames:
    def _new(self, user, world, name, **extra):
        return _as(user).post(
            f"{world['base']}/items/", {"name": name, "base_price": "1", **extra}, format="json"
        )

    def test_unique_within_a_territory_not_across(self, world):
        assert self._new(world["asha"], world, "Visit").status_code == 201
        assert self._new(world["bala"], world, "Visit").status_code == 201
        again = self._new(world["asha"], world, "visit")
        assert again.status_code == status.HTTP_409_CONFLICT
        assert again.json()["code"] == "item_name_taken"

    def test_a_territory_never_takes_a_shared_items_name(self, world):
        _item(name="Membrane", shared=True)
        resp = self._new(world["asha"], world, "Membrane")
        assert resp.status_code == status.HTTP_409_CONFLICT
        assert "use that one" in resp.json()["detail"]

    def test_but_may_take_an_unshared_organisation_items_name(self, world):
        _item(name="Toner")
        assert self._new(world["asha"], world, "Toner").status_code == 201

    def test_never_shared_under_a_name_a_territory_uses(self, world):
        _item(world["a"], name="Visit")
        toner = _item(name="Visit")
        resp = _as(world["owner"]).patch(
            f"{world['base']}/items/{toner.pk}/", {"shared": True}, format="json"
        )
        assert resp.status_code == status.HTTP_409_CONFLICT


class TestLinesFitTheirRecord:
    """`assert_lines_fit()`, the check every record with lines runs on save."""

    def _check(self, world, place, product_ids, record_territory, kept=()):
        token = current_tenant_db.set(TEST_TENANT_ALIAS)
        try:
            with territory_scope(None), item_scope(place):
                item_services.assert_lines_fit(product_ids, record_territory, kept=kept)
        finally:
            current_tenant_db.reset(token)

    def test_a_record_at_a_territory_takes_its_own_and_shared_items(self, world, catalogue):
        owner_place = ItemPlace(world["root"].pk, world["root"].pk, sees_everything=True)
        self._check(
            world, owner_place, [catalogue["a"].pk, catalogue["shared"].pk], world["a"].pk
        )

    def test_never_another_territorys_item_even_from_the_owner(self, world, catalogue):
        owner_place = ItemPlace(world["root"].pk, world["root"].pk, sees_everything=True)
        with pytest.raises(ItemNotForThisTerritoryError, match="B visit"):
            self._check(world, owner_place, [catalogue["b"].pk], world["a"].pk)

    def test_the_organisations_unshared_item_only_on_its_records(self, world, catalogue):
        owner_place = ItemPlace(world["root"].pk, world["root"].pk, sees_everything=True)
        self._check(world, owner_place, [catalogue["own"].pk], world["root"].pk)
        with pytest.raises(ItemNotForThisTerritoryError):
            self._check(world, owner_place, [catalogue["own"].pk], world["a"].pk)

    def test_a_line_already_on_the_record_keeps_its_item(self, world, catalogue):
        asha = ItemPlace(world["a"].pk, world["root"].pk)
        self._check(
            world, asha, [catalogue["own"].pk], world["a"].pk, kept=[catalogue["own"].pk]
        )

    def test_an_item_they_cannot_see_is_not_found_never_named(self, world, catalogue):
        asha = ItemPlace(world["a"].pk, world["root"].pk)
        with pytest.raises(NotFoundError):
            self._check(world, asha, [catalogue["b"].pk], world["a"].pk)


class TestPickers:
    def test_the_quote_picker_narrows_to_a_records_territory(self, world, catalogue):
        client = _as(world["owner"])
        base = f"{world['base']}/products/"
        assert _names(client, base) == {
            "Shared membrane", "Head office toner", "A visit", "B visit",
        }
        assert _names(client, f"{base}?territory={world['a'].pk}") == {
            "Shared membrane", "A visit",
        }
        assert _names(client, f"{base}?territory={world['root'].pk}") == {
            "Shared membrane", "Head office toner",
        }

    def test_an_unknown_territory_is_not_found(self, world, catalogue):
        resp = _as(world["owner"]).get(f"{world['base']}/products/?territory={uuid.uuid4()}")
        assert resp.status_code == status.HTTP_404_NOT_FOUND


class TestTheSwitchOver:
    def test_existing_organisation_items_start_shared(self, world):
        org_item = _item(name="Old org item")
        dealer_item = _item(world["a"], name="Old dealer item")
        migration = importlib.import_module("products.dms.sales.migrations.0052_item_shared")

        editor = SimpleNamespace(connection=SimpleNamespace(alias=TEST_TENANT_ALIAS))

        token = current_tenant_db.set(TEST_TENANT_ALIAS)
        try:
            # The live model's manager needs a scope; a migration's historical one does not.
            with territory_scope(None), item_scope(None):
                migration.share_the_organisations_items(apps_before_the_move, editor)
                migration.share_the_organisations_items(apps_before_the_move, editor)  # idempotent
        finally:
            current_tenant_db.reset(token)

        assert _stored(org_item.pk).shared
        assert not _stored(dealer_item.pk).shared
