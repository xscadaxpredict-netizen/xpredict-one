"""
TWO COMPANIES, KEPT APART IN EVERY APP (step 5 of "App access + SMS like DMS", 2026-12-26).

Dealers inside one company are kept apart by territory, and each app's tests pin
that. This is the wall above it: another company's people, roles and places do
not exist here, however much they may do at home. Records need no test of their
own -- each company has its own database (C1), and the middleware picks it from
the address -- so what is pinned is what lives in the shared one.
"""

from __future__ import annotations

import re
import uuid

import pytest
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, a_dms_position, add_dealer, joined, run_app_at
from core.organizations.api.base import OrgScopedAPIView
from core.organizations.models import (
    ActivationCode,
    Invitation,
    Membership,
    MembershipStatus,
    Position,
    Territory,
)
from core.organizations.services import create_app_role, grant_app_access, sign_up
from tests.test_app_access import ORG_ROUTES

pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
    pytest.mark.usefixtures("exact_sight"),
]

#: The apps with their own Users and Roles pages.
APPS = ["dms", "sms"]
A_PAGE = {"dms": "dms.enquiry.view", "sms": "sms.request.view"}
METHODS = ("get", "post", "put", "patch", "delete")


class Company:
    """A company with a dealer, one of its own roles in each app, and somebody who holds both."""

    def __init__(self, name):
        word = name.split()[0].lower()
        ActivationCode.objects.create(code=f"C-{word}")
        result = sign_up(
            activation_code=f"C-{word}",
            organization_name=name,
            email=f"owner@{word}.test",
            password="correct horse battery staple",
        )
        self.org = result.organization
        self.owner = Membership.objects.get(user=result.user)
        self.root = Territory.objects.root_for(self.org)
        self.dealer = add_dealer(organization=self.org, name=f"{name} Dealer")
        self.position = Position.objects.get(pk=a_dms_position(self.org))
        self.roles = {}
        self.worker = joined(self.org, f"worker@{word}.test")
        for app in APPS:
            run_app_at(app, self.dealer)
            self.roles[app] = create_app_role(
                actor=self.owner,
                organization=self.org,
                app=app,
                name=f"{name} viewer",
                description="",
                permissions=[A_PAGE[app]],
                shared=True,
            )
            grant_app_access(
                membership=self.worker,
                app=app,
                role=self.roles[app],
                territories=[self.dealer],
                position=self.position,
            )

    def settings(self, app, tail) -> str:
        return f"/api/v1/orgs/{self.org.slug}/{app}/settings/{tail}"

    def form(self, email, role, **more) -> dict:
        return {
            "first_name": "Asha",
            "last_name": "K",
            "email": email,
            "role": role.code,
            "position": str(self.position.pk),
            **more,
        }


@pytest.fixture
def ours():
    return Company("Acme Water")


@pytest.fixture
def rival():
    return Company("Rival Pumps")


def signed_in(membership) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=membership.user)
    return client


def test_a_rivals_owner_is_refused_at_every_address_of_ours(ours, rival):
    """
    EVERY address of every app and of the Admin panel, every method. The owner of
    another company holds everything THERE; here they are a stranger. The answer
    must be the membership's own, not a 404 for a record nobody has: an address
    that got past the wall would look the same otherwise.
    """
    client = signed_in(rival.owner)
    asked, past_the_wall = 0, []
    for route, view in ORG_ROUTES:
        if not (view and issubclass(view, OrgScopedAPIView)):
            continue
        url = "/" + re.sub(
            r"<(?:\w+:)?(\w+)>",
            lambda found: ours.org.slug if found[1] == "org_slug" else str(uuid.uuid4()),
            route,
        )
        for method in METHODS:
            if hasattr(view, method):
                asked += 1
                answer = getattr(client, method)(url, format="json")
                if (answer.status_code, answer.json().get("detail")) != (
                    404,
                    "Organization not found.",
                ):
                    past_the_wall.append((method, url, answer.status_code))
    assert asked > 400
    assert past_the_wall == []


@pytest.mark.parametrize("app", APPS)
class TestAnAppsUsersAndRoles:
    def test_their_people_and_roles_are_not_listed(self, ours, rival, app):
        client = signed_in(ours.owner)
        people = {row["email"] for row in client.get(ours.settings(app, "users/")).json()}
        roles = {row["name"] for row in client.get(ours.settings(app, "roles/")).json()}
        assert people == {"owner@acme.test", "worker@acme.test"}
        assert "Acme Water viewer" in roles
        assert "Rival Pumps viewer" not in roles

    def test_their_people_cannot_be_changed(self, ours, rival, app):
        client = signed_in(ours.owner)
        theirs = f"users/{rival.worker.pk}/"
        form = ours.form("worker@rival.test", ours.roles[app])
        answers = [
            client.put(ours.settings(app, theirs), form, format="json"),
            client.delete(ours.settings(app, theirs)),
            client.post(ours.settings(app, f"{theirs}deactivate/")),
            client.get(ours.settings(app, f"{theirs}roles/")),
        ]
        assert [answer.status_code for answer in answers] == [404] * 4
        assert rival.worker.grants.get(app_id=app).is_active

    def test_their_role_cannot_be_given_changed_or_deleted(self, ours, rival, app):
        client = signed_in(ours.owner)
        theirs = rival.roles[app]

        def give(code):
            form = {**ours.form("worker@acme.test", theirs), "role": code}
            answer = client.put(
                ours.settings(app, f"users/{ours.worker.pk}/"), form, format="json"
            )
            return answer.status_code, answer.json()["code"], answer.json()["detail"]

        given, never_was = give(theirs.code), give(f"{app}.custom_000000000000")
        changed = client.put(
            ours.settings(app, f"roles/{theirs.code}/"),
            {"name": "Mine now", "description": "", "permissions": [A_PAGE[app]]},
            format="json",
        )
        deleted = client.delete(ours.settings(app, f"roles/{theirs.code}/"))

        # The same words as for a role that never was: it is not confirmed to exist.
        assert given == never_was
        assert given[0] >= 400
        assert (changed.status_code, deleted.status_code) == (404, 404)
        assert ours.worker.grants.get(app_id=app).roles.get().role == ours.roles[app]
        theirs.refresh_from_db()
        assert theirs.name == "Rival Pumps viewer"

    def test_nobody_is_added_and_no_role_made_at_their_territory(self, ours, rival, app):
        client = signed_in(ours.owner)
        there = str(rival.dealer.pk)
        added = client.post(
            ours.settings(app, "users/"),
            ours.form("new@acme.test", ours.roles[app], territory=there),
            format="json",
        )
        made = client.post(
            ours.settings(app, "roles/"),
            {"name": "New", "description": "", "permissions": [A_PAGE[app]], "territory": there},
            format="json",
        )
        assert (added.status_code, made.status_code) == (404, 404)
        assert not Invitation.objects.filter(email="new@acme.test").exists()

    def test_somebody_in_both_brings_nothing_along(self, ours, rival, app):
        """The rival's OWNER, also a plain viewer here: a viewer is all they are here."""
        here = Membership.objects.create(
            user=rival.owner.user, organization=ours.org, status=MembershipStatus.ACTIVE
        )
        client = signed_in(here)
        assert client.get(ours.settings(app, "users/")).json()["code"] == "app_not_held"

        grant_app_access(
            membership=here,
            app=app,
            role=ours.roles[app],
            territories=[ours.dealer],
            position=ours.position,
        )
        assert client.get(ours.settings(app, "users/")).json()["code"] == "not_permitted"
        assert client.get(rival.settings(app, "users/")).status_code == 200
