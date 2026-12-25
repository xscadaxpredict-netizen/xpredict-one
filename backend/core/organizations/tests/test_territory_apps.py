"""
APPS PER TERRITORY (T3, the manager's review, the owner 2026-12-12/14).

- Each territory runs the apps switched on there, ON ITS OWN; the
  organisation runs every app it subscribes to.
- A territory's apps are always among its parent's: switching on asks the
  parent; switching off at a parent is refused while a territory below runs
  it; a move is refused when the new parent lacks one; unsubscribing is
  refused while any territory runs it.
- Switching off is refused while people are placed there in it or its records
  are filed there -- with the counts.
- Records are filed only where their app runs (`home_for()`).

Every test here starts from territories that run NOTHING
(`territories_run_nothing`), unlike the rest of the suite, where every
territory a test builds runs DMS (conftest).
"""

from __future__ import annotations

import importlib
import uuid
from contextlib import contextmanager

import pytest
from django.apps import apps as django_apps
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, a_customer, kind_under
from core.accounts.models import User
from core.api import home_for
from core.billing.models import AppSubscription, SubscriptionStatus
from core.organizations.exceptions import (
    AppAlreadyRunsHereError,
    AppInUseHereError,
    AppNotRunByParentError,
    AppNotRunningHereError,
    AppRunsAtTerritoriesError,
    AppRunsBelowError,
    MoveLosesAppError,
    TerritoryIsTheOrganisationError,
)
from core.organizations.models import (
    ActivationCode,
    Membership,
    Territory,
    TerritoryApp,
    TerritoryKind,
)
from core.organizations.selectors import apps_running_at
from core.organizations.services import (
    add_territory,
    edit_territory,
    grant_app_access,
    sign_up,
    switch_off_app,
    switch_on_app,
)
from core.permissions.models import AppCode, Role
from products.dms.sales.models import Enquiry
from shared.base_models import people_scope, territory_scope
from shared.exceptions import NotFoundError

pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
    pytest.mark.usefixtures("territories_run_nothing"),
]

SEED = importlib.import_module("core.organizations.migrations.0035_territory_apps")


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def found(
    name="Acme Water", email="owner@acme.test", code="CODE-ACME", own_database=True, **signup
):
    """
    An organisation subscribed to sign-up's apps and CRM. Only one
    organisation may use the test tenant database: a second says
    `own_database=False`.
    """
    ActivationCode.objects.create(code=code)
    result = sign_up(
        activation_code=code,
        organization_name=name,
        email=email,
        password="correct horse battery staple",
        **signup,
    )
    if own_database:
        result.organization.db_name = TEST_TENANT_ALIAS
        result.organization.save(update_fields=["db_name"])
    AppSubscription.objects.get_or_create(organization=result.organization, app_id=AppCode.CRM)
    return result


def root(result):
    return Territory.objects.root_for(result.organization)


def box(result, name, parent=None, kind=None, apps=()):
    kind = kind or kind_under(parent)
    territory = add_territory(
        organization=result.organization,
        kind=kind,
        name=name,
        parent_id=parent.pk if parent else None,
        gstin="27AAPFU0939F1ZV" if kind == TerritoryKind.DEALER else "",
    )
    # Its apps after it is made: a new territory has no location until it is
    # assigned one (2026-12-22) -- the conftest hook does that here.
    for app in apps:
        if not TerritoryApp.objects.filter(territory=territory, app_id=app).exists():
            switch_on_app(territory=territory, app=app)
    return territory


def runs(territory) -> set[str]:
    return set(TerritoryApp.objects.filter(territory=territory).values_list("app", flat=True))


def member(result, *, email, places, role_code="dms.manager", app=AppCode.DMS):
    user = User.objects.create_user(email=email, password="x")
    membership = Membership.objects.create(user=user, organization=result.organization)
    grant_app_access(
        membership=membership, app=app, role=Role.objects.get(code=role_code), territories=places
    )
    return membership


@contextmanager
def tenant():
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        with territory_scope(None), people_scope(None):
            yield
    finally:
        current_tenant_db.reset(token)


