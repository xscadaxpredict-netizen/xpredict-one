"""
Test configuration shared by the whole suite.

ONE PRE-DECLARED TENANT DATABASE, and it exists because Django's test isolation
and database-per-tenant (C1) are in direct conflict.

In production a tenant connection is registered at runtime, from the
`Organization` row (C46) --- `settings.DATABASES` never names it. Django's test
guards refuse exactly that: `SimpleTestCase` patches connection creation and
raises `DatabaseOperationForbidden` for any alias not in the test's `databases`
set, which is computed once at setup. `databases="__all__"` does not help, since
that resolves to the aliases present at setup too. A runtime alias therefore
cannot be reached from a test at all.

So the suite declares one, here, before any test class is built. Provisioning
tests point an organization's `db_name` at it and then do the real thing:
`CREATE DATABASE`, `migrate`, and read the tables back. The only realism given
up is that the name is fixed instead of derived per tenant --- and
`test_tenancy.py` covers the derivation separately, where no connection is
needed.

`TEST.NAME` is set explicitly so Django does not prefix it with `test_`. Both
names have to match: our code creates the database from `Organization.db_name`
while Django connects through the alias, and if those disagree the test creates
one database and queries another. The name still matches the `xpredict\\_%`
grant pattern, or MySQL would refuse to create it.
"""

from __future__ import annotations

import copy

import pytest
from django.conf import settings

TEST_TENANT_ALIAS = "xpredict_test_tenant"


def _declare_test_tenant_database() -> None:
    if TEST_TENANT_ALIAS in settings.DATABASES:
        return

    config = copy.deepcopy(settings.DATABASES["default"])
    config["NAME"] = TEST_TENANT_ALIAS
    # EVERY KEY, not just NAME. Django fills these in itself for aliases that
    # come from settings, but it does so once, and an alias added here after
    # that has to arrive complete -- a partial dict fails later with
    # `KeyError: 'MIRROR'` from deep inside the test runner, which does not
    # look like a missing default.
    config["TEST"] = {
        "NAME": TEST_TENANT_ALIAS,
        "CHARSET": "utf8mb4",
        "COLLATION": "utf8mb4_0900_ai_ci",
        # MIGRATE FALSE, so the test runner creates this database and puts
        # NOTHING in it.
        #
        # `create_test_db` runs a BARE `migrate` on every declared alias at
        # session setup. On a tenant alias that walks every app, lets the
        # router veto each operation, and still records all 39 control-plane
        # migrations as applied — so the test tenant database arrived
        # pre-polluted with exactly the bookkeeping that
        # `tenant_migration_targets()` exists to prevent, and no change to the
        # product could stop it.
        #
        # It cost real time: a test asserting "no control-plane app is recorded
        # here" passed only because an earlier test happened to drop the
        # database first, and would have started failing — pointing at the
        # product — the moment any tenant app gained a migration.
        #
        # False is also the truthful setting. In production a tenant database
        # is created empty and `provision_tenant` is the only thing that ever
        # migrates it. Now the tests work the same way.
        "MIGRATE": False,
        "MIRROR": None,
        "DEPENDENCIES": [],
    }
    settings.DATABASES[TEST_TENANT_ALIAS] = config


# At import rather than in `pytest_configure`: this module is imported during
# collection, after pytest-django has configured settings and before any test
# class is constructed, which is the window the allowlist is built in.
_declare_test_tenant_database()


# A test GSTIN with a valid check digit: a dealer needs one (Territory Management).
TEST_GSTIN = "27AAPFU0939F1ZV"


def add_dealer(*, organization, name, parent_id=None, gstin=TEST_GSTIN, **details):
    """
    A dealership in DMS's tree, for tests. `create_dealer()` went with the
    Admin panel's Dealers screen (2026-11-25); this is Territory Management's
    `add_territory()` with the kind filled in and a valid GSTIN by default --
    and a CODE, made from the name (2026-11-26: numbers carry it, and a
    territory without one cannot have records numbered).
    """
    from core.organizations.services import add_territory

    details.setdefault("code", code_for(name))
    return add_territory(
        organization=organization,
        kind="dealer",
        name=name,
        parent_id=parent_id,
        gstin=gstin,
        **details,
    )


