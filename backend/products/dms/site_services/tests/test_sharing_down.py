"""
DATA SHARING DOWN, PIECE 2b-2c -- Services and purchase orders (who-sees-what
step 2, the owner 2026-12-09/11). As 2b-1 for Sales: a territory shares a
sub-module with the people placed BELOW it, at a level; each sub-module's
switch stands alone.

What is new here: A SERVICES JOB SPANS TERRITORIES. A visit is filed at its
technician's place, its work order where the job lives -- often above. So
what the system moves by itself (the work order following its visits, the
request following its work order, the visit following its signed report) is a
CONSEQUENCE, saved past the sharing lock, never refused because the moved
record is shared down read only.

The tree every test builds:

    root
    ├── Dealer A (DLA)       -- Bina (boss: made every record), Dev (technician)
    │   └── Branch A (DLAB)  -- Lata (lead), Tara (technician)
    └── Dealer B (DLB)       -- Omar

Everybody holds one position that does not share with peers, so Lata sees
nothing of Dealer A's by the people test: whatever she sees comes by SHARING.

The job: request REQ -> work order WO1 (Membrane cleaning, Filter
replacement); visit A1 for Tara at Branch A (cleaning). A second job: WO2
(Filter replacement) with visit A2 for Dev at Dealer A, started, and its report
R2. An AMC plan, a schedule, an asset, and a purchase order at Dealer A.
"""

from __future__ import annotations

import base64
import datetime
from types import SimpleNamespace

import pytest
from django.core.files.base import ContentFile
from django.utils import timezone

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, add_dealer
from core.organizations.models import SharingLevel
from core.organizations.services import add_position, add_territory, set_sharing
from core.permissions.models import AppCode, Permission
from products.dms.purchase import services as purchase
from products.dms.purchase.models import PurchaseOrder, PurchaseOrderItem
from products.dms.sales.models import Customer, ItemType, ProductCatalog, quote_today
from products.dms.site_services import services
from products.dms.site_services.models import (
    AppointmentStatus,
    RequestStatus,
    ServiceAppointment,
    ServiceAppointmentLine,
    ServiceRequest,
    WorkOrder,
    WorkOrderItem,
    WorkOrderStatus,
)
from products.dms.site_services.tests.test_amc_plans import amc_type
from products.dms.site_services.tests.test_requests_api import (
    _as,
    _org,
    _person,
    _role,
    _tenant_rows,
)
from shared.base_models import (
    SHARE_WRITE,
    SharedRecordReadOnlyError,
    people_scope,
    sharing_scope,
    territory_scope,
)

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

READ, READ_WRITE, READ_WRITE_DELETE = (
    SharingLevel.READ,
    SharingLevel.READ_WRITE,
    SharingLevel.READ_WRITE_DELETE,
)
PNG = b"\x89PNG\r\n\x1a\n-a-signature"
SIGNATURE = "data:image/png;base64," + base64.b64encode(PNG).decode()
TOMORROW = quote_today() + datetime.timedelta(days=1)
SERVICES_AND_PURCHASE = (
    "asset",
    "request",
    "work_order",
    "service_appointment",
    "service_report",
    "amc_plan",
    "maintenance_schedule",
    "purchase_order",
)


def _signature() -> ContentFile:
    return ContentFile(PNG, name="signature.png")


@pytest.fixture
def tenant_db():
    """The tenant database for the whole test (the API's middleware resets its own)."""
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        yield
    finally:
        current_tenant_db.reset(token)


