"""
Services -> Service Appointments, step 2 (the owner, 2026-12-03): the endpoints
and their permissions.

`sms/appointments/` lists and makes one, `appointments/<id>/` reads,
edits and deletes, `appointments/<id>/status/` moves one along,
`appointments/choices/<work_order|technician|service>/` feeds the form.
`sms.service_appointment.*` are held by NO built-in role -- the owner alone at
first -- so these tests give them through an organisation's own roles. (NOT
`dms.appointment.*`: those are the old Site Services visits'.)

Pinned: each method's permission (403) -- starting a visit is
`sms.service_appointment.start` (Q167, 2026-12-26), cancelling `...cancel`,
every other move `...update`; a branch
technician sees and starts a visit for their dealer's work order, another
dealer gets 404; the services' refusals as 422 / 409; the record's shape; the
pickers (technicians from the territory and below, services with what holds
them).
"""

from __future__ import annotations

import datetime

import pytest
from rest_framework import status

from conftest import TEST_TENANT_ALIAS, add_dealer
from core.accounts.models import User
from core.organizations.models import (
    Membership,
    MembershipAppAccess,
    MembershipAppTerritory,
    MembershipStatus,
    Organization,
    Position,
    Territory,
)
from core.organizations.services import add_position, add_territory
from core.permissions.models import Permission, Role, RolePermission
from products.shared.dates import quote_today
from products.shared.models import Customer, ItemType, ProductCatalog
from products.sms.site_services import services
from products.sms.site_services.tests.test_requests_api import (
    _as,
    _org,
    _person,
    _role,
    _tenant_rows,
)
from products.sms.site_services.tests.test_work_orders_api import WORK_ORDER_PERMISSIONS

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

APPOINTMENT_PERMISSIONS = [
    "sms.service_appointment.view",
    "sms.service_appointment.create",
    "sms.service_appointment.update",
    "sms.service_appointment.start",
    "sms.service_appointment.delete",
    "sms.service_appointment.cancel",
]
TOMORROW = (quote_today() + datetime.timedelta(days=1)).isoformat()


@pytest.fixture
def world():
    org = _org()
    dealer_a = add_dealer(organization=org, name="Dealer A", code="DLA")
    branch_a = add_territory(
        organization=org, kind="branch", name="Branch A", parent_id=dealer_a.id, code="DLAB"
    )
    dealer_b = add_dealer(organization=org, name="Dealer B", code="DLB")
    manager = add_position(organization=org, name="Service Manager")
    engineer = add_position(organization=org, name="Engineer", reports_to_id=manager.pk)
    scheduler = _role(org, "Scheduler", APPOINTMENT_PERMISSIONS + WORK_ORDER_PERMISSIONS)
    technician = _role(
        org, "Technician", ["sms.service_appointment.view", "sms.service_appointment.start"]
    )
    viewer = _role(org, "Visit viewer", ["sms.service_appointment.view"])

    people = {
        "coord_a": _person(org, dealer_a, "coord.a@example.com", scheduler, engineer, "Meena"),
        "tech_a": _person(org, dealer_a, "tech.a@example.com", technician, engineer, "Ravi"),
        "tech_branch": _person(
            org, branch_a, "tech.ab@example.com", technician, engineer, "Kiru"
        ),
        "viewer_a": _person(org, dealer_a, "viewer.a@example.com", viewer, manager),
        "coord_b": _person(org, dealer_b, "coord.b@example.com", scheduler, engineer),
    }
    coord_id = people["coord_a"].id

    def rows():
        cleaning = ProductCatalog.all_territories.create(
            shared=True,
            name="Membrane cleaning", item_type=ItemType.SERVICE, base_price=2000
        )
        filter_service = ProductCatalog.all_territories.create(
            shared=True,
            name="Filter replacement", item_type=ItemType.SERVICE, base_price=800
        )
        cartridge = ProductCatalog.all_territories.create(
            shared=True,
            name="Filter cartridge", item_type=ItemType.GOODS, base_price=450
        )
        narang = Customer.all_territories.create(
            territory_id=dealer_a.id, created_by_user_id=coord_id, name="Narang Plastics",
            shipping_city="Peenya",
        )
        work_order = services.create_work_order(
            territory_id=dealer_a.id,
            actor_user_id=coord_id,
            summary="Quarterly service",
            customer_id=narang.id,
            items=[
                {"product_id": cleaning.id, "quantity": 1},
                {"product_id": filter_service.id, "quantity": 1},
                {"product_id": cartridge.id, "quantity": 2},
            ],
        )
        lines = {line.item_name: str(line.id) for line in work_order.items.all()}
        return work_order, lines

    work_order, lines = _tenant_rows(rows)
    base = f"/api/v1/orgs/{org.slug}/sms"
    return {
        **people,
        "branch_a": branch_a,
        "work_order": work_order,
        "cleaning": lines["Membrane cleaning"],
        "filter": lines["Filter replacement"],
        "cartridge": lines["Filter cartridge"],
        "sa": f"{base}/appointments",
        "wo": f"{base}/work-orders",
    }