def a_dms_position(organization, name="Sales Executive"):
    """
    A position on the organisation's chart, for a test that gives somebody an
    app: every flow that gives one needs a position, the Admin panel apart
    (position chart step 5, 2026-11-27; every app since 2026-12-17). The name
    says DMS because DMS was the only app with a chart. The same name gives
    the same position. Its id, as a form sends it.
    """
    from core.organizations.models import Position

    existing = Position.objects.of(organization).filter(name=name).first()
    if existing:
        return str(existing.pk)
    from core.organizations.services import add_position

    return str(add_position(organization=organization, name=name).pk)


def kind_under(parent):
    """
    The kind a test's territory takes when it names none (no regions since
    2026-12-22): a dealer at the top, a branch under a dealer, a warehouse
    under a branch -- the one kind each place allows that holds the most.
    """
    from core.organizations.models import TerritoryKind

    if parent is None or parent.kind == TerritoryKind.ORGANISATION:
        return TerritoryKind.DEALER
    if parent.kind == TerritoryKind.DEALER:
        return TerritoryKind.BRANCH
    return TerritoryKind.WAREHOUSE


def an_app(organization, app="dms", role="dms.admin", can_see=()):
    """
    One app as a territory's Assign users gives it (the owner, 2026-12-22:
    placing somebody GIVES them apps): `{app, role, position, can_see}`, the
    position from `a_dms_position()` (every app but the Admin panel takes one).
    `can_see` as ids or territories.
    """
    return {
        "app": str(app),
        "role": role,
        "position": a_dms_position(organization),
        "can_see": [str(getattr(t, "pk", t)) for t in can_see],
    }


def joined(organization, email):
    """Somebody who has joined and holds nothing -- placing gives them apps."""
    from core.accounts.models import User
    from core.organizations.models import Membership

    user = User.objects.create_user(email=email, password=None)
    return Membership.objects.create(user=user, organization=organization)


def subscribe(organization, *apps):
    """The organisation buys these apps too -- sign-up subscribes DMS alone."""
    from core.billing.models import AppSubscription, SubscriptionStatus

    for app in apps:
        AppSubscription.objects.update_or_create(
            organization=organization, app_id=app, defaults={"status": SubscriptionStatus.ACTIVE}
        )


def run_app_at(app, *places):
    """
    `app` runs at these territories and at everything above them (each one runs
    only its parent's apps) -- where somebody must be placed to hold it there.
    """
    from core.organizations.models import Territory, TerritoryApp

    for place in places:
        for here in Territory.objects.filter(organization=place.organization, is_root=None):
            if place.path.startswith(here.path):
                TerritoryApp.objects.get_or_create(territory=here, app_id=app)


def also_give(membership, app, role=None):
    """
    Somebody who holds DMS is given `app` as well, as its Admin (or `role`), at the same
    territory and position. An app's addresses refuse whoever does not hold it
    (`OrgScopedAPIView._require_app()`, 2026-12-24), and Accounts, Inventory,
    Procurement and E-commerce still read which records a person sees from
    their DMS grant -- so a test using one of them gives both. SMS reads its own.
    """
    from core.organizations.services import grant_app_access
    from core.permissions.models import Role

    subscribe(membership.organization, app)
    dms = membership.grants.get(app_id="dms")
    places = [placed.territory for placed in dms.territories.select_related("territory")]
    run_app_at(app, *places)
    return grant_app_access(
        membership=membership,
        app=app,
        role=role or Role.objects.get(code=f"{app}.admin"),
        territories=places,
        position=dms.position,
    )


