"""
AMC TYPES, the endpoints (the owner, 2026-12-07): DMS settings -> Masters ->
AMC Types, and the AMC plan form's `type` picker.

`site-services/amc-types/` lists every type and makes one, `amc-types/<id>/`
reads, edits (name, description, covers parts, active, clauses) and deletes,
`amc-types/<id>/documents/` uploads a document and `.../documents/<doc>/`
removes one. `dms.amc_type.*` are held by NO built-in role -- the owner alone at
first -- so these tests give them through an organisation's own roles.

Pinned: each method's permission (403), the document upload and removal needing
`update` beside `view`; the services' refusals as 409; the AMC plan form's
`type` picker offers only ACTIVE types, with their clauses, on
`dms.amc_plan.view`; and an AMC plan record carries its type, its own copied
clauses and the type's documents.
"""

from __future__ import annotations

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status

from conftest import TEST_TENANT_ALIAS
from core.permissions.models import AppCode, Role
from products.dms.site_services.tests.test_amc_plans_api import (  # noqa: F401 -- fixtures
    _make,
    world,
)
from products.dms.site_services.tests.test_requests_api import _as

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

TYPE_PERMISSIONS = [
    "dms.amc_type.view",
    "dms.amc_type.create",
    "dms.amc_type.update",
    "dms.amc_type.delete",
]


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    """Uploaded documents land in a throwaway folder."""
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def types(world):  # noqa: F811
    """
    `world` from the AMC plan API tests, its roles widened: the AMC planner
    also holds every AMC type permission, the AMC viewer only `view`. The AMC
    keeper holds none.
    """
    from core.permissions.models import Permission, RolePermission

    def give(role_name, codes):
        role = Role.objects.get(name=role_name, app_id=AppCode.DMS, organization_id__isnull=False)
        for code in codes:
            RolePermission.objects.get_or_create(
                role=role, permission=Permission.objects.get(code=code)
            )

    give("AMC planner", TYPE_PERMISSIONS)
    give("AMC viewer", ["dms.amc_type.view"])
    base = world["amc"].replace("/amc-plans", "/amc-types")
    return {**world, "types": base}


def _new_type(types, user=None, **body):
    data = {
        "name": "Gold",
        "description": "Two visits a year, parts included",
        "covers_parts": True,
        "clauses": ["Two preventive visits a year.", "Response within 48 hours."],
    }
    data.update(body)
    return _as(user or types["planner_a"]).post(f"{types['types']}/", data, format="json")


class TestTheMaster:
    def test_make_read_edit(self, types):
        made = _new_type(types)
        assert made.status_code == status.HTTP_201_CREATED, made.json()
        body = made.json()
        assert (body["name"], body["covers_parts"], body["is_active"], body["plan_count"]) == (
            "Gold",
            True,
            True,
            0,
        )
        assert [c["text"] for c in body["clauses"]] == [
            "Two preventive visits a year.",
            "Response within 48 hours.",
        ]
        names = {row["name"] for row in _as(types["planner_a"]).get(f"{types['types']}/").json()}
        assert "Gold" in names

        url = f"{types['types']}/{body['id']}/"
        edited = _as(types["planner_a"]).patch(
            url, {"is_active": False, "clauses": ["Only this."]}, format="json"
        )
        assert edited.status_code == 200
        assert (edited.json()["is_active"], [c["text"] for c in edited.json()["clauses"]]) == (
            False,
            ["Only this."],
        )
        assert _new_type(types).status_code == status.HTTP_409_CONFLICT  # "Gold" again

    def test_documents_upload_and_go(self, types):
        made = _new_type(types).json()
        docs = f"{types['types']}/{made['id']}/documents/"
        uploaded = _as(types["planner_a"]).post(
            docs,
            {"file": SimpleUploadedFile("terms.pdf", b"%PDF-1.4"), "title": "Terms"},
            format="multipart",
        )
        assert uploaded.status_code == status.HTTP_201_CREATED, uploaded.json()
        [doc] = uploaded.json()["documents"]
        assert doc["title"] == "Terms"
        assert doc["url"].endswith(".pdf")

        # Reading needs `view`; adding and removing need `update` too.
        reader = _as(types["viewer_a"])
        assert reader.get(f"{types['types']}/{made['id']}/").status_code == 200
        assert reader.delete(f"{docs}{doc['id']}/").status_code == status.HTTP_403_FORBIDDEN
        assert (
            reader.post(docs, {"file": SimpleUploadedFile("x.pdf", b"x")}, format="multipart")
            .status_code
            == status.HTTP_403_FORBIDDEN
        )
        gone = _as(types["planner_a"]).delete(f"{docs}{doc['id']}/")
        assert gone.status_code == status.HTTP_204_NO_CONTENT

    def test_a_type_in_use_is_not_deleted(self, types):
        made = _new_type(types).json()
        plan = _make(types, plan_type_id=made["id"]).json()
        url = f"{types['types']}/{made['id']}/"
        refused = _as(types["planner_a"]).delete(url)
        assert refused.status_code == status.HTTP_409_CONFLICT
        assert refused.json()["code"] == "amc_type_in_use"
        assert _as(types["planner_a"]).get(url).json()["plan_count"] == 1
        _as(types["planner_a"]).delete(f"{types['amc']}/{plan['id']}/")
        assert _as(types["planner_a"]).delete(url).status_code == status.HTTP_204_NO_CONTENT


