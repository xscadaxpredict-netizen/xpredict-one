"""
SERVICE REPORTS, after Zoho FSM (the owner, 2026-12-08), step 1: the record
and its rules. Services only.

Pinned here:
- ONE per service appointment, made only while the visit is IN PROGRESS;
  numbered SR/<code>/<FY>/<NNNN>, filed where the appointment lives; its lines
  start as THE APPOINTMENT'S SERVICES and THE WORK ORDER'S PARTS;
- the technician ADDS AND DELETES lines (active items, quantity >= 1; a copied
  line with no item keeps its name) -- and THE WORK ORDER NEVER CHANGES;
- THE TECHNICIAN SIGNS FIRST; any change afterwards clears that signature and
  kills the sign link (a signature vouches for what it saw);
- THE CUSTOMER'S SIGNATURE -- on the device or through the link -- LOCKS THE
  REPORT AND COMPLETES THE APPOINTMENT (and the work order follows); a visit is
  never completed by hand, and a signed one is never taken back by hand;
- the SIGN LINK: seven days, single use, a new one kills the old, and an
  unknown / expired / used one is simply not found;
- REOPEN needs a reason, clears both signatures, and takes the appointment
  (and a completed work order) back;
- signatures and photos are stored PRIVATELY, under the organisation.

And (the owner, 2026-12-09):
- a report is SEEN LIKE ITS VISIT: by who booked it, its technician, and the
  people above either -- another technician does not see it;
- ONLY THE VISIT'S OWN TECHNICIAN signs as the technician and hands the device
  to the customer; the SIGN LINK is sent by the technician or somebody above;
- A SERVICE NOT ON THE SIGNED REPORT WAS NOT DONE (Q126 (c)): signing takes it
  off the visit, so the work order waits for another visit to do it.
"""

from __future__ import annotations

import datetime

import pytest
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone

from conftest import TEST_TENANT_ALIAS
from products.dms.sales.models import ItemType, ProductCatalog
from products.sms.site_services import services
from products.sms.site_services.models import (
    AppointmentReport,
    AppointmentStatus,
    ReportState,
    ServiceAppointment,
    SignedVia,
    WorkOrderItem,
    WorkOrderStatus,
)
from products.sms.site_services.selectors import list_appointment_reports
from products.sms.site_services.tests.test_appointments import (  # noqa: F401 -- fixtures
    _book,
    job,
)
from products.sms.site_services.tests.test_requests import (  # noqa: F401 -- fixtures
    ME,
    TODAY,
    tenant,
    world,
)
from shared.base_models import people_scope
from shared.exceptions import (
    AuthorizationError,
    ConflictError,
    InvalidInputError,
    NotFoundError,
)

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


PNG = b"\x89PNG\r\n\x1a\n-a-signature"


def _signature(name="signature.png") -> ContentFile:
    return ContentFile(PNG, name=name)


def _started(job, lines=("cleaning", "filter")):  # noqa: F811
    appointment = _book(job, lines=lines)
    services.set_appointment_status(
        appointment_id=appointment.id, actor_user_id=ME, status=AppointmentStatus.IN_PROGRESS
    )
    return appointment


def _report(job, **kwargs):  # noqa: F811
    appointment = _started(job, **kwargs)
    return services.create_appointment_report(appointment_id=appointment.id, actor_user_id=ME)


def _lines(report) -> list[tuple[str, str, int]]:
    return [
        (line.item_name, line.line_type, line.quantity)
        for line in report.items.all().order_by("position")
    ]


def _appointment(report) -> ServiceAppointment:
    return ServiceAppointment.all_territories.get(id=report.appointment_id)


def _technician(report):
    """The visit's own technician: the only one who signs (2026-12-09)."""
    return _appointment(report).technician_user_id


def _tech_signs(report):
    return services.sign_as_technician(
        report_id=report.id, actor_user_id=_technician(report), signature=_signature()
    )