def also_in_dms(role_name, *codes):
    """
    Everybody holding SMS's custom role `role_name` also holds a DMS role of that
    name with exactly these permissions added, at the same place and in the same
    position -- for a test about somebody in both apps. Answers the DMS role.
    """
    from core.organizations.models import MembershipAppAccess
    from core.organizations.services import grant_app_access
    from core.permissions.models import Permission, Role, RoleLevel, RolePermission

    in_sms = Role.objects.get(name=role_name, app_id="sms", organization_id__isnull=False)
    role, _ = Role.objects.get_or_create(
        code=in_sms.code.replace("sms.", "dms.", 1),
        defaults={
            "name": role_name,
            "app_id": "dms",
            "level": RoleLevel.UNIT,
            "organization_id": in_sms.organization_id,
        },
    )
    for grant in MembershipAppAccess.objects.filter(app_id="sms", roles__role=in_sms):
        if not grant.membership.grants.filter(app_id="dms").exists():
            grant_app_access(
                membership=grant.membership,
                app="dms",
                role=role,
                territories=[held.territory for held in grant.territories.all()],
                position=grant.position,
            )
    for code in codes:
        RolePermission.objects.get_or_create(
            role=role, permission=Permission.objects.get(code=code)
        )
    return role


def a_customer(territory_id, name=None):
    """
    A customer at a territory, for a test that builds an enquiry by hand: every
    enquiry is for a customer (`dms_sales/0021`, 2026-11-27). Named uniquely
    unless told (one name per territory), and made through `all_territories`
    so the test's own territory scope decides what the ENQUIRY may do, not this.
    Call it inside the tenant database.
    """
    import uuid

    from products.shared.models import Customer

    return Customer.all_territories.create(
        territory_id=territory_id, name=name or f"Customer {uuid.uuid4().hex[:8]}"
    )


def code_for(name: str) -> str:
    """A territory code from a test territory's name: "Delhi Motors" -> DELHIMOTOR."""
    return "".join(ch for ch in name.upper() if ch.isalnum())[:10] or "TEST"


@pytest.fixture(autouse=True)
def made_in_dms():
    """
    A TEST THAT CALLS A SERVICE ITSELF, with no request to say which app it is in, is in DMS, where
    these tests began (2026-12-24, `products/shared/source.py`). One about another app says so:
    `with app_scope("accounts"):`. A request through the client decides for itself, by its address.
    """
    from shared.base_models import app_scope

    with app_scope("dms"):
        yield


@pytest.fixture(autouse=True)
def private_media(settings, tmp_path):
    """
    PRIVATE FILES (service reports' signatures and photos, Q48) land in a
    throwaway folder for every test -- never the real `private_media/`.
    """
    settings.PRIVATE_MEDIA_ROOT = tmp_path / "private"


# ---------------------------------------------------------------------------
# THE EIGHT OLD BUILT-IN DMS ROLES, AS TEST-ONLY ROWS (2026-12-17).
# `permissions/0050` deleted them from every real database: DMS ships DMS
# Owner and DMS Admin. Hundreds of tests build people with PARTIAL permissions
# (a manager, a sales representative...) to test refusals, scopes and the
# people test, rules that do not depend on which roles ship -- so every test
# that touches the database finds the eight again, made on demand with the
# permissions they held the day they went (`tests/legacy_dms_roles.py`).
# PRODUCTION HAS NO SUCH ROWS. Tests about the built-ins themselves read
# `catalogue.ROLES` or name `dms.owner` / `dms.admin`.
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def legacy_dms_roles(request):
    uses_db = request.node.get_closest_marker("django_db") is not None or bool(
        {"db", "transactional_db"} & set(request.fixturenames)
    )
    if not uses_db:
        return
    request.getfixturevalue("_django_db_helper")

    from core.permissions.models import Permission, Role, RolePermission
    from tests.legacy_dms_roles import LEGACY_DMS_ROLES, RETARGETED

    if Role.objects.filter(code__in=LEGACY_DMS_ROLES).count() == len(LEGACY_DMS_ROLES):
        return
    # EVERY APP'S PERMISSIONS, not DMS's alone: System administrator also held
    # the Admin panel's `admin.user.*` (a dealer admin, C40).
    by_code = {p.code: p for p in Permission.objects.all()}
    for code, (name, level, order, summary, codes) in LEGACY_DMS_ROLES.items():
        role, _ = Role.objects.get_or_create(
            code=code,
            app_id="dms",
            defaults={
                "name": name,
                "level": level,
                "display_order": order,
                "summary": summary,
                "organization_id": None,
            },
        )
        wanted = {code for c in codes for code in RETARGETED.get(c, [c])}
        RolePermission.objects.bulk_create(
            [RolePermission(role=role, permission=by_code[c]) for c in wanted if c in by_code],
            ignore_conflicts=True,
        )


