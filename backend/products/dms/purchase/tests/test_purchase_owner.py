"""
A PURCHASE ORDER IS SOMEBODY'S (the owner, 2026-12-11; who-sees-what step 2,
piece 2b-2b). Like the other main records: an OWNER (the maker unless the form
names somebody, changed by editing, somebody who can see the order's
territory), and the PEOPLE TEST -- seen by its owner and its maker and by those
above either on DMS's chart; peers only when their position shares. Before, the
whole territory saw every purchase order.

The chart: Manager > Rep (Ravi, Sunil -- peers, not sharing).
"""

from __future__ import annotations

import importlib
import uuid
from types import SimpleNamespace

import pytest
from rest_framework.test import APIClient

from conftest import TEST_GSTIN, TEST_TENANT_ALIAS
from core.accounts.models import User
from core.organizations.models import Membership, TerritoryKind
from core.organizations.services import add_position, add_territory, grant_app_access
from core.permissions.models import AppCode, Permission, Role, RolePermission
from products.dms.purchase.tests.test_purchase_permissions import (  # noqa: F401 -- fixtures
    org,
    pune,
)
from products.shared.models import PurchaseOrder
from products.shared.services import purchase_orders as po_services
from products.shared.services import vendors as vendor_services
from shared.base_models import people_scope, territory_scope
from tests.old_places import apps_before_the_move

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

EVERYTHING = (
    "dms.purchase_order.view",
    "dms.purchase_order.create",
    "dms.purchase_order.update",
)


def _person(org, place, position, name):  # noqa: F811
    role = Role.objects.create(
        app_id=AppCode.DMS,
        code=f"dms.test_{uuid.uuid4().hex[:8]}",
        name="Test",
        level="unit",
        summary="Test",
    )
    for code in EVERYTHING:
        RolePermission.objects.create(role=role, permission=Permission.objects.get(code=code))
    user = User.objects.create_user(email=f"{name}@apex.test", password="x" * 20)
    membership = Membership.objects.create(user=user, organization=org)
    grant_app_access(
        membership=membership, app=AppCode.DMS, role=role, territories=[place], position=position
    )
    client = APIClient()
    client.force_authenticate(user=user)
    client.user_id = user.id
    return client


@pytest.fixture
def w(org, pune):  # noqa: F811
    manager = add_position(organization=org, name="Manager")
    rep = add_position(organization=org, name="Rep", reports_to_id=manager.pk)
    return SimpleNamespace(
        org=org,
        pune=pune,
        meera=_person(org, pune, manager, "meera"),
        ravi=_person(org, pune, rep, "ravi"),
        sunil=_person(org, pune, rep, "sunil"),
        base=f"/api/v1/orgs/{org.slug}/dms/purchase",
    )


def made_by(w, client, **extra) -> PurchaseOrder:
    with territory_scope(None), people_scope(None):
        vendor = vendor_services.create_vendor(
            territory_id=w.pune.pk,
            actor_user_id=client.user_id,
            data={"name": f"V {uuid.uuid4().hex[:6]}"},
        )
        return po_services.create_purchase_order(
            territory_id=w.pune.pk,
            actor_user_id=client.user_id,
            data={
                "vendor_id": vendor.id,
                "items": [{"item_name": "Pump", "quantity": 1, "rate": "100.00"}],
                **extra,
            },
        )


def seen(w, client) -> set[str]:
    response = client.get(f"{w.base}/purchase-orders/")
    assert response.status_code == 200, response.content
    return {row["id"] for row in response.json()}


class TestWhoSeesIt:
    def test_its_maker_and_those_above_not_a_peer(self, w):
        ravis = made_by(w, w.ravi)
        assert str(ravis.pk) in seen(w, w.ravi)
        assert str(ravis.pk) in seen(w, w.meera)
        assert str(ravis.pk) not in seen(w, w.sunil)

    def test_a_peers_order_is_not_found(self, w):
        ravis = made_by(w, w.ravi)
        assert w.sunil.get(f"{w.base}/purchase-orders/{ravis.pk}/").status_code == 404

    def test_its_owner_sees_it_though_somebody_else_made_it(self, w):
        ravis = made_by(w, w.ravi)
        PurchaseOrder.all_territories.filter(pk=ravis.pk).update(owner_user_id=w.sunil.user_id)
        assert str(ravis.pk) in seen(w, w.sunil)


