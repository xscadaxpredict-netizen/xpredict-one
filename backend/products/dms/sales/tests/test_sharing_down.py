"""
DATA SHARING DOWN, PIECE 2b-1 -- Sales (who-sees-what step 2, the owner
2026-12-09/11). A territory shares a sub-module with the people placed BELOW
it, at a level; the managers then show those records, and only as far as the
level goes.

The tree every test builds:

    Apex (the root)
    ├── North (region)            -- Nora works here; North's records are hers
    │   └── Delhi Motors (dealer) -- Ravi
    └── South (region)
        └── Chennai Motors (dealer) -- Sam

Ravi and Nora hold the same position and it does not share with peers, so
the people test alone would never show Ravi Nora's records: whatever he sees
of North's comes by SHARING, which skips that test (Q129 a).
"""

from __future__ import annotations

import datetime
import uuid
from types import SimpleNamespace

import pytest
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_GSTIN, TEST_TENANT_ALIAS, a_customer, code_for
from core.accounts.models import User
from core.organizations.models import (
    ActivationCode,
    Membership,
    Organization,
    SharingLevel,
    TerritoryKind,
)
from core.organizations.services import (
    add_position,
    add_territory,
    close_territory,
    grant_app_access,
    set_sharing,
    sign_up,
)
from core.permissions.models import AppCode, Permission, Role, RolePermission
from products.dms.sales import services
from products.dms.sales.models import (
    Enquiry,
    EnquiryStatus,
    Quotation,
    QuotationItem,
    QuotationStatus,
    SalesOrder,
)
from shared.base_models import (
    SHARE_READ,
    SHARE_WRITE,
    SharedRecordReadOnlyError,
    people_scope,
    sharing_scope,
    territory_scope,
)

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

READ, READ_WRITE, READ_WRITE_DELETE = (
    SharingLevel.READ,
    SharingLevel.READ_WRITE,
    SharingLevel.READ_WRITE_DELETE,
)

EVERYTHING = (
    "dms.customer.view",
    "dms.customer.create",
    "dms.customer.update",
    "dms.enquiry.view",
    "dms.enquiry.create",
    "dms.enquiry.update",
    "dms.enquiry.delete",
    "dms.quotation.view",
    "dms.quotation.create",
    "dms.quotation.update",
    "dms.quotation.send",
    "dms.quotation.reject",
    "dms.quotation.delete",
    "dms.order.view",
    "dms.order.create",
    "dms.order.update",
    "dms.order.delete",
)


@pytest.fixture
def tenant_db():
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        yield
    finally:
        current_tenant_db.reset(token)


def _territory(org, kind, name, parent=None):
    return add_territory(
        organization=org,
        kind=kind,
        name=name,
        code=code_for(name),
        gstin=TEST_GSTIN if kind == TerritoryKind.DEALER else "",
        parent_id=parent.pk if parent else None,
    )


def _person(org, place, position, name):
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
def w(tenant_db):
    ActivationCode.objects.create(code="CODE-SHAREDOWN")
    result = sign_up(
        activation_code="CODE-SHAREDOWN",
        organization_name="Apex Motors",
        email="owner@apex.test",
        password="correct horse battery staple",
    )
    Organization.objects.filter(pk=result.organization.pk).update(db_name=TEST_TENANT_ALIAS)
    org = Organization.objects.get(pk=result.organization.pk)
    north = _territory(org, TerritoryKind.REGION, "North")
    delhi = _territory(org, TerritoryKind.DEALER, "Delhi Motors", north)
    south = _territory(org, TerritoryKind.REGION, "South")
    chennai = _territory(org, TerritoryKind.DEALER, "Chennai Motors", south)
    rep = add_position(organization=org, name="Rep")
    nora = _person(org, north, rep, "nora")
    ravi = _person(org, delhi, rep, "ravi")
    sam = _person(org, chennai, rep, "sam")
    with territory_scope(None), people_scope(None):
        customer = a_customer(north.pk)
        enquiry = Enquiry.objects.create(
            enquiry_no=f"ENQ/N/{uuid.uuid4().hex[:8]}",
            territory_id=north.pk,
            customer=customer,
            created_by_user_id=nora.user_id,
        )
        quote = Quotation.objects.create(
            enquiry=enquiry,
            title="RO plant",
            quote_no=f"QT/N/{uuid.uuid4().hex[:8]}",
            created_by_user_id=nora.user_id,
        )
    return SimpleNamespace(
        org=org,
        north=north,
        delhi=delhi,
        south=south,
        chennai=chennai,
        nora=nora,
        ravi=ravi,
        sam=sam,
        customer=customer,
        enquiry=enquiry,
        quote=quote,
        base=f"/api/v1/orgs/{org.slug}/dms/sales",
    )


