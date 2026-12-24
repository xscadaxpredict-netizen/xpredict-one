"""
DMS's OWN AMC Types endpoints (`/dms/amc-types/`, 2026-12-17): the same master as
SMS's, behind DMS's `dms.amc_type.*` permissions. (Restored from the DMS tests of
the old Site Services; AMC plans themselves are SMS's and tested there.)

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
from products.sms.site_services.tests.test_amc_plans_api import (  # noqa: F401 -- fixtures
    _make,
    world,
)
from products.sms.site_services.tests.test_requests_api import _as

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
    # DMS settings -> AMC Types: DMS's OWN views, checking DMS's permissions (2026-12-17).
    base = world["amc"].replace("/sms/amc-plans", "/dms/amc-types")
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

    def test_dms_owner_and_dms_admin_alone_hold_them(self, types):
        """The two roles DMS ships hold everything in DMS (2026-12-17)."""
        for role in Role.objects.filter(app_id=AppCode.DMS, organization_id__isnull=True):
            held = set(role.permissions.values_list("code", flat=True)) & set(TYPE_PERMISSIONS)
            wanted = set(TYPE_PERMISSIONS) if role.code in ("dms.owner", "dms.admin") else set()
            assert held == wanted, role.code


def _dealer(name):
    from core.organizations.models import Territory

    return Territory.objects.get(name=name)


def _root():
    from core.organizations.models import Territory

    return Territory.objects.get(is_root=True)


class TestFiledAtATerritory:
    """
    THE OWNER, 2026-12-08: a type is filed at a territory and offered there and
    below. A dealership's people see their own types and those above them (the
    organisation's), never a sibling dealership's; they change only their own.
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