def an_enquiry_at(territory):
    with tenant():
        return Enquiry.objects.create(
            territory_id=territory.pk,
            enquiry_no=f"ENQ/TEST/{uuid.uuid4().hex[:12]}",
            customer=a_customer(territory.pk),
            created_by_user_id=uuid.uuid4(),
        )


class TestWhatRunsWhere:
    def test_the_organisation_runs_what_it_subscribes_to_and_the_admin_panel(self):
        result = found(subscribed_apps=(AppCode.DMS,))
        assert apps_running_at(root(result)) == {"dms", "crm", "admin"}

    def test_a_new_territory_runs_nothing_until_switched_on(self):
        result = found()
        north = box(result, "North")
        assert apps_running_at(north) == set()

    def test_a_new_territory_may_start_with_its_parent_s_apps(self):
        result = found()
        north = box(result, "North", apps=["dms"])
        delhi = box(result, "Delhi Motors", north, apps=["dms"])
        assert runs(north) == {"dms"}
        assert runs(delhi) == {"dms"}

    def test_a_territory_may_not_run_an_app_its_parent_lacks(self):
        result = found()
        north = box(result, "North", apps=["dms"])

        with pytest.raises(AppNotRunByParentError) as refused:
            box(result, "Delhi Motors", north, apps=["dms", "crm"])

        assert "North" in refused.value.message
        assert "crm" not in runs(Territory.objects.get(name="Delhi Motors"))

    def test_nor_an_app_the_organisation_does_not_subscribe_to(self):
        result = found(subscribed_apps=(AppCode.DMS,))
        with pytest.raises(AppNotRunByParentError) as refused:
            box(result, "North", apps=["inventory"])
        assert "does not subscribe" in refused.value.message


class TestSwitchOn:
    def test_nothing_passes_down_by_itself(self):
        result = found()
        north = box(result, "North")
        delhi = box(result, "Delhi Motors", north)

        switch_on_app(territory=north, app="crm")

        assert runs(north) == {"crm"}
        assert runs(delhi) == set()

    def test_only_an_app_its_parent_runs(self):
        result = found()
        north = box(result, "North", apps=["dms"])
        delhi = box(result, "Delhi Motors", north)

        with pytest.raises(AppNotRunByParentError):
            switch_on_app(territory=delhi, app="crm")
        switch_on_app(territory=delhi, app="dms")

        assert runs(delhi) == {"dms"}

    def test_twice_is_refused(self):
        result = found()
        north = box(result, "North", apps=["dms"])
        with pytest.raises(AppAlreadyRunsHereError):
            switch_on_app(territory=north, app="dms")

    def test_the_admin_panel_too_but_never_an_unknown_app(self):
        """TB1 (2026-12-16): territory admins need the Admin panel at their territory."""
        result = found()
        north = box(result, "North")
        switch_on_app(territory=north, app=AppCode.ADMIN)
        assert runs(north) == {"admin"}
        with pytest.raises(NotFoundError):
            switch_on_app(territory=north, app="nope")

    def test_never_at_the_organisation(self):
        result = found()
        with pytest.raises(TerritoryIsTheOrganisationError):
            switch_on_app(territory=root(result), app="crm")


class TestSwitchOff:
    def test_a_clear_territory_switches_off(self):
        result = found()
        north = box(result, "North", apps=["dms", "crm"])

        with tenant():
            switch_off_app(territory=north, app="crm")

        assert runs(north) == {"dms"}

    def test_refused_while_a_territory_below_runs_it_naming_it(self):
        result = found()
        north = box(result, "North", apps=["dms"])
        box(result, "Delhi Motors", north, apps=["dms"])

        with pytest.raises(AppRunsBelowError) as refused:
            switch_off_app(territory=north, app="dms")

        assert "Delhi Motors" in refused.value.message
        assert runs(north) == {"dms"}

    def test_refused_while_people_are_placed_here_in_it_with_the_count(self):
        result = found()
        north = box(result, "North", apps=["dms"])
        member(result, email="a@acme.test", places=[north])
        member(result, email="b@acme.test", places=[north])

        with tenant(), pytest.raises(AppInUseHereError) as refused:
            switch_off_app(territory=north, app="dms")

        assert "2 people" in refused.value.message
        assert runs(north) == {"dms"}

    def test_refused_while_its_records_are_filed_here_with_the_count(self):
        result = found()
        north = box(result, "North", apps=["dms"])
        an_enquiry_at(north)

        with tenant(), pytest.raises(AppInUseHereError) as refused:
            switch_off_app(territory=north, app="dms")

        # The enquiry and its customer: both DMS records filed at North.
        assert "2 records filed here" in refused.value.message
        assert runs(north) == {"dms"}

    def test_another_app_s_people_and_records_do_not_count(self):
        result = found()
        north = box(result, "North", apps=["dms", "crm"])
        member(result, email="a@acme.test", places=[north])
        an_enquiry_at(north)

        with tenant():
            switch_off_app(territory=north, app="crm")

        assert runs(north) == {"dms"}

    def test_an_app_that_does_not_run_here_is_not_found(self):
        result = found()
        north = box(result, "North")
        with pytest.raises(NotFoundError):
            switch_off_app(territory=north, app="dms")