def _make(world, user=None, technician="tech_a", lines=("cleaning",), **body):
    data = {
        "work_order_id": str(world["work_order"].id),
        "technician_user_id": str(world[technician].id),
        "line_ids": [world[name] for name in lines],
        "scheduled_date": TOMORROW,
        "start_time": "09:00",
        "end_time": "11:00",
    }
    data.update(body)
    return _as(user or world["coord_a"]).post(f"{world['sa']}/", data, format="json")


def _move(world, user, appointment_id, to, reason=""):
    return _as(user).post(
        f"{world['sa']}/{appointment_id}/status/", {"status": to, "reason": reason}, format="json"
    )


class TestMakingOne:
    def test_the_record(self, world):
        response = _make(world, technician="tech_branch", notes="Bring the ladder")

        assert response.status_code == status.HTTP_201_CREATED, response.json()
        body = response.json()
        # Filed at the technician's place: the branch's code.
        assert body["sa_no"].startswith("SA/DLAB/")
        assert body["territory_id"] == str(world["branch_a"].id)
        assert body["work_order"]["wo_no"] == world["work_order"].wo_no
        assert body["customer"]["name"] == "Narang Plastics"
        assert body["address"]["city"] == "Peenya"
        assert body["technician"] == {"id": str(world["tech_branch"].id), "name": "Kiru"}
        assert [s["item_name"] for s in body["services"]] == ["Membrane cleaning"]
        assert (body["scheduled_date"], body["start_time"], body["end_time"]) == (
            TOMORROW,
            "09:00",
            "11:00",
        )
        assert body["status"] == "SCHEDULED"
        assert body["notes"] == "Bring the ladder"
        assert [h["to"] for h in body["history"]] == ["SCHEDULED"]
        assert body["created_by_name"] == "Meena"

    def test_unassigned_then_assigned(self, world):
        # The owner, 2026-12-07 (as Zoho FSM): the technician is filled in later.
        made = _make(world, technician_user_id=None)
        assert made.status_code == status.HTTP_201_CREATED, made.json()
        body = made.json()
        assert body["technician"] is None
        assert body["sa_no"].startswith("SA/DLA/")  # the work order's territory
        refused = _move(world, world["coord_a"], body["id"], "IN_PROGRESS")
        assert refused.status_code == status.HTTP_409_CONFLICT
        assert refused.json()["code"] == "appointment_unassigned"

        assigned = _as(world["coord_a"]).patch(
            f"{world['sa']}/{body['id']}/",
            {"technician_user_id": str(world["tech_a"].id)},
            format="json",
        )
        assert assigned.json()["technician"] == {"id": str(world["tech_a"].id), "name": "Ravi"}
        assert _move(world, world["coord_a"], body["id"], "IN_PROGRESS").status_code == 200

    def test_the_services_refusals_reach_the_client(self, world):
        past = (quote_today() - datetime.timedelta(days=1)).isoformat()
        assert _make(world, scheduled_date=past).status_code == 422
        assert _make(world, lines=("cartridge",)).status_code == 422  # a part
        refused = _make(world, technician="coord_b")  # another dealer's
        assert refused.status_code == 422
        assert refused.json()["errors"][0]["field"] == "technician_user_id"
        assert _make(world).status_code == status.HTTP_201_CREATED
        assert _make(world).status_code == status.HTTP_409_CONFLICT  # cleaning is booked