# ---------------------------------------------------------------------------
# EVERY TERRITORY A TEST BUILDS RUNS DMS, as every territory did before T3
# (apps per territory, 2026-12-14) -- `organizations/0035` switched DMS on at
# all of them. Hundreds of tests build a dealer and place DMS people there;
# this keeps them saying what they always said. PRODUCTION HAS NO SUCH HOOK:
# a new territory runs only what is switched on. T3's own tests ask for
# `territories_run_nothing` and switch apps on themselves.
# ---------------------------------------------------------------------------

_AUTO_DMS = {"on": True}


def _new_territory_runs_dms(sender, instance, created, raw=False, **kwargs):
    if not created or raw or instance.is_root or not _AUTO_DMS["on"]:
        return
    from core.organizations.models import TerritoryApp

    TerritoryApp.objects.get_or_create(territory=instance, app_id="dms")


@pytest.fixture(autouse=True)
def territories_run_dms():
    from django.db.models.signals import post_save

    from core.organizations.models import Territory

    post_save.connect(_new_territory_runs_dms, sender=Territory, dispatch_uid="tests-auto-dms")
    _AUTO_DMS["on"] = True
    yield
    post_save.disconnect(sender=Territory, dispatch_uid="tests-auto-dms")


# ---------------------------------------------------------------------------
# EVERY TERRITORY A TEST BUILDS HAS A LOCATION, for the same reason as above:
# since the geography tree (the owner, 2026-12-22) a territory with no location
# takes no apps and no people, and hundreds of tests build a dealer and place
# somebody there. Each organisation's test territories sit at one location,
# "Test Location". PRODUCTION HAS NO SUCH HOOK: a territory is assigned its
# location in Geography. The geography tests ask for `territories_unlocated`.
# ---------------------------------------------------------------------------

_AUTO_LOCATION = {"on": True}


def _new_territory_has_a_location(sender, instance, created, raw=False, **kwargs):
    if not created or raw or instance.is_root or not _AUTO_LOCATION["on"]:
        return
    if instance.location_id is not None:
        return
    from core.organizations.models import Location, Territory

    root = Location.objects.root_for(instance.organization)
    location = Location.objects.of(instance.organization).filter(name="Test Location").first()
    if location is None:
        location = Location.objects.add_child(
            root, {"organization": instance.organization, "name": "Test Location"}
        )
    Territory.objects.filter(pk=instance.pk).update(location=location)
    instance.location_id = location.pk


@pytest.fixture(autouse=True)
def territories_have_a_location():
    from django.db.models.signals import post_save

    from core.organizations.models import Territory

    post_save.connect(
        _new_territory_has_a_location, sender=Territory, dispatch_uid="tests-auto-location"
    )
    _AUTO_LOCATION["on"] = True
    yield
    post_save.disconnect(sender=Territory, dispatch_uid="tests-auto-location")