@pytest.fixture
def w(tenant_db):
    org = _org()
    org.provisioned_at = timezone.now()
    org.save(update_fields=["provisioned_at"])
    dealer_a = add_dealer(organization=org, name="Dealer A", code="DLA")
    branch_a = add_territory(
        organization=org, kind="branch", name="Branch A", parent_id=dealer_a.id, code="DLAB"
    )
    dealer_b = add_dealer(organization=org, name="Dealer B", code="DLB")
    engineer = add_position(organization=org, name="Engineer")
    codes = list(
        Permission.objects.filter(
            app_id=AppCode.DMS,
            code__regex=r"^dms\.(" + "|".join(SERVICES_AND_PURCHASE) + r")\.",
        ).values_list("code", flat=True)
    )
    everything = _role(org, "Everything", codes)
    bina = _person(org, dealer_a, "bina@example.com", everything, engineer, "Bina")
    dev = _person(org, dealer_a, "dev@example.com", everything, engineer, "Dev")
    lata = _person(org, branch_a, "lata@example.com", everything, engineer, "Lata")
    tara = _person(org, branch_a, "tara@example.com", everything, engineer, "Tara")
    omar = _person(org, dealer_b, "omar@example.com", everything, engineer, "Omar")

    def rows():
        cleaning = ProductCatalog.all_territories.create(
            name="Membrane cleaning", item_type=ItemType.SERVICE, base_price=2000
        )
        filter_service = ProductCatalog.all_territories.create(
            name="Filter replacement", item_type=ItemType.SERVICE, base_price=800
        )
        ro = ProductCatalog.all_territories.create(
            name="RO plant", item_type=ItemType.GOODS, base_price=90000
        )
        narang = Customer.all_territories.create(
            territory_id=dealer_a.id, created_by_user_id=bina.id, name="Narang Plastics"
        )
        asset = services.create_asset(
            territory_id=dealer_a.id,
            actor_user_id=bina.id,
            item_id=ro.id,
            customer_id=narang.id,
            name="Narang RO",
        )
        req = services.create_request(
            territory_id=dealer_a.id,
            actor_user_id=bina.id,
            customer_id=narang.id,
            asset_ids=[asset.id],
            summary="RO not producing water",
        )
        wo1 = services.convert_request_to_work_order(
            request_id=req.id,
            actor_user_id=bina.id,
            items=[
                {"product_id": cleaning.id, "quantity": 1},
                {"product_id": filter_service.id, "quantity": 1},
            ],
        )
        wo1_lines = {line.item_name: line for line in wo1.items.all()}
        when = {
            "scheduled_date": TOMORROW,
            "start_time": datetime.time(9, 0),
            "end_time": datetime.time(11, 0),
        }
        a1 = services.create_appointment(
            organization=org,
            work_order_id=wo1.id,
            actor_user_id=bina.id,
            technician_user_id=tara.id,
            line_ids=[wo1_lines["Membrane cleaning"].id],
            **when,
        )
        wo2 = services.create_work_order(
            territory_id=dealer_a.id,
            actor_user_id=bina.id,
            customer_id=narang.id,
            summary="Filter change",
            items=[{"product_id": filter_service.id, "quantity": 1}],
        )
        a2 = services.create_appointment(
            organization=org,
            work_order_id=wo2.id,
            actor_user_id=bina.id,
            technician_user_id=dev.id,
            line_ids=[wo2.items.get().id],
            **when,
        )
        services.set_appointment_status(
            appointment_id=a2.id, actor_user_id=dev.id, status=AppointmentStatus.IN_PROGRESS
        )
        r2 = services.create_appointment_report(appointment_id=a2.id, actor_user_id=dev.id)
        plan = services.create_amc_plan(
            territory_id=dealer_a.id,
            actor_user_id=bina.id,
            customer_id=narang.id,
            asset_ids=[asset.id],
            plan_type_id=amc_type(territory=dealer_a).id,
            start_date=quote_today(),
            tenure_months=12,
        )
        schedule = services.create_maintenance_schedule(
            organization=org,
            actor_user_id=bina.id,
            plan_id=plan.id,
            asset_id=asset.id,
            frequency="QUARTERLY",
            summary="Quarterly service",
            start_time=datetime.time(10, 0),
            end_time=datetime.time(13, 0),
        )
        vendor = purchase.create_vendor(
            territory_id=dealer_a.id, actor_user_id=bina.id, data={"name": "Pumps Ltd"}
        )
        po = purchase.create_purchase_order(
            territory_id=dealer_a.id,
            actor_user_id=bina.id,
            data={
                "vendor_id": vendor.id,
                "items": [{"item_name": "Pump", "quantity": 1, "rate": "100.00"}],
            },
        )
        return SimpleNamespace(
            cleaning=cleaning,
            filter_service=filter_service,
            asset=asset,
            req=req,
            wo1=wo1,
            wo1_lines=wo1_lines,
            a1=a1,
            wo2=wo2,
            a2=a2,
            r2=r2,
            plan=plan,
            schedule=schedule,
            vendor=vendor,
            po=po,
            when=when,
        )

    made = _tenant_rows(rows)
    services_base = f"/api/v1/orgs/{org.slug}/dms/site-services"
    return SimpleNamespace(
        org=org,
        dealer_a=dealer_a,
        branch_a=branch_a,
        dealer_b=dealer_b,
        bina=bina,
        dev=dev,
        lata=lata,
        tara=tara,
        omar=omar,
        sv=services_base,
        po_base=f"/api/v1/orgs/{org.slug}/dms/purchase/purchase-orders",
        **vars(made),
    )