class TestPermissions:
    def test_making_one_needs_create(self, world):
        assert _make(world, user=world["viewer_a"]).status_code == status.HTTP_403_FORBIDDEN

    def _only(self, *actions):
        """Tech A's role holds `view` and these alone."""
        role = Role.objects.get(code="sms.custom_technician")
        RolePermission.objects.filter(role=role).delete()
        for action in ("view", *actions):
            code = f"sms.service_appointment.{action}"
            RolePermission.objects.create(role=role, permission=Permission.objects.get(code=code))

    def test_starting_a_visit_needs_start_and_editing_does_not_give_it(self, world):
        made = _make(world).json()
        tech = world["tech_a"]
        assert _move(world, world["viewer_a"], made["id"], "IN_PROGRESS").status_code == 403
        self._only("update", "cancel", "delete", "create")
        assert _move(world, tech, made["id"], "IN_PROGRESS").status_code == 403
        self._only("start")
        assert _move(world, tech, made["id"], "IN_PROGRESS").status_code == 200

    def test_starting_a_visit_gives_nothing_else(self, world):
        made = _make(world).json()
        tech = world["tech_a"]  # view + start
        url = f"{world['sa']}/{made['id']}/"
        assert _as(tech).patch(url, {"notes": "Later"}, format="json").status_code == 403
        assert _move(world, tech, made["id"], "CANCELLED", "Rain").status_code == 403
        assert _move(world, tech, made["id"], "COMPLETED").status_code == 403
        assert _move(world, world["coord_a"], made["id"], "CANCELLED", "Rain").status_code == 200
        assert _move(world, tech, made["id"], "SCHEDULED").status_code == 403  # Restore is Edit's

    def test_restoring_one_needs_update(self, world):
        made = _make(world).json()
        _move(world, world["coord_a"], made["id"], "CANCELLED", "Rain")
        self._only("update")
        assert _move(world, world["tech_a"], made["id"], "SCHEDULED").status_code == 200

    def test_editing_and_deleting_need_their_own(self, world):
        made = _make(world).json()
        url = f"{world['sa']}/{made['id']}/"
        viewer = _as(world["viewer_a"])
        assert viewer.patch(url, {"notes": "x"}, format="json").status_code == 403
        assert viewer.delete(url).status_code == 403
        assert _as(world["tech_a"]).delete(url).status_code == 403
        assert _as(world["coord_a"]).delete(url).status_code == status.HTTP_204_NO_CONTENT


class TestWhoSeesIt:
    def test_a_branch_technician_sees_and_starts_a_visit_for_their_dealers_work_order(
        self, world
    ):
        made = _make(world, technician="tech_branch").json()
        tech = _as(world["tech_branch"])

        assert tech.get(f"{world['sa']}/{made['id']}/").status_code == status.HTTP_200_OK
        assert [row["id"] for row in tech.get(f"{world['sa']}/").json()] == [made["id"]]
        assert _move(world, world["tech_branch"], made["id"], "IN_PROGRESS").status_code == 200
        # Starting it moved the work order along.
        work_order = _as(world["coord_a"]).get(f"{world['wo']}/{world['work_order'].id}/")
        assert work_order.json()["status"] == "IN_PROGRESS"

    def test_another_dealer_gets_not_found(self, world):
        made = _make(world).json()
        other = _as(world["coord_b"])
        assert other.get(f"{world['sa']}/{made['id']}/").status_code == 404
        assert _move(world, world["coord_b"], made["id"], "CANCELLED", "x").status_code == 404
        assert other.get(f"{world['sa']}/").json() == []

    def test_the_work_order_waits_for_its_appointments(self, world):
        made = _make(world).json()
        _move(world, world["coord_a"], made["id"], "IN_PROGRESS")
        response = _as(world["coord_a"]).post(
            f"{world['wo']}/{world['work_order'].id}/status/",
            {"status": "COMPLETED"},
            format="json",
        )
        assert response.status_code == status.HTTP_409_CONFLICT
        assert "still In Progress" in response.json()["detail"]