class TestMoving:
    def test_refused_when_the_new_parent_lacks_one_of_its_apps(self):
        result = found()
        north = box(result, "North", apps=["dms", "crm"])
        south = box(result, "South", apps=["dms"])
        delhi = box(result, "Delhi Motors", north, apps=["crm"])

        with pytest.raises(MoveLosesAppError) as refused:
            edit_territory(territory=delhi, parent_id=south.pk)

        assert "South" in refused.value.message
        delhi.refresh_from_db()
        assert delhi.path.startswith(north.path)

    def test_allowed_when_the_new_parent_runs_them(self):
        result = found()
        north = box(result, "North", apps=["dms"])
        south = box(result, "South", apps=["dms"])
        delhi = box(result, "Delhi Motors", north, apps=["dms"])

        edit_territory(territory=delhi, parent_id=south.pk)

        delhi.refresh_from_db()
        assert delhi.path.startswith(south.path)

    def test_under_the_organisation_any_subscribed_app_is_fine(self):
        result = found()
        north = box(result, "North", apps=["crm"])
        # A warehouse: it may sit under a dealer and under the organisation.
        delhi = box(result, "Delhi Motors", north, kind=TerritoryKind.WAREHOUSE, apps=["crm"])

        edit_territory(territory=delhi, parent_id=None)

        delhi.refresh_from_db()
        assert delhi.depth == 2


class TestUnsubscribing:
    def test_refused_while_a_territory_runs_the_app_naming_it(self):
        result = found()
        box(result, "North", apps=["crm"])
        subscription = AppSubscription.objects.get(
            organization=result.organization, app_id=AppCode.CRM
        )

        subscription.status = SubscriptionStatus.CANCELLED
        with pytest.raises(AppRunsAtTerritoriesError) as refused:
            subscription.save()
        with pytest.raises(AppRunsAtTerritoriesError):
            subscription.delete()

        assert "North" in refused.value.message
        subscription.refresh_from_db()
        assert subscription.status == SubscriptionStatus.ACTIVE

    def test_allowed_once_no_territory_runs_it(self):
        result = found()
        north = box(result, "North", apps=["crm"])
        with tenant():
            switch_off_app(territory=north, app="crm")
        subscription = AppSubscription.objects.get(
            organization=result.organization, app_id=AppCode.CRM
        )

        subscription.status = SubscriptionStatus.CANCELLED
        subscription.save()

        subscription.refresh_from_db()
        assert subscription.status == SubscriptionStatus.CANCELLED


class TestFiledOnlyWhereTheAppRuns:
    def test_a_requested_territory_that_does_not_run_the_app_is_ignored(self):
        """`X-Unit-Id` naming a branch below one's place that does not run DMS."""
        result = found()
        north = box(result, "North", apps=["dms"])
        quiet = box(result, "Quiet Branch", north, kind=TerritoryKind.BRANCH)
        person = member(result, email="a@acme.test", places=[north])

        home = home_for(
            Enquiry,
            membership=person,
            organization=result.organization,
            requested=str(quiet.pk),
            app=AppCode.DMS,
        )

        assert home == north.pk


