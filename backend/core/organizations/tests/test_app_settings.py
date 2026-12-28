"""
AN APP'S OWN SETTINGS -> USERS & ROLES (the owner, 2026-12-24): one set of pages,
mounted for DMS and for SMS, each on its own people, roles and permissions.

Until then SMS's gear opened DMS's pages: a role changed "in SMS" changed DMS.
DMS's own rules are pinned in `products/dms/app_settings/tests/` and run through
these same views, so what is pinned here is that THE APP IS THE APP: nothing
crosses between the two, and SMS has every page and every rule DMS has.
"""

from __future__ import annotations

from typing import ClassVar

import pytest
from django.urls import get_resolver
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, a_dms_position, add_dealer, joined, run_app_at
from core.organizations.api import app_settings_views
from core.organizations.api.app_settings_urls import PAGES
from core.organizations.api.app_settings_views import AppSettingsView, AppUsersView
from core.organizations.models import (
    ActivationCode,
    GrantStatus,
    Invitation,
    Membership,
    MembershipAppAccess,
    Position,
    Territory,
)
from core.organizations.selectors import apps_open_to
from core.organizations.services import (
    accept_invitation,
    add_territory,
    create_app_role,
    grant_app_access,
    sign_up,
)
from core.permissions.models import Permission, Role, RolePermission

# `exact_sight`: ticks only where a test ticks, as in the app itself.
pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
    pytest.mark.usefixtures("exact_sight"),
]

BOTH = ["dms", "sms"]
OTHER = {"dms": "sms", "sms": "dms"}
MANAGES = [
    *(f"user.{act}" for act in ("view", "create", "update", "deactivate", "delete")),
    *(f"role.{act}" for act in ("view", "create", "update", "delete")),
]
A_PAGE = {"dms": "dms.enquiry.view", "sms": "sms.request.view"}


class Acme:
    """An organisation with both apps, a dealer and its branch where both run."""

    def __init__(self):
        ActivationCode.objects.create(code="C-ACME")
        result = sign_up(
            activation_code="C-ACME",
            organization_name="Acme Water",
            email="owner@acme.test",
            password="correct horse battery staple",
        )
        self.org = result.organization
        self.owner = Membership.objects.get(user=result.user)
        self.position = Position.objects.get(pk=a_dms_position(self.org))
        self.dealer = add_dealer(organization=self.org, name="Dealer A")
        self.branch = add_territory(
            organization=self.org, kind="branch", name="Branch A", parent_id=self.dealer.pk,
            code="BRA",
        )
        for app in BOTH:
            run_app_at(app, self.dealer, self.branch)
        self.client = APIClient()

    def role(self, app, name, *leaves) -> Role:
        """One of the organisation's own roles for `app`, shared with every territory."""
        return create_app_role(
            actor=self.owner,
            organization=self.org,
            app=app,
            name=name,
            description="",
            permissions=[A_PAGE[app], *(f"{app}.{leaf}" for leaf in leaves)],
            shared=True,
        )

    def person(self, name, place=None, **roles) -> Membership:
        """Somebody holding each app named, in that role: `person("ravi", sms=role)`."""
        joined(self.org, f"{name}@acme.test")
        for app, role in roles.items():
            grant_app_access(
                membership=self.fresh(name),
                app=app,
                role=role,
                territories=[place or Territory.objects.root_for(self.org)],
                position=self.position,
            )
        return self.fresh(name)

    def fresh(self, name) -> Membership:
        return Membership.objects.get(organization=self.org, user__email=f"{name}@acme.test")

    def grant(self, person, app) -> MembershipAppAccess:
        return MembershipAppAccess.objects.get(membership=person, app_id=app)

    def held(self, person, app) -> str | None:
        grant = MembershipAppAccess.objects.filter(membership=person, app_id=app).first()
        return grant.roles.get().role.name if grant else None

    def as_(self, membership) -> APIClient:
        self.client.force_authenticate(user=membership.user)
        return self.client

    def at(self, app, tail) -> str:
        return f"/api/v1/orgs/{self.org.slug}/{app}/settings/{tail}"

    def form(self, name, role, **more) -> dict:
        return {
            "first_name": name.title(),
            "last_name": "K",
            "email": f"{name}@acme.test",
            "role": role.code,
            "position": str(self.position.pk),
            **more,
        }

    def emails(self, viewer, app) -> set[str]:
        answer = self.as_(viewer).get(self.at(app, "users/"))
        assert answer.status_code == 200, answer.content
        return {row["email"].split("@")[0] for row in answer.json()}