class TestPickers:
    def _choices(self, world, kind, user=None, **params):
        return _as(user or world["coord_a"]).get(
            f"{world['sa']}/choices/{kind}/", params
        )

    def test_technicians_are_the_work_orders_territory_and_below(self, world):
        rows = self._choices(world, "technician", work_order_id=str(world["work_order"].id))
        names = {row["user_id"] for row in rows.json()}
        assert {str(world["tech_a"].id), str(world["tech_branch"].id)} <= names
        assert str(world["coord_b"].id) not in names

    def test_services_say_what_holds_them_and_parts_are_never_offered(self, world):
        made = _make(world).json()
        rows = self._choices(world, "service", work_order_id=str(world["work_order"].id)).json()
        assert [(r["item_name"], (r["booked_on"] or {}).get("sa_no")) for r in rows] == [
            ("Membrane cleaning", made["sa_no"]),
            ("Filter replacement", None),
        ]
        # Editing that appointment: its own services count as free.
        editing = self._choices(world, "service", appointment_id=made["id"]).json()
        assert [r["booked_on"] for r in editing] == [None, None]

    def test_open_work_orders_and_what_another_dealer_cannot_see(self, world):
        rows = self._choices(world, "work_order", search="Quarterly").json()
        assert [row["wo_no"] for row in rows] == [world["work_order"].wo_no]
        assert self._choices(world, "work_order", user=world["coord_b"]).json() == []
        hidden = self._choices(
            world, "technician", user=world["coord_b"], work_order_id=str(world["work_order"].id)
        )
        assert hidden.status_code == 404
        assert self._choices(world, "nonsense").status_code == 404
        assert self._choices(world, "service", work_order_id="not-an-id").status_code == 404

    def test_one_work_order_by_its_id_for_schedule_appointment(self, world):
        mine = str(world["work_order"].id)
        another = _as(world["coord_a"]).post(
            f"{world['wo']}/",
            {"summary": "Another job", "customer_id": str(world["work_order"].customer_id)},
            format="json",
        )
        assert another.status_code == status.HTTP_201_CREATED
        assert len(self._choices(world, "work_order").json()) == 2
        rows = self._choices(world, "work_order", id=mine).json()
        assert [row["id"] for row in rows] == [mine]
        # Another dealer's, or no id at all: nothing, never an error.
        assert self._choices(world, "work_order", user=world["coord_b"], id=mine).json() == []
        assert self._choices(world, "work_order", id="not-an-id").json() == []