class TestTheSeed:
    def test_dms_is_switched_on_at_every_territory_but_the_organisation(self):
        """`organizations/0035`: every territory was DMS's, so DMS runs at each."""
        result = found()
        north = box(result, "North")
        delhi = box(result, "Delhi Motors", north)
        TerritoryApp.objects.all().delete()

        SEED.switch_on_dms_everywhere(django_apps, None)

        assert runs(north) == {"dms"}
        assert runs(delhi) == {"dms"}
        assert runs(root(result)) == set()


# --- The endpoints --------------------------------------------------------------------


def apps_url(result, territory, app=""):
    base = f"/api/v1/orgs/{result.organization.slug}/admin/territories/{territory.pk}/apps/"
    return f"{base}{app}/" if app else base


def admin_member(result, email="admin@acme.test"):
    return member(
        result,
        email=email,
        places=[root(result)],
        role_code="admin.org_admin",
        app=AppCode.ADMIN,
    )


class TestTheEndpoints:
    def test_an_organisation_admin_switches_on_and_off(self, client):
        result = found()
        north = box(result, "North")
        client.force_authenticate(user=admin_member(result).user)

        on = client.post(apps_url(result, north), {"app": "crm"}, format="json")
        assert on.status_code == 200, on.content
        assert [a["code"] for a in on.json()["apps"]] == ["crm"]

        off = client.delete(apps_url(result, north, "crm"))
        assert off.status_code == 200, off.content
        assert off.json()["apps"] == []

    def test_a_refusal_says_why(self, client):
        result = found()
        north = box(result, "North", apps=["dms"])
        member(result, email="a@acme.test", places=[north])
        client.force_authenticate(user=result.user)

        response = client.delete(apps_url(result, north, "dms"))

        assert response.status_code == 409
        assert response.json()["code"] == "app_in_use_here"
        assert "1 person" in response.json()["detail"]

    def test_somebody_who_only_sees_the_tree_may_not_switch(self, client):
        result = found()
        north = box(result, "North")
        role = Role.objects.create(
            code="admin.tree_looker",
            name="Tree looker",
            app_id=AppCode.ADMIN,
            level="org",
            summary="Sees the tree.",
            organization_id=result.organization.pk,
        )
        from core.permissions.models import Permission, RolePermission

        RolePermission.objects.create(
            role=role, permission=Permission.objects.get(code="admin.territory.view")
        )
        looker = member(
            result, email="l@acme.test", places=[root(result)], role_code=role.code, app="admin"
        )
        client.force_authenticate(user=looker.user)

        response = client.post(apps_url(result, north), {"app": "crm"}, format="json")
        assert response.status_code == 403
        assert runs(north) == set()

    def test_new_territory_takes_no_apps_until_it_has_a_location(self, client):
        result = found()
        client.force_authenticate(user=result.user)

        response = client.post(
            f"/api/v1/orgs/{result.organization.slug}/admin/territories/",
            {
                "kind": "warehouse",
                "name": "North",
                "code": "NTH",
                "parent_id": None,
                "apps": ["dms"],
            },
            format="json",
        )

        # Since the geography tree (2026-12-22): a new territory has no location,
        # so it starts running nothing -- located first, then switched on.
        assert response.status_code == 409
        assert response.json()["code"] == "territory_has_no_location"
        assert not Territory.objects.filter(name="North").exists()

    def test_another_organisation_s_territory_is_not_found(self, client):
        ours = found()
        theirs = found(
            name="Other Co", email="boss@other.test", code="CODE-OTHER", own_database=False
        )
        their_box = box(theirs, "Theirs")
        client.force_authenticate(user=ours.user)

        assert (
            client.post(apps_url(ours, their_box), {"app": "crm"}, format="json").status_code
            == 404
        )
        assert runs(their_box) == set()


def test_placing_where_an_app_runs_needs_it_switched_on_t3():
    """The same rule from the place side, without the People tab."""
    result = found()
    north = box(result, "North", apps=["crm"])

    with pytest.raises(AppNotRunningHereError):
        member(result, email="a@acme.test", places=[north])
    member(result, email="b@acme.test", places=[north], role_code="crm.member", app="crm")