def share(w, territory, section, level):
    set_sharing(
        organization=w.org, territory_id=territory.pk, section_code=section, level=level
    )


def ids(response) -> set[str]:
    assert response.status_code == 200, response.content
    return {row["id"] for row in response.json()}


def sent(quote) -> None:
    Quotation.all_territories.filter(pk=quote.pk).update(
        status=QuotationStatus.SENT, sent_on=datetime.date.today(), validity_days=30
    )


class TestPrivateIsTheDefault:
    def test_nothing_shared_nothing_seen(self, w):
        assert str(w.enquiry.pk) not in ids(w.ravi.get(f"{w.base}/enquiries/"))
        detail = w.ravi.get(f"{w.base}/enquiries/{w.enquiry.pk}/")
        assert detail.status_code == 404


class TestTheLevels:
    def test_read_only_is_seen_marked_and_not_changed(self, w):
        share(w, w.north, "enquiry", READ)
        assert str(w.enquiry.pk) in ids(w.ravi.get(f"{w.base}/enquiries/"))
        detail = w.ravi.get(f"{w.base}/enquiries/{w.enquiry.pk}/")
        assert detail.status_code == 200
        assert detail.json()["shared"] == {"territory_id": str(w.north.pk), "level": "read"}

        url = f"{w.base}/enquiries/{w.enquiry.pk}/"
        assert w.ravi.patch(url, {"remarks": "Mine"}, format="json").status_code == 404
        assert w.ravi.delete(url).status_code == 404

    def test_read_write_changes_but_does_not_delete(self, w):
        share(w, w.north, "enquiry", READ_WRITE)
        url = f"{w.base}/enquiries/{w.enquiry.pk}/"
        changed = w.ravi.patch(url, {"remarks": "Called them"}, format="json")
        assert changed.status_code == 200, changed.content
        assert Enquiry.all_territories.get(pk=w.enquiry.pk).remarks == "Called them"
        assert w.ravi.delete(url).status_code == 404

    def test_read_write_delete_deletes(self, w):
        with territory_scope(None), people_scope(None):
            Quotation.objects.filter(pk=w.quote.pk).delete()
        share(w, w.north, "enquiry", READ_WRITE_DELETE)
        response = w.ravi.delete(f"{w.base}/enquiries/{w.enquiry.pk}/")
        assert response.status_code in (200, 204), response.content
        assert not Enquiry.all_territories.filter(pk=w.enquiry.pk).exists()

    def test_the_owner_of_a_record_inside_the_area_needs_no_share(self, w):
        # Nora works AT North: her own records need nothing shared.
        assert str(w.enquiry.pk) in ids(w.nora.get(f"{w.base}/enquiries/"))
        assert w.nora.get(f"{w.base}/enquiries/{w.enquiry.pk}/").json()["shared"] is None