def share(w, territory, section, level):
    set_sharing(organization=w.org, territory_id=territory.pk, section_code=section, level=level)


def listed(response) -> set[str]:
    assert response.status_code == 200, response.content
    body = response.json()
    rows = body["results"] if isinstance(body, dict) else body
    return {row["id"] for row in rows}


def _record(w, key):
    """(list url, the record) for each shareable sub-module."""
    return {
        "asset": (f"{w.sv}/assets/", w.asset),
        "request": (f"{w.sv}/requests/", w.req),
        "work_order": (f"{w.sv}/work-orders/", w.wo2),
        "service_appointment": (f"{w.sv}/appointments/", w.a2),
        "service_report": (f"{w.sv}/appointment-reports/", w.r2),
        "amc_plan": (f"{w.sv}/amc-plans/", w.plan),
        "maintenance_schedule": (f"{w.sv}/maintenance-schedules/", w.schedule),
        "purchase_order": (f"{w.po_base}/", w.po),
    }[key]


class TestEachSwitchShowsItsRecords:
    @pytest.mark.parametrize("section", SERVICES_AND_PURCHASE)
    def test_private_until_shared_then_seen_and_marked(self, w, section):
        url, record = _record(w, section)
        lata = _as(w.lata)
        assert str(record.pk) not in listed(lata.get(url))
        assert lata.get(f"{url}{record.pk}/").status_code == 404

        share(w, w.dealer_a, section, READ)
        assert str(record.pk) in listed(lata.get(url))
        detail = lata.get(f"{url}{record.pk}/")
        assert detail.status_code == 200, detail.content
        assert detail.json()["shared"] == {"territory_id": str(w.dealer_a.pk), "level": "read"}

    def test_never_sideways(self, w):
        for section in SERVICES_AND_PURCHASE:
            share(w, w.dealer_a, section, READ_WRITE_DELETE)
        omar = _as(w.omar)
        for section in SERVICES_AND_PURCHASE:
            url, record = _record(w, section)
            assert str(record.pk) not in listed(omar.get(url)), section

    def test_their_own_records_carry_no_marker(self, w):
        share(w, w.dealer_a, "work_order", READ)
        body = _as(w.bina).get(f"{w.sv}/work-orders/{w.wo2.pk}/").json()
        assert body["shared"] is None