def _customer_signs(report, name="Priya"):
    return services.sign_as_customer(
        report_id=report.id,
        actor_user_id=_technician(report),
        customer_name=name,
        signature=_signature(),
    )


class TestMakingOne:
    def test_from_a_visit_in_progress_with_its_services_and_the_work_orders_parts(
        self, job  # noqa: F811
    ):
        report = _report(job)
        assert report.sr_no.startswith("SR/PNY/")
        assert report.territory_id == _appointment(report).territory_id
        assert report.status == ReportState.DRAFT
        assert _lines(report) == [
            ("Membrane cleaning", "SERVICE", 1),
            ("Filter replacement", "SERVICE", 1),
            ("Filter cartridge", "PART", 2),
        ]

    def test_only_while_in_progress_and_only_one(self, job):  # noqa: F811
        scheduled = _book(job)
        with pytest.raises(ConflictError, match="visit in progress"):
            services.create_appointment_report(appointment_id=scheduled.id, actor_user_id=ME)
        report = _report(job, lines=("filter",))
        with pytest.raises(ConflictError, match="already has service report"):
            services.create_appointment_report(
                appointment_id=report.appointment_id, actor_user_id=ME
            )

    def test_a_started_appointment_with_a_report_is_not_deleted(self, job):  # noqa: F811
        report = _report(job)
        appointment = _appointment(report)
        services.set_appointment_status(
            appointment_id=appointment.id,
            actor_user_id=ME,
            status=AppointmentStatus.CANCELLED,
            reason="Rain",
        )
        services.set_appointment_status(
            appointment_id=appointment.id, actor_user_id=ME, status=AppointmentStatus.SCHEDULED
        )
        with pytest.raises(ConflictError, match="has service report"):
            services.delete_appointment(appointment_id=appointment.id, actor_user_id=ME)


class TestTheLines:
    def test_added_and_deleted_and_the_work_order_never_changes(self, job):  # noqa: F811
        report = _report(job)
        before = list(
            WorkOrderItem.all_territories.filter(work_order=job["work_order"]).values_list(
                "item_name", "quantity"
            )
        )
        membrane = ProductCatalog.all_territories.create(
            shared=True,
            name="Membrane", item_type=ItemType.GOODS, base_price=1
        )
        kept = report.items.get(item_name="Membrane cleaning")
        services.update_appointment_report(
            report_id=report.id,
            actor_user_id=ME,
            findings="Membrane fouled",
            items=[
                {"id": str(kept.id), "product_id": str(kept.product_id), "quantity": 1},
                {"product_id": str(membrane.id), "quantity": 1, "description": "Replaced"},
            ],
        )
        report.refresh_from_db()
        assert report.findings == "Membrane fouled"
        assert _lines(report) == [("Membrane cleaning", "SERVICE", 1), ("Membrane", "PART", 1)]
        after = list(
            WorkOrderItem.all_territories.filter(work_order=job["work_order"]).values_list(
                "item_name", "quantity"
            )
        )
        assert after == before

    def test_every_new_line_is_an_active_item_and_a_copied_one_keeps_its_name(
        self, job  # noqa: F811
    ):
        report = _report(job, lines=("filter",))
        with pytest.raises(InvalidInputError, match="pick an item"):
            services.update_appointment_report(
                report_id=report.id, actor_user_id=ME, items=[{"quantity": 1}]
            )
        retired = ProductCatalog.all_territories.create(
            shared=True,
            name="Old kit", item_type=ItemType.GOODS, base_price=1, is_active=False
        )
        with pytest.raises(InvalidInputError, match="no longer exists"):
            services.update_appointment_report(
                report_id=report.id,
                actor_user_id=ME,
                items=[{"product_id": str(retired.id), "quantity": 1}],
            )
        with pytest.raises(InvalidInputError, match="at least 1"):
            services.update_appointment_report(
                report_id=report.id,
                actor_user_id=ME,
                items=[{"product_id": str(job["items"][0].id), "quantity": 0}],
            )
        # A line copied from an old work order line with no item keeps its name.
        copied = report.items.first()
        copied.product = None
        copied.save()
        services.update_appointment_report(
            report_id=report.id,
            actor_user_id=ME,
            items=[{"id": str(copied.id), "quantity": 3}],
        )
        assert _lines(report) == [("Filter replacement", "SERVICE", 3)]