@pytest.fixture
def acme():
    return Acme()


def _mounted(app) -> dict:
    """The settings views mounted for `app`, by the route under `settings/`."""
    found = {}

    def walk(patterns, before=""):
        for pattern in patterns:
            route = before + str(pattern.pattern)
            if hasattr(pattern, "url_patterns"):
                walk(pattern.url_patterns, route)
                continue
            view = getattr(pattern.callback, "view_class", None)
            if view is not None and issubclass(view, AppSettingsView):
                _head, _, tail = route.partition(f"/{app}/settings/")
                if tail:
                    found[tail] = view

    walk(get_resolver().url_patterns)
    return found


class TestThePages:
    @pytest.mark.parametrize("app", BOTH)
    def test_every_page_is_there_and_asks_that_apps_own_permissions(self, app):
        views = _mounted(app)
        assert set(views) == {route for route, _view, _name in PAGES}
        real = set(Permission.objects.filter(app_id=app).values_list("code", flat=True))
        for route, view in views.items():
            assert view.app == app, route
            asked = {
                *view.required_permissions,
                *view.required_any_permission,
                *(code for codes in view.method_permissions.values() for code in codes),
            }
            assert asked, route
            assert asked <= real, route

    def test_a_page_mounted_for_no_app_is_an_error_never_open(self):
        assert AppUsersView.required_permissions is None
        with pytest.raises(Exception, match="must say what it `needs`"):
            AppSettingsView.for_app("sms")

    def test_no_page_was_left_out(self):
        pages = {
            view
            for view in vars(app_settings_views).values()
            if isinstance(view, type)
            and issubclass(view, AppSettingsView)
            and view is not AppSettingsView
        }
        assert pages == {view for _route, view, _name in PAGES}


@pytest.mark.parametrize("app", BOTH)
class TestWhoMayOpenThem:
    def test_the_other_apps_admin_may_not(self, acme, app):
        """Managing DMS's people gives nothing in SMS, holding SMS or not."""
        other = OTHER[app]
        boss = acme.person("boss", **{other: acme.role(other, "Boss", *MANAGES)})
        for tail in ("users/", "roles/"):
            answer = acme.as_(boss).get(acme.at(app, tail))
            assert (answer.status_code, answer.json()["code"]) == (403, "app_not_held")

        both = acme.person(
            "both",
            **{other: Role.objects.get(name="Boss", app_id=other), app: acme.role(app, "Viewer")},
        )
        for tail in ("users/", "roles/", "role-builder/", "invite-roles/"):
            assert acme.as_(both).get(acme.at(app, tail)).status_code == 403, tail

    def test_each_act_is_its_own_permission(self, acme, app):
        looker = acme.person("looker", **{app: acme.role(app, "Looker", "user.view", "role.view")})
        low = acme.role(app, "Low")
        ravi = acme.person("ravi", **{app: low})
        client = acme.as_(looker)
        assert client.get(acme.at(app, "users/")).status_code == 200
        assert client.get(acme.at(app, "roles/")).status_code == 200
        body = acme.form("new", low)
        one = acme.at(app, f"users/{ravi.pk}/")
        for answer in (
            client.post(acme.at(app, "users/"), body, format="json"),
            client.put(one, acme.form("ravi", low), format="json"),
            client.delete(one),
            client.post(f"{one}deactivate/"),
            client.post(acme.at(app, "roles/"), {"name": "X", "permissions": []}, format="json"),
            client.delete(acme.at(app, f"roles/{low.code}/")),
        ):
            assert answer.status_code == 403, answer.content
        assert acme.held(ravi, app) == "Low"