class TestTheLevels:
    def test_read_only_is_not_changed(self, w):
        share(w, w.dealer_a, "work_order", READ)
        url = f"{w.sv}/work-orders/{w.wo2.pk}/"
        assert _as(w.lata).patch(url, {"description": "Mine"}, format="json").status_code == 404

    def test_read_write_changes_but_does_not_delete(self, w):
        share(w, w.dealer_a, "amc_plan", READ_WRITE)
        url = f"{w.sv}/amc-plans/{w.plan.pk}/"
        changed = _as(w.lata).patch(url, {"notes": "Called them"}, format="json")
        assert changed.status_code == 200, changed.content
        assert _as(w.lata).delete(url).status_code == 404


class TestEachRowStandsAlone:
    def test_a_shared_work_order_does_not_bring_its_visits_or_report(self, w):
        share(w, w.dealer_a, "work_order", READ)
        lata = _as(w.lata)
        assert str(w.a2.pk) not in listed(lata.get(f"{w.sv}/appointments/"))
        assert str(w.r2.pk) not in listed(lata.get(f"{w.sv}/appointment-reports/"))

    def test_a_report_shared_read_write_is_edited_without_its_visit(self, w):
        share(w, w.dealer_a, "service_report", READ_WRITE)
        response = _as(w.lata).patch(
            f"{w.sv}/appointment-reports/{w.r2.pk}/", {"findings": "Fouled"}, format="json"
        )
        assert response.status_code == 200, response.content
        assert response.json()["findings"] == "Fouled"

    def test_a_shared_report_opens_without_its_visit(self, w):
        share(w, w.dealer_a, "service_report", READ)
        lata = _as(w.lata)
        assert lata.get(f"{w.sv}/appointment-reports/{w.r2.pk}/").status_code == 200
        assert lata.get(f"{w.sv}/appointments/{w.a2.pk}/").status_code == 404