class TestSigning:
    def test_the_technician_first_then_the_customer_which_completes_the_visit(
        self, job  # noqa: F811
    ):
        report = _report(job)
        with pytest.raises(ConflictError, match="technician signs"):
            _customer_signs(report)

        _tech_signs(report)
        with pytest.raises(InvalidInputError, match="name of the person"):
            _customer_signs(report, name=" ")
        signed = _customer_signs(report)

        assert signed.status == ReportState.SIGNED
        assert (signed.customer_name, signed.customer_signed_via) == ("Priya", SignedVia.DEVICE)
        assert _appointment(report).status == AppointmentStatus.COMPLETED
        # Every service of the work order was done on this visit: the job is
        # done too (its part needs no appointment).
        job["work_order"].refresh_from_db()
        assert job["work_order"].status == WorkOrderStatus.COMPLETED
        with pytest.raises(ConflictError, match="is signed"):
            services.update_appointment_report(report_id=report.id, actor_user_id=ME, remarks="x")

    def test_nothing_to_sign_without_a_line(self, job):  # noqa: F811
        report = _report(job)
        services.update_appointment_report(report_id=report.id, actor_user_id=ME, items=[])
        with pytest.raises(InvalidInputError, match="no services or parts"):
            _tech_signs(report)

    def test_a_change_after_the_technician_signed_clears_it(self, job):  # noqa: F811
        report = _report(job)
        _tech_signs(report)
        services.issue_sign_link(report_id=report.id, actor_user_id=ME)
        services.update_appointment_report(report_id=report.id, actor_user_id=ME, remarks="More")
        report.refresh_from_db()
        assert not report.technician_signature and report.sign_token is None
        with pytest.raises(ConflictError, match="technician signs"):
            _customer_signs(report)

    def test_a_visit_is_never_completed_or_reopened_by_hand(self, job):  # noqa: F811
        report = _report(job)
        with pytest.raises(ConflictError, match="completed by signing"):
            services.set_appointment_status(
                appointment_id=report.appointment_id,
                actor_user_id=ME,
                status=AppointmentStatus.COMPLETED,
            )
        _tech_signs(report)
        _customer_signs(report)
        with pytest.raises(ConflictError, match="Reopen the report"):
            services.set_appointment_status(
                appointment_id=report.appointment_id,
                actor_user_id=ME,
                status=AppointmentStatus.IN_PROGRESS,
            )

    def test_signatures_are_private_and_under_the_organisation(self, job):  # noqa: F811
        report = _tech_signs(_report(job))
        name = report.technician_signature.name
        assert name.startswith(f"{TEST_TENANT_ALIAS}/service-reports/{report.id}/")
        assert name.endswith(".png") and "signature" not in name  # the original name is not kept
        path = report.technician_signature.path
        assert str(path).startswith(str(settings.PRIVATE_MEDIA_ROOT))
        assert not str(path).startswith(str(settings.MEDIA_ROOT))
        with pytest.raises(ValueError):
            report.technician_signature.url  # noqa: B018 -- no public address

    def test_a_private_file_with_no_organisation_bound_is_refused(self):
        from config.private_files import TenantContextMissingForFileError, tenant_file_path
        from config.routers import current_tenant_db

        token = current_tenant_db.set(None)
        try:
            with pytest.raises(TenantContextMissingForFileError):
                tenant_file_path("service-reports", filename="signature.png")
        finally:
            current_tenant_db.reset(token)


