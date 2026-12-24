"""
THE OWNER IS ONE OF A RECORD'S PEOPLE (the owner, 2026-12-09, step 1 of "who
sees what"): beside its creator (and an appointment's technician), inside the
territory wall. Pinned per record type with the people test alone
(`people_scope`): somebody who is only the OWNER sees the record; somebody
else does not. A child with an owner of its own (a schedule) is seen by its
own owner even when its parent (the plan) is not theirs.
"""

from __future__ import annotations

import uuid

import pytest

from conftest import TEST_TENANT_ALIAS
from products.dms.sales import services as sales_services
from products.dms.sales.models import Enquiry
from products.shared.models import Customer
from products.sms.site_services import services
from products.sms.site_services.models import AmcPlan, MaintenanceSchedule, WorkOrder
from products.sms.site_services.tests.test_maintenance_schedules import (  # noqa: F401
    _schedule,
    sm,
)
from products.sms.site_services.tests.test_requests import (  # noqa: F401 -- fixtures
    ME,
    tenant,
    world,
)
from shared.base_models import people_scope

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

OWNER = uuid.uuid4()
STRANGER = uuid.uuid4()


def _seen(model, record_id, by) -> bool:
    with people_scope(frozenset({by})):
        return model.objects.filter(id=record_id).exists()


def _owned(model, record_id) -> None:
    model.all_territories.filter(id=record_id).update(owner_user_id=OWNER)


class TestTheOwnerSeesIt:
    def test_a_work_order(self, world):  # noqa: F811
        made = services.create_work_order(
            territory_id=world["here"].id,
            actor_user_id=ME,
            summary="Owner test",
            customer_id=world["narang"].id,
        )
        assert not _seen(WorkOrder, made.id, OWNER)
        _owned(WorkOrder, made.id)
        assert _seen(WorkOrder, made.id, OWNER)
        assert _seen(WorkOrder, made.id, ME)  # its creator still does
        assert not _seen(WorkOrder, made.id, STRANGER)

    def test_a_customer_and_an_enquiry(self, world):  # noqa: F811
        customer = world["narang"]
        assert not _seen(Customer, customer.id, OWNER)
        _owned(Customer, customer.id)
        assert _seen(Customer, customer.id, OWNER)

        enquiry = sales_services.create_enquiry(
            territory_id=world["here"].id,
            created_by_user_id=ME,
            customer_id=customer.id,
            owner_user_id=OWNER,
        )
        assert enquiry.owner_user_id == OWNER
        assert _seen(Enquiry, enquiry.id, OWNER)
        assert not _seen(Enquiry, enquiry.id, STRANGER)

    def test_an_amc_plan_and_a_schedule_of_its_own(self, sm):  # noqa: F811
        plan = sm["plan"]
        _owned(AmcPlan, plan.id)
        assert _seen(AmcPlan, plan.id, OWNER)

        schedule = _schedule(sm)
        # Seen like its plan: the plan's owner sees the schedule...
        assert _seen(MaintenanceSchedule, schedule.id, OWNER)
        # ...and a schedule's own owner sees it although the plan is not theirs.
        other = uuid.uuid4()
        MaintenanceSchedule.all_territories.filter(id=schedule.id).update(owner_user_id=other)
        AmcPlan.all_territories.filter(id=plan.id).update(owner_user_id=ME)
        assert _seen(MaintenanceSchedule, schedule.id, other)
        assert not _seen(AmcPlan, plan.id, other)
        assert not _seen(MaintenanceSchedule, schedule.id, STRANGER)