class TestTheJobFollowsTheVisit:
    """The work order, its request and the visit move as consequences, past the lock."""

    def _start(self, w):
        return _as(w.tara).post(
            f"{w.sv}/appointments/{w.a1.pk}/status/", {"status": "IN_PROGRESS"}, format="json"
        )

    def test_starting_a_visit_starts_a_work_order_shared_read_only(self, w):
        share(w, w.dealer_a, "work_order", READ)
        response = self._start(w)
        assert response.status_code == 200, response.content
        assert WorkOrder.all_territories.get(pk=w.wo1.pk).status == WorkOrderStatus.IN_PROGRESS

    def test_a_completed_job_completes_its_request_shared_read_only(self, w):
        # WO1 with one service: completing its only visit completes it and its request.
        _tenant_rows(
            lambda: services.update_work_order(
                work_order_id=w.wo1.pk,
                actor_user_id=w.bina.id,
                items=[
                    {
                        "id": w.wo1_lines["Membrane cleaning"].id,
                        "product_id": w.cleaning.id,
                        "quantity": 1,
                    }
                ],
            )
        )
        share(w, w.dealer_a, "work_order", READ)
        share(w, w.dealer_a, "request", READ)
        assert self._start(w).status_code == 200

        def sign():
            report = services.create_appointment_report(
                appointment_id=w.a1.pk, actor_user_id=w.tara.id
            )
            services.sign_as_technician(
                report_id=report.pk, actor_user_id=w.tara.id, signature=_signature()
            )
            return report

        report = _tenant_rows(sign)
        response = _as(w.tara).post(
            f"{w.sv}/appointment-reports/{report.pk}/sign/",
            {
                "signer": "customer",
                "customer_name": "Priya",
                "signature": SIGNATURE,
            },
            format="json",
        )
        assert response.status_code == 200, response.content
        assert WorkOrder.all_territories.get(pk=w.wo1.pk).status == WorkOrderStatus.COMPLETED
        assert ServiceRequest.all_territories.get(pk=w.req.pk).status == RequestStatus.COMPLETED

    def test_reopening_a_shared_report_reopens_a_visit_out_of_sight(self, w):
        def sign_r2():
            services.sign_as_technician(
                report_id=w.r2.pk, actor_user_id=w.dev.id, signature=_signature()
            )
            services.sign_as_customer(
                report_id=w.r2.pk,
                actor_user_id=w.dev.id,
                customer_name="Priya",
                signature=_signature(),
            )

        _tenant_rows(sign_r2)
        assert WorkOrder.all_territories.get(pk=w.wo2.pk).status == WorkOrderStatus.COMPLETED
        share(w, w.dealer_a, "service_report", READ_WRITE)
        share(w, w.dealer_a, "service_appointment", READ)  # the visit: read only
        share(w, w.dealer_a, "work_order", READ)  # the job: read only
        response = _as(w.lata).post(
            f"{w.sv}/appointment-reports/{w.r2.pk}/reopen/", {"reason": "Wrong part"}, format="json"
        )
        assert response.status_code == 200, response.content
        assert ServiceAppointment.all_territories.get(pk=w.a2.pk).status == (
            AppointmentStatus.IN_PROGRESS
        )
        assert WorkOrder.all_territories.get(pk=w.wo2.pk).status == WorkOrderStatus.IN_PROGRESS

    def test_removing_a_line_lets_a_cancelled_visit_seen_read_only_go(self, w):
        def cancelled_visit():
            visit = services.create_appointment(
                organization=w.org,
                work_order_id=w.wo1.pk,
                actor_user_id=w.bina.id,
                line_ids=[w.wo1_lines["Filter replacement"].id],
                **w.when,
            )  # unassigned: filed at Dealer A, the work order's territory
            services.set_appointment_status(
                appointment_id=visit.pk,
                actor_user_id=w.bina.id,
                status=AppointmentStatus.CANCELLED,
                reason="Customer away",
            )
            return visit

        visit = _tenant_rows(cancelled_visit)
        share(w, w.dealer_a, "work_order", READ_WRITE)
        share(w, w.dealer_a, "service_appointment", READ)
        keep = w.wo1_lines["Membrane cleaning"]
        response = _as(w.lata).patch(
            f"{w.sv}/work-orders/{w.wo1.pk}/",
            {"items": [{"id": str(keep.pk), "product_id": str(w.cleaning.pk), "quantity": 1}]},
            format="json",
        )
        assert response.status_code == 200, response.content
        assert not ServiceAppointmentLine.all_territories.filter(appointment=visit).exists()

    def test_cancelling_a_shared_work_order_moves_its_request_shared_read_only(self, w):
        def a_job():
            req = services.create_request(
                territory_id=w.dealer_a.pk,
                actor_user_id=w.bina.id,
                customer_id=w.wo2.customer_id,
                summary="Leak",
            )
            job = services.convert_request_to_work_order(
                request_id=req.pk,
                actor_user_id=w.bina.id,
                items=[{"product_id": w.cleaning.id, "quantity": 1}],
            )
            return req, job

        req, job = _tenant_rows(a_job)
        share(w, w.dealer_a, "work_order", READ_WRITE)
        share(w, w.dealer_a, "request", READ)  # the request: read only
        response = _as(w.lata).post(
            f"{w.sv}/work-orders/{job.pk}/status/",
            {"status": "CANCELLED", "reason": "Customer sold the plant"},
            format="json",
        )
        assert response.status_code == 200, response.content
        assert ServiceRequest.all_territories.get(pk=req.pk).status == RequestStatus.NEW


class TestHiddenRecordsAreNotNamed:
    def test_a_visit_the_caller_cannot_see_is_not_named(self, w):
        share(w, w.dealer_a, "work_order", READ_WRITE)
        filter_line = w.wo1_lines["Filter replacement"]
        response = _as(w.lata).patch(
            f"{w.sv}/work-orders/{w.wo1.pk}/",
            {
                "items": [
                    {
                        "id": str(filter_line.pk),
                        "product_id": str(w.filter_service.pk),
                        "quantity": 1,
                    }
                ]
            },
            format="json",
        )
        # Membrane cleaning is on Tara's visit, which Lata (her peer) does not see.
        assert response.status_code == 409, response.content
        assert w.a1.sa_no not in str(response.json())
        assert "another appointment" in response.json()["detail"]

    def test_a_visit_the_caller_sees_is_named(self, w):
        filter_line = w.wo1_lines["Filter replacement"]
        response = _as(w.bina).patch(
            f"{w.sv}/work-orders/{w.wo1.pk}/",
            {
                "items": [
                    {
                        "id": str(filter_line.pk),
                        "product_id": str(w.filter_service.pk),
                        "quantity": 1,
                    }
                ]
            },
            format="json",
        )
        assert response.status_code == 409, response.content
        assert w.a1.sa_no in response.json()["detail"]