@pytest.mark.parametrize("app", BOTH)
class TestUsers:
    def test_only_the_people_of_that_app_with_their_role_in_it(self, acme, app):
        other = OTHER[app]
        acme.person("here", **{app: acme.role(app, "Here")})
        acme.person("there", **{other: acme.role(other, "There")})
        acme.person(
            "both",
            **{
                app: Role.objects.get(name="Here", app_id=app),
                other: Role.objects.get(name="There", app_id=other),
            },
        )
        rows = acme.as_(acme.owner).get(acme.at(app, "users/")).json()
        assert {row["email"].split("@")[0]: (row["role"] or {}).get("name") for row in rows} == {
            "owner": None,  # everything by rule: the row says "Owner"
            "here": "Here",
            "both": "Here",
        }

    def test_add_user_gives_that_app_alone(self, acme, app):
        role = acme.role(app, "Installer")
        made = acme.as_(acme.owner).post(
            acme.at(app, "users/"),
            acme.form("priya", role, territory=str(acme.dealer.pk)),
            format="json",
        )
        assert made.status_code == 201, made.json()
        assert (made.json()["status"], made.json()["role"]["name"]) == ("pending", "Installer")
        link = acme.client.get(acme.at(app, f"users/{made.json()['id']}/invite-link/"))
        assert link.status_code == 200
        # Not a person of the other app, so its door does not know them.
        door = acme.client.get(acme.at(OTHER[app], f"users/{made.json()['id']}/invite-link/"))
        assert door.status_code == 404

        invitation = Invitation.objects.get(pk=made.json()["id"])
        accept_invitation(
            token=invitation.token, password="correct horse battery staple", user=None
        )

        priya = acme.fresh("priya")
        assert set(apps_open_to(priya)) == {app}
        [placed] = acme.grant(priya, app).territories.all()
        assert placed.territory_id == acme.dealer.pk

    def test_edit_changes_that_app_and_not_the_other(self, acme, app):
        other = OTHER[app]
        roles = {app: acme.role(app, "Junior"), other: acme.role(other, "Clerk")}
        senior = acme.role(app, "Senior")
        ravi = acme.person("ravi", place=acme.dealer, **roles)

        saved = acme.as_(acme.owner).put(
            acme.at(app, f"users/{ravi.pk}/"),
            acme.form("ravi", senior, can_see=[str(acme.branch.pk)]),
            format="json",
        )

        assert saved.status_code == 200, saved.json()
        assert [place["name"] for place in saved.json()["can_see"]] == ["Branch A"]
        assert (acme.held(ravi, app), acme.held(ravi, other)) == ("Senior", "Clerk")
        assert acme.grant(ravi, app).view_territories.count() == 1
        assert acme.grant(ravi, other).view_territories.count() == 0

    def test_the_other_apps_role_is_no_role_here(self, acme, app):
        ravi = acme.person("ravi", **{app: acme.role(app, "Junior")})
        theirs = acme.role(OTHER[app], "Clerk")
        refused = acme.as_(acme.owner).put(
            acme.at(app, f"users/{ravi.pk}/"), acme.form("ravi", theirs), format="json"
        )
        assert refused.status_code == 409
        assert acme.held(ravi, app) == "Junior"

    def test_switching_off_and_removing_leave_the_other_app(self, acme, app):
        other = OTHER[app]
        ravi = acme.person("ravi", **{app: acme.role(app, "A"), other: acme.role(other, "B")})
        one = acme.at(app, f"users/{ravi.pk}/")
        client = acme.as_(acme.owner)

        assert client.post(f"{one}deactivate/").status_code == 200
        assert acme.grant(ravi, app).status == GrantStatus.DISABLED
        assert acme.grant(ravi, other).status == GrantStatus.ACTIVE
        assert client.post(f"{one}activate/").status_code == 200

        assert client.delete(one).status_code == 204
        assert (acme.held(ravi, app), acme.held(ravi, other)) == (None, "B")

    def test_only_people_and_roles_below_their_own(self, acme, app):
        """The order is the app's own (2026-12-23): Lead, then Junior."""
        lead, junior = acme.role(app, "Lead", *MANAGES), acme.role(app, "Junior")
        boss = acme.person("boss", **{app: lead})
        equal = acme.person("equal", **{app: lead})
        below = acme.person("below", **{app: junior})
        client = acme.as_(boss)

        def edit(person, name, role):
            return client.put(
                acme.at(app, f"users/{person.pk}/"), acme.form(name, role), format="json"
            )

        assert edit(below, "below", junior).status_code == 200
        for refused in (edit(below, "below", lead), edit(equal, "equal", junior)):
            assert (refused.status_code, refused.json()["code"]) == (403, "role_not_below_yours")
        # The app's Admin gives no other Admin, and never the Owner role.
        admin = Role.objects.get(code=f"{app}.admin")
        head = acme.person("head", **{app: admin})
        for role in (admin, Role.objects.get(code=f"{app}.owner")):
            root = str(Territory.objects.root_for(acme.org).pk)
            asked = acme.as_(head).post(
                acme.at(app, "users/"), acme.form("new", role, territory=root), format="json"
            )
            assert asked.status_code in (403, 409), role.code
        assert not Invitation.objects.filter(organization=acme.org).exists()