class TestItsOwner:
    def test_the_maker_unless_named(self, w):
        response = w.ravi.post(
            f"{w.base}/purchase-orders/",
            {"items": [{"item_name": "Pump", "quantity": 1, "rate": "100.00"}]},
            format="json",
        )
        assert response.status_code == 201, response.content
        assert response.json()["owner"]["id"] == str(w.ravi.user_id)

    def test_a_named_owner_must_see_the_territory(self, w):
        stranger = User.objects.create_user(email="stranger@apex.test", password="x" * 20)
        response = w.ravi.post(
            f"{w.base}/purchase-orders/",
            {
                "items": [{"item_name": "Pump", "quantity": 1, "rate": "100.00"}],
                "owner_user_id": str(stranger.id),
            },
            format="json",
        )
        assert response.status_code == 422, response.content

    def test_changed_by_editing_and_the_reply_is_not_lost(self, w):
        ravis = made_by(w, w.ravi)
        # Meera hands Ravi's order to Sunil: she sits above Sunil, but the reply
        # is read past the people test anyway.
        response = w.meera.patch(
            f"{w.base}/purchase-orders/{ravis.pk}/",
            {"owner_user_id": str(w.sunil.user_id)},
            format="json",
        )
        assert response.status_code == 200, response.content
        assert response.json()["owner"]["id"] == str(w.sunil.user_id)
        assert PurchaseOrder.all_territories.get(pk=ravis.pk).owner_user_id == w.sunil.user_id

    def test_handing_it_out_of_sight_still_answers(self, w):
        # Kiran (a separate top position) made it; Ravi owns it, so Meera sees it
        # only through him. She hands it to Kiran: afterwards she cannot see it,
        # and her reply must still come back -- not a 500.
        kiran = _person(w.org, w.pune, add_position(organization=w.org, name="Other"), "kiran")
        order = made_by(w, kiran, owner_user_id=w.ravi.user_id)
        assert str(order.pk) in seen(w, w.meera)
        response = w.meera.patch(
            f"{w.base}/purchase-orders/{order.pk}/",
            {"owner_user_id": str(kiran.user_id)},
            format="json",
        )
        assert response.status_code == 200, response.content
        assert str(order.pk) not in seen(w, w.meera)

    def test_the_picker_offers_those_who_see_the_territory(self, w):
        response = w.ravi.get(f"{w.base}/owner-choices/?territory_id={w.pune.pk}")
        assert response.status_code == 200
        ids = {row["id"] for row in response.json()}
        assert {str(w.ravi.user_id), str(w.sunil.user_id), str(w.meera.user_id)} <= ids


class TestTheMigration:
    def test_existing_orders_get_their_maker_as_owner(self, w):
        ravis = made_by(w, w.ravi)
        PurchaseOrder.all_territories.filter(pk=ravis.pk).update(owner_user_id=None)
        migration = importlib.import_module(
            "products.dms.purchase.migrations.0003_purchase_order_owner"
        )
        editor = SimpleNamespace(connection=SimpleNamespace(alias=TEST_TENANT_ALIAS))
        # The migration runs on historical models (plain managers); the live
        # ones here need the scope said out loud.
        with territory_scope(None), people_scope(None):
            migration.maker_is_owner(apps_before_the_move, editor)
        assert PurchaseOrder.all_territories.get(pk=ravis.pk).owner_user_id == w.ravi.user_id


class TestItKeepsWhatItNames:
    """
    An editor of a purchase order may not see its vendor -- filed at another
    territory (2026-12-11). An unchanged vendor is kept, not looked up again;
    a NEW vendor must be one the editor can see.
    """

    def _elsewhere(self, w):
        mumbai = add_territory(
            organization=w.org,
            kind=TerritoryKind.DEALER,
            name="Mumbai Motors",
            code="MUM",
            gstin=TEST_GSTIN,
        )
        with territory_scope(None), people_scope(None):
            return [
                vendor_services.create_vendor(
                    territory_id=mumbai.pk, actor_user_id=w.meera.user_id, data={"name": name}
                )
                for name in ("Far Pumps", "Far Valves")
            ]

    def test_an_unchanged_vendor_the_editor_cannot_see_is_kept(self, w):
        far, _other = self._elsewhere(w)
        order = made_by(w, w.ravi)
        PurchaseOrder.all_territories.filter(pk=order.pk).update(vendor=far)
        response = w.ravi.patch(
            f"{w.base}/purchase-orders/{order.pk}/",
            {"vendor_id": str(far.pk), "notes": "Deliver Monday"},
            format="json",
        )
        assert response.status_code == 200, response.content
        kept = PurchaseOrder.all_territories.get(pk=order.pk)
        assert (kept.vendor_id, kept.notes) == (far.pk, "Deliver Monday")

    def test_a_new_vendor_must_be_one_they_can_see(self, w):
        far, other = self._elsewhere(w)
        order = made_by(w, w.ravi)
        PurchaseOrder.all_territories.filter(pk=order.pk).update(vendor=far)
        response = w.ravi.patch(
            f"{w.base}/purchase-orders/{order.pk}/", {"vendor_id": str(other.pk)}, format="json"
        )
        assert response.status_code == 404, response.content