class TestTheSignLink:
    def test_seven_days_single_use_and_a_new_one_kills_the_old(self, job):  # noqa: F811
        report = _report(job)
        with pytest.raises(ConflictError, match="before a sign link"):
            services.issue_sign_link(report_id=report.id, actor_user_id=ME)
        _tech_signs(report)
        first = services.issue_sign_link(report_id=report.id, actor_user_id=ME).sign_token
        second = services.issue_sign_link(report_id=report.id, actor_user_id=ME)
        assert second.sign_token != first
        assert second.sign_token_expires_at - timezone.now() > datetime.timedelta(days=6)
        with pytest.raises(NotFoundError):
            services.report_for_sign_token(first)

        signed = services.sign_by_link(
            token=second.sign_token, customer_name="Priya", signature=_signature()
        )
        assert signed.customer_signed_via == SignedVia.LINK
        assert _appointment(report).status == AppointmentStatus.COMPLETED
        with pytest.raises(NotFoundError):
            services.report_for_sign_token(second.sign_token)

    def test_signing_on_the_device_kills_the_link(self, job):  # noqa: F811
        report = _tech_signs(_report(job))
        services.issue_sign_link(report_id=report.id, actor_user_id=ME)
        signed = _customer_signs(report)
        assert signed.sign_token is None and signed.sign_token_expires_at is None

    def test_a_link_never_opens_a_signed_report(self, job):  # noqa: F811
        # Belt and braces: even if a token were left on a signed report, the
        # link opens drafts only.
        report = _tech_signs(_report(job))
        token = services.issue_sign_link(report_id=report.id, actor_user_id=ME).sign_token
        AppointmentReport.all_territories.filter(id=report.id).update(status=ReportState.SIGNED)
        with pytest.raises(NotFoundError):
            services.report_for_sign_token(token)

    def test_an_expired_or_nonsense_link_is_not_found(self, job):  # noqa: F811
        report = _tech_signs(_report(job))
        token = services.issue_sign_link(report_id=report.id, actor_user_id=ME).sign_token
        AppointmentReport.all_territories.filter(id=report.id).update(
            sign_token_expires_at=timezone.now() - datetime.timedelta(minutes=1)
        )
        for bad in (token, "not-a-token"):
            with pytest.raises(NotFoundError):
                services.sign_by_link(token=bad, customer_name="Priya", signature=_signature())


class TestReopening:
    def test_needs_a_reason_clears_both_signatures_and_takes_the_visit_back(
        self, job  # noqa: F811
    ):
        report = _report(job)
        _tech_signs(report)
        _customer_signs(report)
        with pytest.raises(InvalidInputError, match="Say why"):
            services.reopen_appointment_report(report_id=report.id, actor_user_id=ME, reason="")
        reopened = services.reopen_appointment_report(
            report_id=report.id, actor_user_id=ME, reason="Wrong part recorded"
        )
        assert reopened.status == ReportState.DRAFT
        assert not reopened.technician_signature and not reopened.customer_signature
        assert reopened.customer_name == ""
        assert _appointment(report).status == AppointmentStatus.IN_PROGRESS
        assert reopened.history[-1]["reason"] == "Wrong part recorded"
        with pytest.raises(ConflictError, match="is a draft"):
            services.reopen_appointment_report(report_id=report.id, actor_user_id=ME, reason="x")

    def test_signing_again_completes_it_again(self, job):  # noqa: F811
        report = _report(job)
        _tech_signs(report)
        _customer_signs(report)
        services.reopen_appointment_report(report_id=report.id, actor_user_id=ME, reason="Redo")
        _tech_signs(report)
        _customer_signs(report, name="Ravi")
        assert _appointment(report).status == AppointmentStatus.COMPLETED