class TestWhoMayBeSent:
    """
    OWN BUSINESS + TICKS (the owner, 2026-12-28): a visit is filed where its
    technician works, so whoever books one is offered only technicians of the
    businesses they see. A desk at the organisation was offered everybody's, and
    lost sight of the visit they had just booked.
    """

    @pytest.fixture
    def desk(self, world, exact_sight):
        """At the organisation, seeing its own records alone, with a work order of theirs."""
        org = Organization.objects.get(slug="requests-api-org")
        root = Territory.objects.root_for(org)
        manager = Position.objects.get(organization=org, name="Service Manager")
        engineer = Position.objects.get(organization=org, name="Engineer")
        scheduler = Role.objects.get(code="sms.custom_scheduler")
        user = _person(org, root, "desk@example.com", scheduler, manager, "Gajanan")
        near = _person(
            org, root, "near@example.com", Role.objects.get(code="sms.custom_technician"),
            engineer, "Nila",
        )

        def rows():
            customer = Customer.all_territories.create(
                territory_id=root.id, created_by_user_id=user.id, name="Bhanvani Industries"
            )
            order = services.create_work_order(
                territory_id=root.id,
                actor_user_id=user.id,
                summary="Pump not working",
                customer_id=customer.id,
                items=[
                    {"product_id": item.id, "quantity": 1}
                    for item in ProductCatalog.all_territories.filter(item_type=ItemType.SERVICE)
                ],
            )
            return str(order.id), [str(line.id) for line in order.items.all()]

        order_id, lines = _tenant_rows(rows)
        return {"user": user, "near": near, "order": order_id, "lines": lines, "org": org}

    def _offered(self, world, desk) -> set[str]:
        rows = _as(desk["user"]).get(
            f"{world['sa']}/choices/technician/", {"work_order_id": desk["order"]}
        )
        assert rows.status_code == status.HTTP_200_OK, rows.content
        return {row["name"] for row in rows.json()}

    def _book(self, world, desk, technician):
        return _make(
            world,
            user=desk["user"],
            work_order_id=desk["order"],
            technician_user_id=str(technician.id) if technician else None,
            line_ids=desk["lines"][:1],
        )

    def _tick(self, desk, name):
        grant = MembershipAppAccess.objects.get(membership__user=desk["user"], app_id="sms")
        place = Territory.objects.get(organization=desk["org"], name=name)
        grant.view_territories.create(territory=place)

    def test_offers_their_own_businesss_technicians_alone(self, world, desk):
        assert self._offered(world, desk) == {"Gajanan", "Nila"}

    def test_and_a_ticked_businesss_not_what_is_under_it(self, world, desk):
        self._tick(desk, "Dealer A")
        offered = self._offered(world, desk)
        assert "Ravi" in offered  # works at Dealer A
        assert "Kiru" not in offered  # works at its branch, not ticked

    def test_one_elsewhere_is_refused_and_nothing_is_saved(self, world, desk):
        refused = self._book(world, desk, world["tech_a"])
        assert refused.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert refused.json()["errors"][0]["field"] == "technician_user_id"
        assert _as(desk["user"]).get(f"{world['sa']}/").json() == []

        waiting = self._book(world, desk, None).json()
        given = _as(desk["user"]).patch(
            f"{world['sa']}/{waiting['id']}/",
            {"technician_user_id": str(world["tech_a"].id)},
            format="json",
        )
        assert given.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_whoever_is_sent_the_booker_still_sees_the_visit(self, world, desk):
        self._tick(desk, "Dealer A")
        booked = [self._book(world, desk, desk["near"])]
        assert booked[0].status_code == status.HTTP_201_CREATED, booked[0].content
        moved = _as(desk["user"]).patch(
            f"{world['sa']}/{booked[0].json()['id']}/",
            {"technician_user_id": str(world["tech_a"].id)},
            format="json",
        )
        assert moved.status_code == status.HTTP_200_OK, moved.content
        rows = _as(desk["user"]).get(f"{world['sa']}/").json()
        assert [row["technician"]["name"] for row in rows] == ["Ravi"]

    def test_an_edit_that_keeps_the_technician_asks_nothing(self, world, desk):
        """They may work elsewhere by now: the visit's notes still save."""
        made = _make(world, technician="tech_branch").json()  # by Meena, who sees the branch
        MembershipAppTerritory.objects.filter(
            app_access__membership__user=world["tech_branch"]
        ).update(territory=Territory.objects.get(organization=desk["org"], name="Dealer B"))
        kept = _as(world["coord_a"]).patch(
            f"{world['sa']}/{made['id']}/",
            {"notes": "Ring first", "technician_user_id": str(world["tech_branch"].id)},
            format="json",
        )
        assert kept.status_code == status.HTTP_200_OK, kept.content

    def test_from_a_dealer_the_organisations_people_are_not_offered(self, world, desk):
        """The dealer's manager opens the visit his technician got: his own people, no others."""
        owner = User.objects.create_user(
            email="boss@example.com", password="password123", first_name="Boss"
        )
        Membership.objects.create(
            user=owner, organization=desk["org"], status=MembershipStatus.ACTIVE, is_owner=True
        )
        RolePermission.objects.create(
            role=Role.objects.get(code="sms.custom_visit_viewer"),
            permission=Permission.objects.get(code="sms.service_appointment.update"),
        )
        assert "Boss" in self._offered(world, desk)  # at the organisation, the owner may go
        self._tick(desk, "Dealer A")
        visit = self._book(world, desk, world["tech_a"]).json()

        manager = _as(world["viewer_a"])
        rows = manager.get(f"{world['sa']}/choices/technician/", {"appointment_id": visit["id"]})
        # His dealer's, and its branch's Kiru, ticked for him.
        offered = {row["name"] for row in rows.json()}
        assert offered == {"Meena", "Ravi", "Kiru", "viewer.a@example.com"}
        for person in (owner, desk["near"]):
            sent = manager.patch(
                f"{world['sa']}/{visit['id']}/",
                {"technician_user_id": str(person.id)},
                format="json",
            )
            assert sent.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, sent.content


class TestTheAnswerToASave:
    def test_giving_your_own_visit_to_a_colleague_says_it_was_saved(self, world):
        """
        It leaves the giver's sight, since it is the colleague's now. It was
        saved and answered 500, so the form said "not saved" (production,
        2026-12-28).
        """
        role = Role.objects.get(code="sms.custom_technician")
        RolePermission.objects.create(
            role=role, permission=Permission.objects.get(code="sms.service_appointment.update")
        )
        org = Organization.objects.get(slug="requests-api-org")
        colleague = _person(
            org,
            Territory.objects.get(organization=org, name="Dealer A"),
            "mate@example.com",
            role,
            Position.objects.get(organization=org, name="Engineer"),
            "Mate",
        )
        made = _make(world, technician="tech_a").json()
        url = f"{world['sa']}/{made['id']}/"

        given = _as(world["tech_a"]).patch(
            url, {"technician_user_id": str(colleague.id)}, format="json"
        )

        assert given.status_code == status.HTTP_200_OK, given.content
        assert given.json()["technician"]["name"] == "Mate"
        assert given.json()["work_order"]["in_sight"] is False
        assert _as(world["tech_a"]).get(url).status_code == status.HTTP_404_NOT_FOUND
