"""
PURCHASE HAS ITS OWN PERMISSIONS (`permissions/0044`, the owner 2026-12-11;
who-sees-what step 2, piece 2b-2a). Purchase orders borrowed Sales Orders'
`dms.order.*` before; now each act needs its own `dms.purchase_order.*`, held by
no role (the owner alone until a custom role gives them). Vendors are the
Procurement app's and keep their endpoints as they were.
"""

from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_GSTIN, TEST_TENANT_ALIAS
from core.accounts.models import User
from core.organizations.models import ActivationCode, Membership, Organization, TerritoryKind
from core.organizations.services import add_position, add_territory, grant_app_access, sign_up
from core.permissions.models import AppCode, Permission, Role, RolePermission
from products.shared.services import purchase_orders as po_services
from products.shared.services import vendors as vendor_services
from shared.base_models import people_scope, territory_scope

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

SALES_ORDERS = (
    "dms.order.view",
    "dms.order.create",
    "dms.order.update",
    "dms.order.delete",
    "dms.order.confirm",
    "dms.order.void",
)


ACTOR = uuid.uuid4()


@pytest.fixture
def org():
    ActivationCode.objects.create(code="CODE-PURCHASE")
    result = sign_up(
        activation_code="CODE-PURCHASE",
        organization_name="Apex Motors",
        email="owner@apex.test",
        password="correct horse battery staple",
    )
    Organization.objects.filter(pk=result.organization.pk).update(db_name=TEST_TENANT_ALIAS)
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        yield Organization.objects.get(pk=result.organization.pk)
    finally:
        current_tenant_db.reset(token)


@pytest.fixture
def pune(org):
    return add_territory(
        organization=org,
        kind=TerritoryKind.DEALER,
        name="Pune Motors",
        code="PUN",  # purchase orders are numbered with a 3-letter code
        gstin=TEST_GSTIN,
    )


def person(org, place, *codes):
    role = Role.objects.create(
        app_id=AppCode.DMS,
        code=f"dms.test_{uuid.uuid4().hex[:8]}",
        name="Test",
        level="unit",
        summary="Test",
    )
    for code in codes:
        RolePermission.objects.create(role=role, permission=Permission.objects.get(code=code))
    user = User.objects.create_user(email=f"{uuid.uuid4().hex[:8]}@apex.test", password="x" * 20)
    membership = Membership.objects.create(user=user, organization=org)
    grant_app_access(
        membership=membership,
        app=AppCode.DMS,
        role=role,
        territories=[place],
        position=add_position(organization=org, name=f"P {uuid.uuid4().hex[:6]}"),
    )
    client = APIClient()
    client.force_authenticate(user=user)
    client.user_id = user.id
    return client


def url(org, tail=""):
    return f"/api/v1/orgs/{org.slug}/dms/purchase/purchase-orders/{tail}"


def a_draft(place, by=None):
    """A draft -- the `by` client's own (2b-2b: a purchase order is somebody's)."""
    actor = by.user_id if by is not None else ACTOR
    with territory_scope(None), people_scope(None):
        vendor = vendor_services.create_vendor(
            territory_id=place.pk, actor_user_id=actor, data={"name": f"V {uuid.uuid4().hex[:6]}"}
        )
        return po_services.create_purchase_order(
            territory_id=place.pk,
            actor_user_id=actor,
            data={
                "vendor_id": vendor.id,
                "items": [{"item_name": "Pump", "quantity": 1, "rate": "100.00"}],
            },
        )


def new_po_body(place):
    with territory_scope(None), people_scope(None):
        vendor = vendor_services.create_vendor(
            territory_id=place.pk, actor_user_id=ACTOR, data={"name": f"V {uuid.uuid4().hex[:6]}"}
        )
    return {
        "vendor_id": str(vendor.id),
        "items": [{"item_name": "Pump", "quantity": 1, "rate": "100.00"}],
    }


class TestSalesOrdersPermissionsNoLongerOpenPurchase:
    def test_every_sales_order_permission_is_not_enough(self, org, pune):
        client = person(org, pune, *SALES_ORDERS)
        draft = a_draft(pune)
        assert client.get(url(org)).status_code == 403
        assert client.post(url(org), new_po_body(pune), format="json").status_code == 403
        assert client.get(url(org, f"{draft.pk}/")).status_code == 403
        assert client.patch(url(org, f"{draft.pk}/"), {}, format="json").status_code == 403
        assert client.delete(url(org, f"{draft.pk}/")).status_code == 403
        assert client.post(url(org, f"{draft.pk}/send/")).status_code == 403
        assert client.post(url(org, f"{draft.pk}/cancel/"), {}, format="json").status_code == 403
        assert client.get(url(org, f"{draft.pk}/history/")).status_code == 403


    def test_with_view_the_sales_order_acts_still_do_not_count(self, org, pune):
        client = person(org, pune, "dms.purchase_order.view", *SALES_ORDERS)
        draft = a_draft(pune)
        assert client.get(url(org)).status_code == 200
        assert client.post(url(org), new_po_body(pune), format="json").status_code == 403
        assert client.patch(url(org, f"{draft.pk}/"), {}, format="json").status_code == 403
        assert client.delete(url(org, f"{draft.pk}/")).status_code == 403


class TestEachActNeedsItsOwn:
    def test_view_lists_and_nothing_more(self, org, pune):
        client = person(org, pune, "dms.purchase_order.view")
        draft = a_draft(pune)
        assert client.get(url(org)).status_code == 200
        assert client.post(url(org), new_po_body(pune), format="json").status_code == 403
        assert client.patch(url(org, f"{draft.pk}/"), {}, format="json").status_code == 403
        assert client.delete(url(org, f"{draft.pk}/")).status_code == 403
        assert client.post(url(org, f"{draft.pk}/send/")).status_code == 403
        assert client.post(url(org, f"{draft.pk}/cancel/"), {}, format="json").status_code == 403

    def test_create_makes_a_draft(self, org, pune):
        client = person(org, pune, "dms.purchase_order.view", "dms.purchase_order.create")
        response = client.post(url(org), new_po_body(pune), format="json")
        assert response.status_code == 201, response.content

    def test_making_and_sending_at_once_needs_send(self, org, pune):
        body = {**new_po_body(pune), "send_now": True}
        without = person(org, pune, "dms.purchase_order.view", "dms.purchase_order.create")
        assert without.post(url(org), body, format="json").status_code == 403
        allowed = person(
            org,
            pune,
            "dms.purchase_order.view",
            "dms.purchase_order.create",
            "dms.purchase_order.send",
        )
        response = allowed.post(url(org), {**new_po_body(pune), "send_now": True}, format="json")
        assert response.status_code == 201, response.content

    def test_send_and_cancel_need_view_beside_them(self, org, pune):
        only_send = person(org, pune, "dms.purchase_order.send")
        assert only_send.post(url(org, f"{a_draft(pune, only_send).pk}/send/")).status_code == 403
        sender = person(org, pune, "dms.purchase_order.view", "dms.purchase_order.send")
        assert sender.post(url(org, f"{a_draft(pune, sender).pk}/send/")).status_code == 200


class TestNoRoleHoldsThem:
    def test_owner_only_until_a_custom_role(self):
        """Only DMS's two built-ins (DMS Owner, DMS Admin, 2026-12-17) hold them."""
        holders = set(
            RolePermission.objects.filter(
                permission__code__startswith="dms.purchase_order."
            ).values_list("role__code", flat=True)
        )
        assert holders == {"dms.owner", "dms.admin"}