class TestPhotos:
    def test_added_and_removed_on_a_draft_privately(self, job):  # noqa: F811
        report = _report(job)
        photo = services.add_report_photo(
            report_id=report.id,
            actor_user_id=ME,
            file=_signature("plant.jpg"),
            caption="Before",
        )
        assert photo.file.name.startswith(f"{TEST_TENANT_ALIAS}/service-reports/{report.id}/")
        # The BYTES decide what it is: PNG bytes named .jpg are stored as .png.
        assert photo.file.name.endswith(".png")
        path = photo.file.path
        services.delete_report_photo(report_id=report.id, photo_id=photo.id, actor_user_id=ME)
        assert not report.photos.exists()
        import os

        assert not os.path.exists(path)

    def test_only_a_picture_is_taken_whatever_its_name_says(self, job):  # noqa: F811
        report = _report(job)
        page = ContentFile(b"<html><script>alert(1)</script></html>", name="photo.png")
        with pytest.raises(InvalidInputError, match="must be a picture"):
            services.add_report_photo(report_id=report.id, actor_user_id=ME, file=page)
        with pytest.raises(InvalidInputError, match="must be a picture"):
            services.sign_as_technician(
                report_id=report.id, actor_user_id=_technician(report), signature=page
            )
        jpeg = ContentFile(b"\xff\xd8\xff\xe0-a-photo", name="photo.png")
        photo = services.add_report_photo(report_id=report.id, actor_user_id=ME, file=jpeg)
        assert photo.file.name.endswith(".jpg")

    def test_too_large_is_refused(self, job):  # noqa: F811
        report = _report(job)
        huge = ContentFile(PNG + b"0" * services.SIGNATURE_MAX_BYTES, name="sig.png")
        with pytest.raises(InvalidInputError, match="too large"):
            services.sign_as_technician(
                report_id=report.id, actor_user_id=_technician(report), signature=huge
            )


class TestLongOrganisationNames:
    def test_a_report_file_fits_with_the_longest_organisation_name(self):
        """
        The stored path carries the tenant's database name (up to 64), the report
        id and a random name: about 155 characters. Django's default of 100 made
        a long-named organisation's signature a 500 (found in the browser).
        """
        from config.routers import current_tenant_db
        from products.sms.site_services.models import (
            AppointmentReportPhoto,
            _report_file_path,
        )

        report = AppointmentReport(id="0" * 32)
        token = current_tenant_db.set("x" * 64)
        try:
            path = _report_file_path(report, "a-long-original-name-of-a-signature.jpeg")
        finally:
            current_tenant_db.reset(token)
        for field in (
            AppointmentReport._meta.get_field("technician_signature"),
            AppointmentReport._meta.get_field("customer_signature"),
            AppointmentReportPhoto._meta.get_field("file"),
        ):
            assert len(path) <= field.max_length, field.name


class TestWhoSeesAndSigns:
    def test_a_report_is_seen_like_its_visit(self, job):  # noqa: F811
        report = _report(job)
        # Who booked it (ME), its technician, and somebody above the technician.
        for people in ({ME}, {job["tech_here"].id}, {job["hq"].id, job["tech_here"].id}):
            with people_scope(frozenset(people)):
                assert [r.id for r in list_appointment_reports()] == [report.id]
        # Another technician at the same place sees nothing, and cannot touch it.
        with people_scope(frozenset({job["tech_branch"].id})):
            assert list(list_appointment_reports()) == []
            with pytest.raises(NotFoundError):
                services.update_appointment_report(
                    report_id=report.id, actor_user_id=job["tech_branch"].id, remarks="x"
                )

    def test_only_the_visits_technician_signs_or_hands_over_the_device(self, job):  # noqa: F811
        report = _report(job)
        # The owner (everybody's records) and the one who booked it still may not.
        for somebody in (ME, job["hq"].id):
            with pytest.raises(AuthorizationError, match="Only the technician"):
                services.sign_as_technician(
                    report_id=report.id, actor_user_id=somebody, signature=_signature()
                )
        _tech_signs(report)
        with pytest.raises(AuthorizationError, match="Only the technician"):
            services.sign_as_customer(
                report_id=report.id,
                actor_user_id=ME,
                customer_name="Priya",
                signature=_signature(),
            )
        assert _appointment(report).status == AppointmentStatus.IN_PROGRESS

    def test_the_sign_link_is_sent_by_the_technician_or_somebody_above(self, job):  # noqa: F811
        report = _report(job)
        _tech_signs(report)
        tech, hq = job["tech_here"].id, job["hq"].id
        # Booked it, sees it, but is not above the technician.
        with people_scope(frozenset({ME})), pytest.raises(AuthorizationError, match="above"):
            services.issue_sign_link(report_id=report.id, actor_user_id=ME)
        with people_scope(frozenset({tech})):
            assert services.issue_sign_link(report_id=report.id, actor_user_id=tech).sign_token
        with people_scope(frozenset({hq, tech})):
            assert services.issue_sign_link(report_id=report.id, actor_user_id=hq).sign_token