@pytest.fixture
def territories_unlocated():
    """A territory built in this test has no location until the test assigns one."""
    _AUTO_LOCATION["on"] = False
    yield
    _AUTO_LOCATION["on"] = True


@pytest.fixture
def territories_run_nothing():
    """A territory built in this test runs no app until the test switches one on."""
    _AUTO_DMS["on"] = False
    yield
    _AUTO_DMS["on"] = True


# ---------------------------------------------------------------------------
# A PLACE STILL COVERS EVERYTHING BELOW IT IN THE TESTS WRITTEN BEFORE T4, as it
# did in production until `organizations/0036` (which ticked everything below
# each place at switch-over). Hundreds of tests place somebody at a region and
# expect its dealers' records; this keeps them saying what they always said by
# TICKING what is below a place, wherever the app runs -- when the place is
# made, and when a territory is added under it or the app is switched on there.
# PRODUCTION HAS NO SUCH HOOK: ticks are exact and chosen. T4's own tests ask
# for `exact_sight`.
# ---------------------------------------------------------------------------

_AUTO_SIGHT = {"on": True}


def _tick(grant, territory) -> None:
    from core.organizations.models import MembershipAppViewTerritory, TerritoryApp

    if territory.is_root:
        return
    if not TerritoryApp.objects.filter(territory=territory, app_id=grant.app_id).exists():
        return
    if grant.territories.filter(territory=territory).exists():
        return
    MembershipAppViewTerritory.objects.get_or_create(app_access=grant, territory=territory)


def _place_sees_below(sender, instance, created, raw=False, **kwargs):
    if not created or raw or not _AUTO_SIGHT["on"]:
        return
    from core.organizations.models import Territory

    place = instance.territory
    for territory in Territory.objects.filter(
        organization_id=place.organization_id, path__startswith=place.path
    ).exclude(pk=place.pk):
        _tick(instance.app_access, territory)


def _seen_from_above(territory, app=None) -> None:
    from core.organizations.models import MembershipAppTerritory, Territory

    above = [
        territory.path[:end]
        for end in range(Territory.steplen, len(territory.path), Territory.steplen)
    ]
    placements = MembershipAppTerritory.objects.filter(
        territory__organization_id=territory.organization_id, territory__path__in=above
    ).select_related("app_access")
    if app is not None:
        placements = placements.filter(app_access__app_id=app)
    for placement in placements:
        _tick(placement.app_access, territory)


def _new_territory_seen_from_above(sender, instance, created, raw=False, **kwargs):
    if created and not raw and _AUTO_SIGHT["on"] and not instance.is_root:
        _seen_from_above(instance)


def _new_app_seen_from_above(sender, instance, created, raw=False, **kwargs):
    if created and not raw and _AUTO_SIGHT["on"]:
        _seen_from_above(instance.territory, instance.app_id)


@pytest.fixture(autouse=True)
def places_see_below(territories_run_dms):
    from django.db.models.signals import post_save

    from core.organizations.models import MembershipAppTerritory, Territory, TerritoryApp

    post_save.connect(
        _place_sees_below, sender=MembershipAppTerritory, dispatch_uid="tests-sight-place"
    )
    post_save.connect(
        _new_territory_seen_from_above, sender=Territory, dispatch_uid="tests-sight-territory"
    )
    post_save.connect(_new_app_seen_from_above, sender=TerritoryApp, dispatch_uid="tests-sight-app")
    _AUTO_SIGHT["on"] = True
    yield
    post_save.disconnect(sender=MembershipAppTerritory, dispatch_uid="tests-sight-place")
    post_save.disconnect(sender=Territory, dispatch_uid="tests-sight-territory")
    post_save.disconnect(sender=TerritoryApp, dispatch_uid="tests-sight-app")


@pytest.fixture
def exact_sight():
    """A person in this test sees exactly their places and their ticks (T4)."""
    _AUTO_SIGHT["on"] = False
    yield
    _AUTO_SIGHT["on"] = True