class TestWhoItReaches:
    def test_only_below_never_sideways(self, w):
        share(w, w.north, "enquiry", READ)
        assert str(w.enquiry.pk) not in ids(w.sam.get(f"{w.base}/enquiries/"))

    def test_another_territorys_share_is_not_this_ones(self, w):
        share(w, w.south, "enquiry", READ_WRITE_DELETE)
        assert str(w.enquiry.pk) not in ids(w.ravi.get(f"{w.base}/enquiries/"))

    def test_a_closed_territory_shares_nothing(self, w):
        share(w, w.north, "enquiry", READ)
        close_territory(territory=w.north)
        assert str(w.enquiry.pk) not in ids(w.ravi.get(f"{w.base}/enquiries/"))


class TestEachRowStandsAlone:
    def test_a_shared_enquiry_does_not_bring_its_quotes(self, w):
        share(w, w.north, "enquiry", READ)
        assert str(w.quote.pk) not in ids(w.ravi.get(f"{w.base}/quotations/"))
        body = w.ravi.get(f"{w.base}/enquiries/{w.enquiry.pk}/").json()
        assert body["quotes"] == []

    def test_shared_quotations_show_without_their_enquiry(self, w):
        share(w, w.north, "quotation", READ)
        assert str(w.quote.pk) in ids(w.ravi.get(f"{w.base}/quotations/"))
        assert str(w.enquiry.pk) not in ids(w.ravi.get(f"{w.base}/enquiries/"))

    def test_a_shared_order_does_not_bring_its_quote(self, w):
        sent(w.quote)
        with territory_scope(None), people_scope(None):
            order = services.create_sales_order(
                enquiry_id=w.enquiry.pk, quote_id=w.quote.pk, actor_user_id=w.nora.user_id
            )
        share(w, w.north, "order", READ)
        assert str(order.pk) in ids(w.ravi.get(f"{w.base}/sales-orders/"))
        assert str(w.quote.pk) not in ids(w.ravi.get(f"{w.base}/quotations/"))


class TestTheCustomersCounts:
    def _row(self, w):
        response = w.ravi.get(f"{w.base}/customers/directory/")
        assert response.status_code == 200, response.content
        return next(r for r in response.json() if r["id"] == str(w.customer.pk))

    def test_a_shared_customer_counts_the_enquiries_shared_with_it(self, w):
        share(w, w.north, "customer", READ)
        share(w, w.north, "enquiry", READ)
        assert self._row(w)["enquiry_count"] == 1

    def test_and_not_those_kept_private(self, w):
        share(w, w.north, "customer", READ)
        assert self._row(w)["enquiry_count"] == 0


class TestTheDealStaysWhole:
    def test_one_live_order_counts_an_order_the_caller_cannot_see(self, w):
        sent(w.quote)
        with territory_scope(None), people_scope(None):
            services.create_sales_order(
                enquiry_id=w.enquiry.pk, quote_id=w.quote.pk, actor_user_id=w.nora.user_id
            )
            second = Quotation.objects.create(
                enquiry=w.enquiry,
                title="Second",
                quote_no=f"QT/N/{uuid.uuid4().hex[:8]}",
                created_by_user_id=w.nora.user_id,
            )
        sent(second)
        share(w, w.north, "quotation", READ_WRITE)  # North's ORDERS stay private
        response = w.ravi.post(
            f"{w.base}/enquiries/{w.enquiry.pk}/quotations/{second.pk}/convert/", format="json"
        )
        assert response.status_code == 409, response.content
        body = response.json()
        assert body["code"] == "enquiry_has_order"
        assert "OC/" not in str(body)  # never names an order the caller cannot see
        assert SalesOrder.all_territories.filter(enquiry=w.enquiry).count() == 1

    def test_acting_on_a_shared_quote_moves_an_enquiry_out_of_sight(self, w):
        sent(w.quote)
        share(w, w.north, "quotation", READ_WRITE)  # North's ENQUIRIES stay private
        response = w.ravi.post(
            f"{w.base}/enquiries/{w.enquiry.pk}/quotations/{w.quote.pk}/reject/",
            {"reason": "Too dear"},
            format="json",
        )
        assert response.status_code == 200, response.content
        assert Quotation.all_territories.get(pk=w.quote.pk).status == QuotationStatus.REJECTED
        assert Enquiry.all_territories.get(pk=w.enquiry.pk).status == EnquiryStatus.LOST

    def test_and_an_enquiry_seen_read_only_moves_too(self, w):
        # The enquiry's status is a consequence, saved past the sharing lock.
        sent(w.quote)
        share(w, w.north, "quotation", READ_WRITE)
        share(w, w.north, "enquiry", READ)
        response = w.ravi.post(
            f"{w.base}/enquiries/{w.enquiry.pk}/quotations/{w.quote.pk}/reject/",
            {"reason": "Too dear"},
            format="json",
        )
        assert response.status_code == 200, response.content
        assert Enquiry.all_territories.get(pk=w.enquiry.pk).status == EnquiryStatus.LOST