class TestPermissions:
    def test_each_method_needs_its_own(self, types):
        reader = types["viewer_a"]
        assert _new_type(types, user=reader).status_code == status.HTTP_403_FORBIDDEN
        made = _new_type(types).json()
        url = f"{types['types']}/{made['id']}/"
        assert _as(reader).patch(url, {"name": "x"}, format="json").status_code == 403
        assert _as(reader).delete(url).status_code == 403
        # Somebody with no AMC type permission at all does not see the master.
        assert _as(types["keeper_a"]).get(f"{types['types']}/").status_code == 403

    def test_no_built_in_role_holds_them(self, types):
        for role in Role.objects.filter(
            app_id=AppCode.DMS, organization_id__isnull=True
        ).exclude(code__in=["dms.owner", "dms.admin"]):
            # DMS Owner / DMS Admin hold every DMS permission (2026-12-17).
            held = set(role.permissions.values_list("code", flat=True))
            assert not held & set(TYPE_PERMISSIONS), role.code


class TestOnThePlan:
    def test_the_form_is_offered_active_types_with_their_clauses(self, types):
        gold = _new_type(types).json()
        old = _new_type(types, name="Old plan", clauses=[]).json()
        _as(types["planner_a"]).patch(
            f"{types['types']}/{old['id']}/", {"is_active": False}, format="json"
        )
        # The plan form's picker is on `dms.amc_plan.view` -- the viewer has it.
        offered = _as(types["viewer_a"]).get(f"{types['amc']}/choices/type/").json()
        by_name = {row["name"]: row for row in offered}
        assert "Gold" in by_name and "Old plan" not in by_name
        assert [c["text"] for c in by_name["Gold"]["clauses"]] == [
            "Two preventive visits a year.",
            "Response within 48 hours.",
        ]
        assert gold["id"] == by_name["Gold"]["id"]

    def test_a_plan_carries_its_type_its_clauses_and_the_types_documents(self, types):
        gold = _new_type(types).json()
        _as(types["planner_a"]).post(
            f"{types['types']}/{gold['id']}/documents/",
            {"file": SimpleUploadedFile("terms.pdf", b"%PDF"), "title": "Terms"},
            format="multipart",
        )
        plan = _make(types, plan_type_id=gold["id"])
        assert plan.status_code == status.HTTP_201_CREATED, plan.json()
        body = plan.json()
        assert body["plan_type"] == {
            "id": gold["id"],
            "name": "Gold",
            "covers_parts": True,
            "is_active": True,
        }
        assert [c["text"] for c in body["clauses"]] == [
            "Two preventive visits a year.",
            "Response within 48 hours.",
        ]
        assert [d["title"] for d in body["documents"]] == ["Terms"]

        # The form's edited copy replaces the plan's; the type is not touched.
        edited = _as(types["planner_a"]).patch(
            f"{types['amc']}/{body['id']}/", {"clauses": ["For this customer only."]}, format="json"
        ).json()
        assert [c["text"] for c in edited["clauses"]] == ["For this customer only."]
        again = _as(types["planner_a"]).get(f"{types['types']}/{gold['id']}/").json()
        assert len(again["clauses"]) == 2

    def test_an_inactive_type_is_refused_for_a_new_plan(self, types):
        old = _new_type(types, name="Old plan").json()
        _as(types["planner_a"]).patch(
            f"{types['types']}/{old['id']}/", {"is_active": False}, format="json"
        )
        assert _make(types, plan_type_id=old["id"]).status_code == 422


def _dealer(name):
    from core.organizations.models import Territory

    return Territory.objects.get(name=name)


def _root():
    from core.organizations.models import Territory

    return Territory.objects.get(is_root=True)


def _at_the_root(name, *, shared):
    """One of the organisation's types, made directly; its id."""
    from config.routers import current_tenant_db
    from products.dms.site_services.models import AmcPlanType

    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        return AmcPlanType.all_territories.create(
            territory_id=_root().id, name=name, shared=shared
        ).id
    finally:
        current_tenant_db.reset(token)


def _owner(types):
    """The organisation's owner -- made here when the fixture has none."""
    from core.accounts.models import User
    from core.organizations.models import Membership

    org = _root().organization
    held = Membership.objects.filter(organization=org, is_owner=True).first()
    if held:
        return held.user
    user = User.objects.create_user(email="owner@amc-types.test", password="x")
    Membership.objects.create(user=user, organization=org, is_owner=True)
    return user