@pytest.mark.parametrize("app", BOTH)
class TestHowFarAnAppsAdminReaches:
    """Their territory and what is ticked for them IN THAT APP (2026-12-24)."""

    @pytest.fixture
    def scene(self, acme, app):
        manager = acme.person(
            "manager",
            place=acme.dealer,
            **{code: acme.role(code, "Lead", *MANAGES) for code in BOTH},
        )
        junior = acme.role(app, "Junior")
        acme.person("near", place=acme.dealer, **{app: junior})
        far = acme.person("far", place=acme.branch, **{app: junior})
        invited = acme.as_(acme.owner).post(
            acme.at(app, "users/"),
            acme.form("invited", junior, territory=str(acme.branch.pk)),
            format="json",
        )
        assert invited.status_code == 201, invited.json()
        return manager, far, invited.json()["id"]

    def test_a_tick_in_the_other_app_reaches_nobody_here(self, acme, app, scene):
        manager, far, invited = scene
        acme.grant(manager, OTHER[app]).view_territories.create(territory=acme.branch)
        manager = acme.fresh("manager")

        assert acme.emails(manager, app) == {"manager", "near"}
        client = acme.as_(manager)
        junior = Role.objects.get(name="Junior", app_id=app)
        one = acme.at(app, f"users/{far.pk}/")
        assert client.put(one, acme.form("far", junior), format="json").status_code == 404
        assert client.delete(one).status_code == 404
        assert client.post(f"{one}deactivate/").status_code == 404
        assert client.get(acme.at(app, f"users/{invited}/invite-link/")).status_code == 404
        assert client.post(acme.at(app, f"users/{invited}/resend-invitation/")).status_code == 404
        places = client.get(acme.at(app, "invite-territories/")).json()
        assert [t["name"] for t in places["territories"]] == ["Dealer A"]
        body = acme.form("new", junior, territory=str(acme.branch.pk))
        assert client.post(acme.at(app, "users/"), body, format="json").status_code == 404
        assert acme.held(far, app) == "Junior"

    def test_a_tick_in_this_one_does(self, acme, app, scene):
        manager, far, invited = scene
        acme.grant(manager, app).view_territories.create(territory=acme.branch)
        manager = acme.fresh("manager")

        assert acme.emails(manager, app) == {"manager", "near", "far", "invited"}
        client = acme.as_(manager)
        assert client.get(acme.at(app, f"users/{invited}/invite-link/")).status_code == 200
        assert client.delete(acme.at(app, f"users/{far.pk}/")).status_code == 204


