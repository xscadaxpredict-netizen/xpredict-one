"""
SERVICE APPOINTMENTS (the owner, 2026-12-03): one visit by one technician to do
some or all of a work order's SERVICE lines.

- The technician is somebody with DMS at the work order's territory OR UNDER
  IT (never above, never another dealer); the appointment is filed at their
  place, so they -- and everybody above them -- see it.
- Each service line is on one appointment at a time; parts never are.
- Scheduled -> In Progress -> Completed, or Cancelled with a reason; starting
  one moves a New work order to In Progress.
- The work order is completed or cancelled by hand, but not while an
  appointment is open, and completed only when every service was done.
- Editing the work order keeps its lines, so booked services stay booked.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest
from django.core.files.base import ContentFile

from conftest import TEST_TENANT_ALIAS, run_app_at
from core.accounts.models import User
from core.organizations.models import (
    Membership,
    MembershipStatus,
    Organization,
    Territory,
)
from core.organizations.selectors import people_for_territory
from core.organizations.services import add_territory, close_territory, grant_app_access
from core.permissions.models import AppCode, Role
from products.shared.dates import quote_today
from products.shared.models import ItemType, ProductCatalog
from products.sms.site_services import services
from products.sms.site_services.models import (
    AppointmentReport,
    AppointmentStatus,
    ServiceAppointment,
    WorkOrder,
    WorkOrderStatus,
)
from products.sms.site_services.tests.test_requests import (  # noqa: F401 -- fixtures
    ME,
    tenant,
    world,
)
from shared.base_models import people_scope, territory_scope
from shared.exceptions import ConflictError, InvalidInputError, NotFoundError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

TOMORROW = quote_today() + datetime.timedelta(days=1)
IN_THREE_DAYS = quote_today() + datetime.timedelta(days=3)
NINE, ELEVEN, ONE_PM = datetime.time(9, 0), datetime.time(11, 0), datetime.time(13, 0)


@pytest.fixture
def job(world):  # noqa: F811
    """
    The request world, plus a branch under Peenya Dealer, four people with
    DMS -- at the dealer, at its branch, at Hosur, at the head office -- and a
    work order with two services and a part.
    """
    org = Organization.objects.get(slug="requests-org")
    head_office = Territory.objects.root_for(org)
    branch = add_territory(
        organization=org,
        kind="branch",
        name="Peenya Branch",
        parent_id=world["here"].id,
        code="PNYB",
    )

    def person(email, place):
        user = User.objects.create_user(
            email=email, password="x-Strong-pass-1", first_name=email[:4]
        )
        membership = Membership.objects.create(
            user=user, organization=org, status=MembershipStatus.ACTIVE
        )
        run_app_at(AppCode.SMS, place)
        grant_app_access(
            membership=membership,
            app=AppCode.SMS,
            role=Role.objects.get(code="sms.admin"),
            territories=[place],
        )
        return user

    cleaning = ProductCatalog.all_territories.create(
        shared=True,
        name="Membrane cleaning", item_type=ItemType.SERVICE, base_price=Decimal("2000")
    )
    filter_service = ProductCatalog.all_territories.create(
        shared=True,
        name="Filter replacement", item_type=ItemType.SERVICE, base_price=Decimal("800")
    )
    cartridge = ProductCatalog.all_territories.create(
        shared=True,
        name="Filter cartridge", item_type=ItemType.GOODS, base_price=Decimal("450")
    )
    work_order = services.create_work_order(
        territory_id=world["here"].id,
        actor_user_id=ME,
        summary="Quarterly service",
        customer_id=world["narang"].id,
        items=[
            {"product_id": cleaning.id, "quantity": 1},
            {"product_id": filter_service.id, "quantity": 1},
            {"product_id": cartridge.id, "quantity": 2},
        ],
    )
    lines = {line.item_name: line for line in work_order.items.all()}
    return {
        **world,
        "org": org,
        "head_office": head_office,
        "branch": branch,
        "tech_here": person("ravi@pny.test", world["here"]),
        "tech_branch": person("kiru@pnyb.test", branch),
        "tech_hosur": person("sure@hsr.test", world["elsewhere"]),
        "hq": person("asha@hq.test", head_office),
        "work_order": work_order,
        "cleaning": lines["Membrane cleaning"],
        "filter": lines["Filter replacement"],
        "cartridge": lines["Filter cartridge"],
        "items": (cleaning, filter_service, cartridge),
    }


def _book(job, technician="tech_here", lines=("cleaning",), **overrides) -> ServiceAppointment:
    data = {
        "organization": job["org"],
        "work_order_id": job["work_order"].id,
        "actor_user_id": ME,
        "technician_user_id": job[technician].id,
        "line_ids": [job[name].id for name in lines],
        "scheduled_date": TOMORROW,
        "start_time": NINE,
        "end_time": ELEVEN,
    }
    data.update(overrides)
    return services.create_appointment(**data)


def _signature() -> ContentFile:
    return ContentFile(b"\x89PNG\r\n\x1a\n-a-signature", name="signature.png")


def _move(appointment, status, reason=""):
    """
    Move an appointment as a person would. A VISIT IS COMPLETED BY SIGNING ITS
    SERVICE REPORT (the owner, 2026-12-08), so "complete" writes and signs the
    report, and taking a completed one back REOPENS that report.
    """
    current = ServiceAppointment.all_territories.get(id=appointment.id)
    if status == AppointmentStatus.COMPLETED:
        report = AppointmentReport.all_territories.filter(appointment=current).first()
        if report is None:
            report = services.create_appointment_report(
                appointment_id=current.id, actor_user_id=ME
            )
        # Only the visit's own technician signs (2026-12-09).
        technician = current.technician_user_id
        services.sign_as_technician(
            report_id=report.id, actor_user_id=technician, signature=_signature()
        )
        services.sign_as_customer(
            report_id=report.id,
            actor_user_id=technician,
            customer_name="Narang",
            signature=_signature(),
        )
        return ServiceAppointment.all_territories.get(id=current.id)
    if status == AppointmentStatus.IN_PROGRESS and current.status == AppointmentStatus.COMPLETED:
        report = AppointmentReport.all_territories.get(appointment=current)
        services.reopen_appointment_report(
            report_id=report.id, actor_user_id=ME, reason=reason or "Taken back"
        )
        return ServiceAppointment.all_territories.get(id=current.id)
    return services.set_appointment_status(
        appointment_id=appointment.id, actor_user_id=ME, status=status, reason=reason
    )


def _services_of(appointment) -> list[str]:
    return sorted(link.work_order_item.item_name for link in appointment.lines.all())


class TestTheTechnician:
    def test_is_offered_from_the_territory_and_everything_under_it(self, job):
        org, here = job["org"], job["here"]
        below = {
            p.user_id
            for p in people_for_territory(
                organization=org, app=AppCode.SMS, territory_id=here.id, include_below=True
            )
        }
        exactly = {
            p.user_id
            for p in people_for_territory(
                organization=org, app=AppCode.SMS, territory_id=here.id
            )
        }
        # Never above (head office) nor another dealer (Hosur).
        assert below == {job["tech_here"].id, job["tech_branch"].id}
        # The old visits keep "exactly there".
        assert exactly == {job["tech_here"].id}

    def test_a_closed_territory_below_adds_nobody(self, job):
        close_territory(territory=job["branch"])
        below = {
            p.user_id
            for p in people_for_territory(
                organization=job["org"],
                app=AppCode.SMS,
                territory_id=job["here"].id,
                include_below=True,
            )
        }
        assert below == {job["tech_here"].id}
        with pytest.raises(InvalidInputError):
            _book(job, technician="tech_branch")

    @pytest.mark.parametrize("who", ["tech_hosur", "hq"])
    def test_from_another_dealer_or_above_is_refused(self, job, who):
        with pytest.raises(InvalidInputError):
            _book(job, technician=who)

    def test_may_be_left_for_later_and_is_filed_at_the_work_orders_territory(self, job):
        # The owner, 2026-12-07 (as Zoho FSM): assigned later.
        appointment = _book(job, technician_user_id=None)
        assert appointment.technician_user_id is None
        assert appointment.territory_id == job["work_order"].territory_id
        assert appointment.sa_no.startswith("SA/PNY/")

    def test_an_unassigned_one_cannot_be_started_until_somebody_is_assigned(self, job):
        appointment = _book(job, technician_user_id=None, lines=("cleaning",))
        with pytest.raises(ConflictError) as refused:
            _move(appointment, AppointmentStatus.IN_PROGRESS)
        assert refused.value.code == "appointment_unassigned"
        job["work_order"].refresh_from_db()
        assert job["work_order"].status == WorkOrderStatus.NEW

        services.update_appointment(
            organization=job["org"],
            appointment_id=appointment.id,
            actor_user_id=ME,
            technician_user_id=job["tech_branch"].id,
        )
        appointment.refresh_from_db()
        # Assigned: it moves to the technician's place, and can start.
        assert appointment.territory_id == job["branch"].id
        assert _move(appointment, AppointmentStatus.IN_PROGRESS).status == "IN_PROGRESS"

    def test_unassigning_takes_it_back_to_the_work_order_only_while_scheduled(self, job):
        appointment = _book(job, technician="tech_branch")
        services.update_appointment(
            organization=job["org"],
            appointment_id=appointment.id,
            actor_user_id=ME,
            technician_user_id=None,
        )
        appointment.refresh_from_db()
        assert (appointment.technician_user_id, appointment.territory_id) == (
            None,
            job["work_order"].territory_id,
        )
        assert {link.territory_id for link in appointment.lines.all()} == {
            job["work_order"].territory_id
        }

        started = _book(job, technician="tech_here", lines=("filter",))
        _move(started, AppointmentStatus.IN_PROGRESS)
        with pytest.raises(ConflictError) as refused:
            services.update_appointment(
                organization=job["org"],
                appointment_id=started.id,
                actor_user_id=ME,
                technician_user_id=None,
            )
        assert refused.value.code == "appointment_needs_technician"

    def test_the_appointment_is_filed_at_their_place_and_numbered_there(self, job):
        at_dealer = _book(job, technician="tech_here")
        at_branch = _book(job, technician="tech_branch", lines=("filter",))
        assert at_dealer.territory_id == job["here"].id
        assert at_branch.territory_id == job["branch"].id
        assert at_dealer.sa_no.startswith("SA/PNY/")
        assert at_branch.sa_no.startswith("SA/PNYB/")
        assert at_dealer.status == AppointmentStatus.SCHEDULED

    def test_they_see_it_the_dealer_sees_it_hosur_does_not(self, job):
        appointment = _book(job, technician="tech_branch")
        branch, here = job["branch"].id, job["here"].id

        with territory_scope(frozenset({branch})), people_scope(
            frozenset({job["tech_branch"].id})
        ):
            assert ServiceAppointment.objects.filter(id=appointment.id).exists()
        with territory_scope(frozenset({here, branch})), people_scope(None):
            assert ServiceAppointment.objects.filter(id=appointment.id).exists()
        with territory_scope(frozenset({job["elsewhere"].id})), people_scope(None):
            assert not ServiceAppointment.objects.filter(id=appointment.id).exists()

    def test_a_new_technician_moves_it_with_its_services(self, job):
        appointment = _book(job, technician="tech_here")
        services.update_appointment(
            organization=job["org"],
            appointment_id=appointment.id,
            actor_user_id=ME,
            technician_user_id=job["tech_branch"].id,
        )
        appointment.refresh_from_db()
        assert appointment.territory_id == job["branch"].id
        assert {link.territory_id for link in appointment.lines.all()} == {job["branch"].id}


class TestItsServices:
    def test_two_appointments_share_one_work_orders_services(self, job):
        # The owner's example: cleaning one day, the filter another.
        first = _book(job, lines=("cleaning",))
        second = _book(job, lines=("filter",), scheduled_date=IN_THREE_DAYS)
        assert _services_of(first) == ["Membrane cleaning"]
        assert _services_of(second) == ["Filter replacement"]

    def test_a_service_is_on_one_appointment_at_a_time(self, job):
        first = _book(job, lines=("cleaning",))
        with pytest.raises(ConflictError, match="already on appointment"):
            _book(job, lines=("cleaning", "filter"))
        # Cancelling lets it go.
        _move(first, AppointmentStatus.CANCELLED, reason="Customer away")
        again = _book(job, lines=("cleaning",))
        assert _services_of(again) == ["Membrane cleaning"]

    def test_parts_are_never_on_an_appointment(self, job):
        with pytest.raises(InvalidInputError, match="is a part"):
            _book(job, lines=("cartridge",))

    def test_at_least_one_service_of_this_work_order(self, job):
        with pytest.raises(InvalidInputError):
            _book(job, lines=())
        other = services.create_work_order(
            territory_id=job["here"].id,
            actor_user_id=ME,
            summary="Another job",
            customer_id=job["narang"].id,
            items=[{"product_id": job["items"][0].id, "quantity": 1}],
        )
        with pytest.raises(InvalidInputError, match="not on"):
            _book(job, line_ids=[other.items.get().id])

    def test_editing_the_work_order_keeps_booked_services(self, job):
        appointment = _book(job, lines=("cleaning",))
        cleaning, filter_service, cartridge = job["items"]
        kept = [
            {"id": job["cleaning"].id, "product_id": cleaning.id, "quantity": 2},
            {"id": job["filter"].id, "product_id": filter_service.id, "quantity": 1},
            {"id": job["cartridge"].id, "product_id": cartridge.id, "quantity": 2},
        ]
        services.update_work_order(
            work_order_id=job["work_order"].id, actor_user_id=ME, items=kept
        )
        job["cleaning"].refresh_from_db()
        assert job["cleaning"].quantity == 2
        assert _services_of(appointment) == ["Membrane cleaning"]

        # A booked service is not removed, and keeps its item.
        with pytest.raises(ConflictError, match="Take it off"):
            services.update_work_order(
                work_order_id=job["work_order"].id, actor_user_id=ME, items=kept[1:]
            )
        swapped = [{**kept[0], "product_id": filter_service.id}, *kept[1:]]
        with pytest.raises(ConflictError, match="cannot change"):
            services.update_work_order(
                work_order_id=job["work_order"].id, actor_user_id=ME, items=swapped
            )

    def test_a_refusal_names_a_visit_only_to_who_may_see_it(self, job):
        # 2026-12-11: somebody who may edit the work order but not see the visit
        # holding its line (the people test) learns that there is one, not its number.
        appointment = _book(job, lines=("cleaning",))
        WorkOrder.all_territories.filter(pk=job["work_order"].pk).update(
            owner_user_id=job["tech_hosur"].id
        )
        _cleaning, filter_service, cartridge = job["items"]
        without_cleaning = [
            {"id": job["filter"].id, "product_id": filter_service.id, "quantity": 1},
            {"id": job["cartridge"].id, "product_id": cartridge.id, "quantity": 2},
        ]

        def refusal(people):
            with territory_scope(None), people_scope(people):
                with pytest.raises(ConflictError) as refused:
                    services.update_work_order(
                        work_order_id=job["work_order"].id,
                        actor_user_id=ME,
                        items=without_cleaning,
                    )
            return refused.value.message

        hidden = refusal(frozenset({job["tech_hosur"].id}))
        assert appointment.sa_no not in hidden
        assert "another appointment" in hidden
        assert appointment.sa_no in refusal(None)

    def test_a_service_only_a_cancelled_appointment_named_can_be_removed(self, job):
        appointment = _book(job, lines=("cleaning",))
        _move(appointment, AppointmentStatus.CANCELLED, reason="Wrong job")
        _, filter_service, _ = job["items"]
        services.update_work_order(
            work_order_id=job["work_order"].id,
            actor_user_id=ME,
            items=[{"id": job["filter"].id, "product_id": filter_service.id, "quantity": 1}],
        )
        assert [line.item_name for line in job["work_order"].items.all()] == ["Filter replacement"]


class TestWhen:
    def test_it_ends_after_it_starts_and_is_not_in_the_past(self, job):
        with pytest.raises(InvalidInputError, match="ends after it starts"):
            _book(job, start_time=ELEVEN, end_time=NINE)
        with pytest.raises(InvalidInputError, match="past"):
            _book(job, scheduled_date=quote_today() - datetime.timedelta(days=1))
        with pytest.raises(InvalidInputError):
            _book(job, start_time=None)

    def test_a_reschedule_is_written_to_its_history(self, job):
        appointment = _book(job)
        services.update_appointment(
            organization=job["org"],
            appointment_id=appointment.id,
            actor_user_id=ME,
            scheduled_date=IN_THREE_DAYS,
            end_time=ONE_PM,
        )
        appointment.refresh_from_db()
        assert appointment.scheduled_date == IN_THREE_DAYS
        assert appointment.history[-1]["reason"].startswith(
            f"Rescheduled from {TOMORROW:%d %b %Y} 09:00-11:00"
        )


class TestStatus:
    def test_starting_one_moves_a_new_work_order_to_in_progress(self, job):
        appointment = _book(job)
        assert job["work_order"].status == WorkOrderStatus.NEW
        _move(appointment, AppointmentStatus.IN_PROGRESS)
        job["work_order"].refresh_from_db()
        assert job["work_order"].status == WorkOrderStatus.IN_PROGRESS
        started = job["work_order"].history[-1]["reason"]
        assert started == f"Appointment {appointment.sa_no} started."

    def test_moves_only_as_allowed_and_cancelling_needs_a_reason(self, job):
        appointment = _book(job)
        with pytest.raises(ConflictError):
            _move(appointment, AppointmentStatus.COMPLETED)  # not started
        with pytest.raises(InvalidInputError):
            _move(appointment, AppointmentStatus.CANCELLED)
        _move(appointment, AppointmentStatus.IN_PROGRESS)
        done = _move(appointment, AppointmentStatus.COMPLETED)
        assert done.completed_at is not None and done.started_at is not None
        assert [entry["to"] for entry in done.history] == ["SCHEDULED", "IN_PROGRESS", "COMPLETED"]

    def test_a_cancelled_one_is_not_taken_back_once_its_service_is_rebooked(self, job):
        first = _book(job, lines=("cleaning",))
        _move(first, AppointmentStatus.CANCELLED, reason="Rain")
        _book(job, lines=("cleaning",))
        with pytest.raises(ConflictError, match="cannot be taken back"):
            _move(first, AppointmentStatus.SCHEDULED)

    def test_a_finished_one_is_read_only_and_only_a_scheduled_one_is_deleted(self, job):
        appointment = _book(job)
        _move(appointment, AppointmentStatus.IN_PROGRESS)
        with pytest.raises(ConflictError):
            services.delete_appointment(appointment_id=appointment.id, actor_user_id=ME)
        _move(appointment, AppointmentStatus.COMPLETED)
        with pytest.raises(ConflictError):
            services.update_appointment(
                organization=job["org"], appointment_id=appointment.id, actor_user_id=ME, notes="x"
            )
        other = _book(job, lines=("filter",))
        services.delete_appointment(appointment_id=other.id, actor_user_id=ME)
        assert not ServiceAppointment.all_territories.filter(id=other.id).exists()

    def test_only_for_an_open_work_order(self, job):
        services.set_work_order_status(
            work_order_id=job["work_order"].id,
            actor_user_id=ME,
            status=WorkOrderStatus.CANCELLED,
            reason="Duplicate",
        )
        with pytest.raises(ConflictError, match="open work orders"):
            _book(job)

    def test_a_colleagues_appointment_is_not_found(self, job):
        appointment = _book(job, technician="tech_here")
        with people_scope(frozenset({job["tech_branch"].id})):
            with pytest.raises(NotFoundError):
                _move(appointment, AppointmentStatus.IN_PROGRESS)


class TestTheWorkOrderWaitsForItsAppointments:
    def _work_order_to(self, job, status, reason=""):
        return services.set_work_order_status(
            work_order_id=job["work_order"].id, actor_user_id=ME, status=status, reason=reason
        )

    def test_not_completed_while_one_is_open_or_a_service_is_not_done(self, job):
        first = _book(job, lines=("cleaning",))
        _move(first, AppointmentStatus.IN_PROGRESS)
        with pytest.raises(ConflictError, match="still In Progress"):
            self._work_order_to(job, WorkOrderStatus.COMPLETED)
        _move(first, AppointmentStatus.COMPLETED)
        with pytest.raises(ConflictError, match="Filter replacement"):
            self._work_order_to(job, WorkOrderStatus.COMPLETED)

        second = _book(job, lines=("filter",))
        _move(second, AppointmentStatus.IN_PROGRESS)
        _move(second, AppointmentStatus.COMPLETED)
        # Every service done (the part needs no appointment): it completed BY ITSELF.
        job["work_order"].refresh_from_db()
        assert job["work_order"].status == WorkOrderStatus.COMPLETED

    def test_not_cancelled_while_one_is_open(self, job):
        _book(job)
        with pytest.raises(ConflictError, match="Complete or cancel it first"):
            self._work_order_to(job, WorkOrderStatus.CANCELLED, reason="Duplicate")

    def test_not_deleted_once_it_has_one(self, job):
        appointment = _book(job)
        _move(appointment, AppointmentStatus.CANCELLED, reason="Duplicate")
        with pytest.raises(ConflictError, match="has appointments"):
            services.delete_work_order(work_order_id=job["work_order"].id, actor_user_id=ME)


class TestTheWorkOrderCompletesByItself:
    """The owner, 2026-12-03: the last appointment completing completes the job."""

    def _status(self, job):
        job["work_order"].refresh_from_db()
        return job["work_order"].status

    def _done(self, appointment):
        _move(appointment, AppointmentStatus.IN_PROGRESS)
        return _move(appointment, AppointmentStatus.COMPLETED)

    def test_when_one_appointment_does_every_service(self, job):
        appointment = self._done(_book(job, lines=("cleaning", "filter")))
        assert self._status(job) == WorkOrderStatus.COMPLETED
        assert job["work_order"].history[-1]["reason"] == (
            f"All services done; appointment {appointment.sa_no} completed."
        )
        assert job["work_order"].completed_at is not None

    def test_not_while_a_service_is_unbooked_or_another_appointment_is_open(self, job):
        self._done(_book(job, lines=("cleaning",)))
        # The filter service is on no appointment yet.
        assert self._status(job) == WorkOrderStatus.IN_PROGRESS

        second = _book(job, lines=("filter",))
        _move(second, AppointmentStatus.IN_PROGRESS)
        assert self._status(job) == WorkOrderStatus.IN_PROGRESS
        _move(second, AppointmentStatus.COMPLETED)
        assert self._status(job) == WorkOrderStatus.COMPLETED

    def test_a_request_follows_it(self, job):
        service_request = services.create_request(
            territory_id=job["here"].id,
            actor_user_id=ME,
            summary="RO leaking",
            customer_id=job["narang"].id,
        )
        converted = services.convert_request_to_work_order(
            request_id=service_request.id, actor_user_id=ME
        )
        cleaning, _filter, _part = job["items"]
        services.update_work_order(
            work_order_id=converted.id,
            actor_user_id=ME,
            items=[{"product_id": cleaning.id, "quantity": 1}],
        )
        appointment = _book(
            job, work_order_id=converted.id, line_ids=[converted.items.get().id]
        )
        self._done(appointment)
        converted.refresh_from_db()
        service_request.refresh_from_db()
        assert converted.status == WorkOrderStatus.COMPLETED
        assert service_request.status == "COMPLETED"

    def test_taking_the_appointment_back_reopens_it(self, job):
        appointment = self._done(_book(job, lines=("cleaning", "filter")))
        assert self._status(job) == WorkOrderStatus.COMPLETED

        _move(appointment, AppointmentStatus.IN_PROGRESS)
        assert self._status(job) == WorkOrderStatus.IN_PROGRESS
        assert job["work_order"].completed_at is None
        assert job["work_order"].history[-1]["reason"] == (
            f"Appointment {appointment.sa_no} reopened."
        )

    def test_a_cancelled_work_orders_appointments_stay_closed(self, job):
        appointment = self._done(_book(job, lines=("cleaning",)))
        services.set_work_order_status(
            work_order_id=job["work_order"].id,
            actor_user_id=ME,
            status=WorkOrderStatus.CANCELLED,
            reason="Customer moved",
        )
        with pytest.raises(ConflictError, match="open work orders"):
            _move(appointment, AppointmentStatus.IN_PROGRESS)