class TestAPurchaseOrderSharedReadWrite:
    def test_is_edited_keeping_a_vendor_the_editor_cannot_see(self, w):
        share(w, w.dealer_a, "purchase_order", READ_WRITE)
        response = _as(w.lata).patch(
            f"{w.po_base}/{w.po.pk}/",
            {"vendor_id": str(w.vendor.pk), "notes": "Deliver Monday"},
            format="json",
        )
        assert response.status_code == 200, response.content
        assert PurchaseOrder.all_territories.get(pk=w.po.pk).notes == "Deliver Monday"

    def test_but_another_vendor_must_be_one_they_can_see(self, w):
        share(w, w.dealer_a, "purchase_order", READ_WRITE)
        other = _tenant_rows(
            lambda: purchase.create_vendor(
                territory_id=w.dealer_a.pk, actor_user_id=w.bina.id, data={"name": "Valves Ltd"}
            )
        )
        response = _as(w.lata).patch(
            f"{w.po_base}/{w.po.pk}/", {"vendor_id": str(other.pk)}, format="json"
        )
        assert response.status_code == 404, response.content

    def test_read_only_is_not_changed(self, w):
        share(w, w.dealer_a, "purchase_order", READ)
        response = _as(w.lata).patch(f"{w.po_base}/{w.po.pk}/", {"notes": "No"}, format="json")
        assert response.status_code == 404, response.content


class TestTheSecondLock:
    """A line goes with an edit of its parent; a record with a switch of its own does not."""

    def _as_lata(self, w, section):
        return (
            territory_scope(frozenset({w.branch_a.pk})),
            people_scope(frozenset({w.lata.id})),
            sharing_scope({section: {w.dealer_a.pk: 2}}, SHARE_WRITE),
        )

    def test_a_work_order_line_goes_at_read_write_the_work_order_does_not(self, w):
        job = _tenant_rows(
            lambda: services.create_work_order(
                territory_id=w.dealer_a.pk,
                actor_user_id=w.bina.id,
                customer_id=w.wo2.customer_id,
                summary="No visits yet",
                items=[{"product_id": w.cleaning.id, "quantity": 1}],
            )
        )
        line = WorkOrderItem.all_territories.get(work_order=job)
        a, b, c = self._as_lata(w, "work_order")
        with a, b, c:
            line.delete()
            with pytest.raises(SharedRecordReadOnlyError):
                WorkOrder.all_territories.get(pk=job.pk).delete()

    def test_a_report_has_its_own_switch_so_is_no_line(self, w):
        a, b, c = self._as_lata(w, "service_report")
        with a, b, c, pytest.raises(SharedRecordReadOnlyError):
            w.r2.delete()

    def test_a_purchase_orders_lines_are_replaced_at_read_write(self, w):
        share(w, w.dealer_a, "purchase_order", READ_WRITE)
        response = _as(w.lata).patch(
            f"{w.po_base}/{w.po.pk}/",
            {
                "vendor_id": str(w.vendor.pk),
                "items": [{"item_name": "Valve", "quantity": 2, "rate": "50.00"}],
            },
            format="json",
        )
        assert response.status_code == 200, response.content
        lines = PurchaseOrderItem.all_territories.filter(purchase_order=w.po)
        assert [line.item_name for line in lines] == ["Valve"]