@pytest.mark.parametrize("app", BOTH)
class TestAnAppsAdminAtTheOrganisation:
    """
    THE SAME RULE THERE (the owner, 2026-12-28): the organisation is a business
    like any other, so its app admin reaches the people working AT it and at
    what is ticked for them -- no longer everybody under it.
    """

    @pytest.fixture
    def scene(self, acme, app):
        head = acme.person("head", **{app: Role.objects.get(code=f"{app}.admin")})
        junior = acme.role(app, "Junior")
        acme.person("colleague", **{app: junior})
        far = acme.person("far", place=acme.dealer, **{app: junior})
        acme.person("further", place=acme.branch, **{app: junior})
        # Holding the app and placed nowhere yet.
        grant_app_access(
            membership=joined(acme.org, "nowhere@acme.test"),
            app=app,
            role=junior,
            territories=[],
            position=acme.position,
        )
        return head, far, junior

    def test_sees_their_colleagues_and_the_owner_and_nobody_below(self, acme, app, scene):
        head, _far, _junior = scene
        assert acme.emails(head, app) == {"owner", "head", "colleague"}
        assert acme.emails(acme.owner, app) == {
            "owner", "head", "colleague", "far", "further", "nowhere",
        }

    def test_and_changes_nobody_they_do_not_see(self, acme, app, scene):
        head, far, junior = scene
        client, one = acme.as_(head), acme.at(app, f"users/{far.pk}/")
        assert client.put(one, acme.form("far", junior), format="json").status_code == 404
        assert client.post(f"{one}deactivate/").status_code == 404
        assert client.delete(one).status_code == 404
        assert acme.held(far, app) == "Junior"

        colleague = acme.fresh("colleague")
        mine = acme.at(app, f"users/{colleague.pk}/")
        assert client.put(mine, acme.form("colleague", junior), format="json").status_code == 200
        assert client.post(f"{mine}deactivate/").status_code == 200

    def test_a_tick_adds_that_business_exactly(self, acme, app, scene):
        head, far, _junior = scene
        acme.grant(head, app).view_territories.create(territory=acme.dealer)
        head = acme.fresh("head")
        # The dealer's, not its branch's.
        assert acme.emails(head, app) == {"owner", "head", "colleague", "far"}
        one = acme.at(app, f"users/{far.pk}/")
        assert acme.as_(head).post(f"{one}deactivate/").status_code == 200

    def test_adds_people_only_where_they_see_them(self, acme, app, scene):
        head, _far, junior = scene
        root = Territory.objects.root_for(acme.org)
        client, users = acme.as_(head), acme.at(app, "users/")

        places = client.get(acme.at(app, "invite-territories/")).json()
        assert places["required"] is True
        assert [t["id"] for t in places["territories"]] == [str(root.pk)]

        def add(name, **where):
            return client.post(users, acme.form(name, junior, **where), format="json")

        assert add("lost").status_code == 422  # they would vanish from this list
        assert add("lost", territory=str(acme.dealer.pk)).status_code == 404
        assert add("new", territory=str(root.pk)).status_code == 201
        assert "new" in acme.emails(head, app)

    def test_nobody_below_reaches_the_organisations_people(self, acme, app, scene):
        lead = acme.role(app, "Lead", *MANAGES)
        acme.person("manager", place=acme.dealer, **{app: lead})
        assert acme.emails(acme.fresh("manager"), app) == {"manager", "far"}

    def test_an_admin_panel_role_there_still_reaches_everybody(self, acme, app, scene):
        head, _far, _junior = scene
        grant_app_access(
            membership=head,
            app="admin",
            role=Role.objects.get(code="admin.org_admin"),
            territories=[Territory.objects.root_for(acme.org)],
        )
        assert acme.emails(acme.fresh("head"), app) == {
            "owner", "head", "colleague", "far", "further", "nowhere",
        }