class TestFiledAtATerritory:
    """
    R4 (the owner, 2026-12-19): a dealership's people see their own types and
    the organisation's SHARED ones, never a sibling's nor an unshared one; they
    change only their own. The owner sees, files and changes any.
    """

    def test_a_dealerships_type_is_its_own(self, types):
        made = _new_type(types)  # planner A, placed at Dealer A, chose no territory
        assert made.status_code == status.HTTP_201_CREATED, made.json()
        body = made.json()
        assert (body["territory_id"], body["territory_name"], body["editable"]) == (
            str(_dealer("Dealer A").id),
            "Dealer A",
            True,
        )
        # Dealer B's planner neither lists it nor reaches it.
        theirs = _as(types["planner_b"]).get(f"{types['types']}/").json()
        assert "Gold" not in {row["name"] for row in theirs}
        url = f"{types['types']}/{body['id']}/"
        assert _as(types["planner_b"]).get(url).status_code == status.HTTP_404_NOT_FOUND
        assert _as(types["planner_b"]).patch(url, {"name": "x"}, format="json").status_code == 404
        # ...and may make their own "Gold": names are unique per territory.
        assert _new_type(types, user=types["planner_b"]).status_code == 201

    def test_an_unshared_organisation_type_does_not_exist_here(self, types):
        hidden = _at_the_root("Head office only", shared=False)
        rows = _as(types["planner_a"]).get(f"{types['types']}/").json()
        assert "Head office only" not in {row["name"] for row in rows}
        one = f"{types['types']}/{hidden}/"
        assert _as(types["planner_a"]).get(one).status_code == 404
        # The plan form agrees, and so does its save.
        assert _make(types, plan_type_id=hidden).status_code == 422

    def test_a_tick_does_not_widen_types(self, types):
        from core.organizations.models import MembershipAppAccess

        _new_type(types, user=types["planner_b"], name="Dealer B plan")
        grant = MembershipAppAccess.objects.get(
            membership__user=types["planner_a"], app_id=AppCode.DMS
        )
        grant.view_territories.create(territory=_dealer("Dealer B"))
        rows = _as(types["planner_a"]).get(f"{types['types']}/").json()
        assert "Dealer B plan" not in {row["name"] for row in rows}

    def test_the_owner_files_anywhere_and_shares_the_organisations(self, types):
        owner = _owner(types)
        places = _as(owner).get(f"{types['types']}/choices/territory/").json()
        assert {p["name"] for p in places} >= {"Dealer A", "Dealer B"}
        at_b = _new_type(types, user=owner, territory_id=str(_dealer("Dealer B").id))
        assert at_b.status_code == 201, at_b.json()
        assert (at_b.json()["territory_name"], at_b.json()["editable"]) == ("Dealer B", True)
        ours = _new_type(types, user=owner, name="Platinum", shared=True)
        assert ours.json()["territory_id"] == str(_root().id)
        assert ours.json()["shared"] is True
        rows = _as(types["planner_a"]).get(f"{types['types']}/").json()
        assert "Platinum" in {row["name"] for row in rows}

    def test_the_organisations_types_are_seen_below_and_not_changed_there(self, types):
        rows = {
            row["name"]: row
            for row in _as(types["planner_a"]).get(f"{types['types']}/").json()
        }
        root_type = rows["Comprehensive"]
        assert (root_type["territory_name"], root_type["editable"]) == (
            _root().display_name,
            False,
        )
        url = f"{types['types']}/{root_type['id']}/"
        assert _as(types["planner_a"]).get(url).status_code == 200
        assert _as(types["planner_a"]).patch(url, {"name": "x"}, format="json").status_code == 404
        assert _as(types["planner_a"]).delete(url).status_code == 404
        upload = _as(types["planner_a"]).post(
            f"{url}documents/",
            {"file": SimpleUploadedFile("t.pdf", b"%PDF"), "title": "T"},
            format="multipart",
        )
        assert upload.status_code == 404

    def test_new_type_is_filed_only_where_the_person_may_file(self, types):
        planner = types["planner_a"]
        mine = _new_type(types, territory_id=str(_dealer("Dealer A").id))
        assert mine.status_code == 201
        for elsewhere in (_dealer("Dealer B"), _root()):
            refused = _new_type(types, name=f"At {elsewhere.name}", territory_id=str(elsewhere.id))
            assert refused.status_code == status.HTTP_404_NOT_FOUND, elsewhere.name
        offered = _as(planner).get(f"{types['types']}/choices/territory/").json()
        assert [place["name"] for place in offered] == ["Dealer A"]
        # The field is for whoever may make a type.
        assert _as(types["viewer_a"]).get(
            f"{types['types']}/choices/territory/"
        ).status_code == status.HTTP_403_FORBIDDEN

    def test_the_plan_form_offers_the_plans_own_and_the_shared(self, types):
        _new_type(types, name="Dealer A plan")
        _new_type(types, user=types["planner_b"], name="Dealer B plan")
        offered = {
            row["name"]
            for row in _as(types["planner_a"]).get(f"{types['amc']}/choices/type/").json()
        }
        assert "Dealer A plan" in offered and "Comprehensive" in offered
        assert "Dealer B plan" not in offered
        # Edit: the plan's own territory decides, whoever asks.
        plan = _make(types).json()
        on_edit = {
            row["name"]
            for row in _as(types["planner_a"])
            .get(f"{types['amc']}/choices/type/", {"plan_id": plan["id"]})
            .json()
        }
        assert on_edit == offered