class TestPicking:
    def _new_enquiry(self, w):
        return w.ravi.post(
            f"{w.base}/enquiries/",
            {"customer_id": str(w.customer.pk), "remarks": "Through North"},
            format="json",
        )

    def test_a_customer_shared_read_write_may_be_picked(self, w):
        share(w, w.north, "customer", READ_WRITE)
        response = self._new_enquiry(w)
        assert response.status_code == 201, response.content
        made = Enquiry.all_territories.get(pk=response.json()["id"])
        assert made.customer_id == w.customer.pk
        assert made.territory_id == w.delhi.pk

    def test_a_customer_shared_read_only_may_not(self, w):
        share(w, w.north, "customer", READ)
        response = self._new_enquiry(w)
        assert response.status_code in (404, 422), response.content
        assert not Enquiry.all_territories.filter(territory_id=w.delhi.pk).exists()


class TestTheSecondLock:
    """Whatever code path holds a shared record, a level too low refuses the change."""

    def _as_ravi(self, w, level, need):
        rank = {READ: 1, READ_WRITE: 2, READ_WRITE_DELETE: 3}[level]
        return (
            territory_scope(frozenset({w.delhi.pk})),
            people_scope(frozenset({w.ravi.user_id})),
            sharing_scope({"enquiry": {w.north.pk: rank}}, need),
        )

    def test_read_only_refuses_a_save(self, w):
        a, b, c = self._as_ravi(w, READ, SHARE_WRITE)
        enquiry = Enquiry.all_territories.get(pk=w.enquiry.pk)
        with a, b, c, pytest.raises(SharedRecordReadOnlyError):
            enquiry.remarks = "No"
            enquiry.save()

    def test_read_write_refuses_a_delete(self, w):
        a, b, c = self._as_ravi(w, READ_WRITE, SHARE_READ)
        # Its quote first: Django refuses a PROTECTed delete before any lock.
        Quotation.all_territories.filter(pk=w.quote.pk).delete()
        enquiry = Enquiry.all_territories.get(pk=w.enquiry.pk)
        with a, b, c:
            enquiry.remarks = "Yes"
            enquiry.save()  # Read / Write saves
            with pytest.raises(SharedRecordReadOnlyError):
                enquiry.delete()

    def test_a_line_goes_with_an_edit_of_its_quote(self, w):
        # 2b-2c: saving a quote shared Read / Write replaces its lines; removing
        # a line is part of that edit, not a delete of the quote.
        line = QuotationItem.all_territories.create(
            quotation=w.quote, item_name="Pump", locked_base_price=100
        )
        quote = Quotation.all_territories.get(pk=w.quote.pk)
        with (
            territory_scope(frozenset({w.delhi.pk})),
            people_scope(frozenset({w.ravi.user_id})),
            sharing_scope({"quotation": {w.north.pk: 2}}, SHARE_WRITE),
        ):
            line.delete()
            with pytest.raises(SharedRecordReadOnlyError):
                quote.delete()  # the quote itself still needs Read / Write / Delete