@pytest.mark.parametrize("app", BOTH)
class TestRoles:
    NEW: ClassVar[dict] = {"name": "Desk", "description": "Answers the phone", "shared": True}

    def make(self, acme, app, *codes, **more):
        body = {**self.NEW, "permissions": list(codes), **more}
        return acme.as_(acme.owner).post(acme.at(app, "roles/"), body, format="json")

    def test_a_new_role_is_that_apps_and_does_what_it_says(self, acme, app):
        made = self.make(acme, app, A_PAGE[app])
        assert made.status_code == 201, made.json()
        code = made.json()["code"]
        assert code.startswith(f"{app}.custom_")
        role = Role.objects.get(code=code)
        assert (role.app_id, role.organization_id) == (app, acme.org.id)
        assert [p.code for p in role.permissions.all()] == [A_PAGE[app]]
        names = {
            listed: {
                row["name"]
                for row in acme.as_(acme.owner).get(acme.at(listed, "roles/")).json()
            }
            for listed in BOTH
        }
        assert "Desk" in names[app]
        assert "Desk" not in names[OTHER[app]]

    def test_the_list_starts_with_the_apps_owner_and_admin(self, acme, app):
        rows = acme.as_(acme.owner).get(acme.at(app, "roles/")).json()
        assert [rows[0]["code"], rows[1]["code"]] == [f"{app}.owner", f"{app}.admin"]
        assert all(row["code"].startswith(f"{app}.") for row in rows)

    def test_the_other_apps_permission_is_refused(self, acme, app):
        refused = self.make(acme, app, A_PAGE[app], A_PAGE[OTHER[app]])
        assert refused.status_code == 422, refused.json()
        assert not Role.objects.filter(name="Desk").exists()

    def test_the_same_name_in_both_apps_is_fine_and_the_owners_is_not(self, acme, app):
        assert self.make(acme, app, A_PAGE[app]).status_code == 201
        assert self.make(acme, OTHER[app], A_PAGE[OTHER[app]]).status_code == 201
        for taken in ("Desk", "owner", f"{app} admin"):
            assert self.make(acme, app, A_PAGE[app], name=taken).status_code == 409, taken

    def test_the_other_apps_role_is_not_found(self, acme, app):
        theirs = acme.role(OTHER[app], "Theirs")
        client = acme.as_(acme.owner)
        one = acme.at(app, f"roles/{theirs.code}/")
        body = {"name": "Mine", "description": "", "permissions": [A_PAGE[app]]}
        assert client.put(one, body, format="json").status_code == 404
        assert client.delete(one).status_code == 404
        assert client.post(f"{one}move/", {"direction": "up"}, format="json").status_code == 404
        assert Role.objects.filter(pk=theirs.pk, name="Theirs").exists()

    def test_edit_move_and_delete(self, acme, app):
        first, second = acme.role(app, "First"), acme.role(app, "Second")
        client = acme.as_(acme.owner)
        moved = client.post(
            acme.at(app, f"roles/{second.code}/move/"), {"direction": "up"}, format="json"
        )
        own = [row["name"] for row in moved.json() if not row["built_in"]]
        assert own.index("Second") < own.index("First")
        edited = client.put(
            acme.at(app, f"roles/{first.code}/"),
            {"name": "Renamed", "description": "", "permissions": [A_PAGE[app]]},
            format="json",
        )
        assert edited.json()["name"] == "Renamed"
        acme.person("ravi", **{app: first})
        held = client.delete(acme.at(app, f"roles/{first.code}/"))
        assert (held.status_code, held.json()["code"]) == (409, "role_in_use")
        assert client.delete(acme.at(app, f"roles/{second.code}/")).status_code == 204

    def test_the_builder_draws_that_apps_pages(self, acme, app):
        builder = acme.as_(acme.owner).get(acme.at(app, "role-builder/")).json()
        drawn = {
            action["permission"]
            for module in builder["modules"]
            for row in module["rows"]
            for action in row["actions"]
        }
        on_the_tree = Permission.objects.filter(app_id=app, section__isnull=False)
        assert drawn == set(on_the_tree.values_list("code", flat=True))
        templates = {template["code"] for template in builder["templates"]}
        assert f"{app}.admin" in templates
        assert all(code.startswith(f"{app}.") for code in templates)


def test_a_role_made_in_sms_opens_exactly_its_pages_there(acme):
    """End to end: built in SMS -> Roles, given in SMS -> Users, used in SMS."""
    made = acme.as_(acme.owner).post(
        acme.at("sms", "roles/"),
        {"name": "Desk", "description": "", "permissions": ["sms.request.view"], "shared": True},
        format="json",
    )
    role = Role.objects.get(code=made.json()["code"])
    meena = acme.person("meena", place=acme.dealer, sms=role)
    me = acme.as_(meena).get("/api/v1/me/").json()
    [org] = me["memberships"]
    sms = next(app for app in org["apps"] if app["key"] == "sms")
    assert sms["permissions"] == ["sms.request.view"]
    assert acme.client.get(acme.at("sms", "users/")).status_code == 403


def test_smss_admin_holds_every_page_of_its_settings():
    """The nine are SMS Admin's from `permissions/0056`: nothing to seed for these pages."""
    held = set(
        RolePermission.objects.filter(role__code="sms.admin").values_list(
            "permission__code", flat=True
        )
    )
    assert {f"sms.{leaf}" for leaf in MANAGES} <= held