class TestAServiceNotDone:
    def test_signing_takes_it_off_the_visit_and_the_work_order_waits(self, job):  # noqa: F811
        report = _report(job)
        kept = [line for line in report.items.all() if line.item_name != "Membrane cleaning"]
        services.update_appointment_report(
            report_id=report.id,
            actor_user_id=ME,
            items=[
                {"id": str(line.id), "product_id": str(line.product_id), "quantity": 1}
                for line in kept
            ],
        )
        _tech_signs(report)
        _customer_signs(report)

        visit = _appointment(report)
        assert visit.status == AppointmentStatus.COMPLETED
        assert [link.work_order_item.item_name for link in visit.lines.all()] == [
            "Filter replacement"
        ]
        assert any(
            "Taken off" in entry.get("reason", "") and "Membrane cleaning" in entry["reason"]
            for entry in visit.history
        )
        job["work_order"].refresh_from_db()
        assert job["work_order"].status == WorkOrderStatus.IN_PROGRESS

        # It is free again: another visit does it, and then the job is done.
        second = _report(job, lines=("cleaning",))
        _tech_signs(second)
        _customer_signs(second)
        job["work_order"].refresh_from_db()
        assert job["work_order"].status == WorkOrderStatus.COMPLETED

    def test_one_report_line_answers_for_one_booked_service(self, job):  # noqa: F811
        _cleaning, filter_service, _cartridge = job["items"]
        work_order = services.create_work_order(
            territory_id=job["here"].id,
            actor_user_id=ME,
            summary="Two filters",
            customer_id=job["narang"].id,
            items=[
                {"product_id": filter_service.id, "quantity": 1},
                {"product_id": filter_service.id, "quantity": 1},
            ],
        )
        lines = list(work_order.items.all().order_by("created_at"))
        appointment = _book(
            {**job, "work_order": work_order, "one": lines[0], "two": lines[1]},
            lines=("one", "two"),
        )
        services.set_appointment_status(
            appointment_id=appointment.id, actor_user_id=ME, status=AppointmentStatus.IN_PROGRESS
        )
        report = services.create_appointment_report(
            appointment_id=appointment.id, actor_user_id=ME
        )
        first = report.items.order_by("position").first()
        services.update_appointment_report(
            report_id=report.id,
            actor_user_id=ME,
            items=[{"id": str(first.id), "product_id": str(filter_service.id), "quantity": 1}],
        )
        _tech_signs(report)
        _customer_signs(report)
        assert _appointment(report).lines.count() == 1
        work_order.refresh_from_db()
        assert work_order.status == WorkOrderStatus.IN_PROGRESS


class TestTheReportsOwner:
    def test_its_own_owner_sees_it_as_well_as_the_visits_people(self, job):  # noqa: F811
        """2026-12-09: a report has an owner of its own and is still seen like its visit."""
        report = _report(job)
        stranger = job["tech_branch"].id
        with people_scope(frozenset({stranger})):
            assert list(list_appointment_reports()) == []
        AppointmentReport.all_territories.filter(id=report.id).update(owner_user_id=stranger)
        with people_scope(frozenset({stranger})):
            assert [r.id for r in list_appointment_reports()] == [report.id]
