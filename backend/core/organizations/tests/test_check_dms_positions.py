"""
`organizations/0031`: the production safeguard of the position chart (step 6,
Q82 -- 2026-11-27). It refuses, never repairs, while a non-owner holds DMS
without a position, or a pending invitation gives DMS without one. The owner
gives those people positions before the deploy.

Run against today's models, like `test_check_before_drop.py`: everything it
reads exists now.
"""

from __future__ import annotations

import importlib

import pytest
from django.apps import apps as django_apps
from django.utils import timezone

from conftest import TEST_TENANT_ALIAS, a_dms_position
from core.accounts.models import User
from core.organizations.models import (
    ActivationCode,
    Invitation,
    Membership,
    MembershipAppAccess,
    Position,
)
from core.organizations.services import grant_app_access, sign_up
from core.permissions.models import AppCode, Role

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

CHECK = importlib.import_module(
    "core.organizations.migrations.0031_check_every_dms_person_has_a_position"
)


def found(code="CODE-APEX", name="Apex Motors", email="owner@apex.test"):
    ActivationCode.objects.create(code=code)
    return sign_up(
        activation_code=code, organization_name=name, email=email, password="pw-long-enough-1"
    )


def holding_dms(result, email, position=None) -> Membership:
    user = User.objects.create_user(email=email, password="x")
    membership = Membership.objects.create(user=user, organization=result.organization)
    grant_app_access(
        membership=membership,
        app=AppCode.DMS,
        role=Role.objects.get(code="dms.manager"),
        territories=[],
        position=position,
    )
    return membership


def pending_dms(result, email, position=None) -> Invitation:
    invitation = Invitation.objects.create(
        organization=result.organization,
        email=email,
        token=f"token-{email}",
        expires_at=timezone.now() + timezone.timedelta(days=7),
    )
    invitation.app_grants.create(
        app_id=AppCode.DMS, role=Role.objects.get(code="dms.manager"), position=position
    )
    return invitation


def run() -> None:
    CHECK.check(django_apps, None)


def test_everybody_placed_on_the_chart_passes():
    result = found()
    position = Position.objects.get(pk=a_dms_position(result.organization))
    holding_dms(result, "ravi@apex.test", position)
    pending_dms(result, "kiran@apex.test", position)

    run()


def test_the_owner_needs_none():
    """The owner holds the Owner position by rule: their own DMS grant carries none."""
    found()
    assert not MembershipAppAccess.objects.filter(
        membership__is_owner=True, position__isnull=False
    ).exists()

    run()


def test_somebody_without_one_stops_it_and_is_named():
    result = found()
    holding_dms(result, "ravi@apex.test")

    with pytest.raises(RuntimeError) as refused:
        run()

    message = str(refused.value)
    assert "ravi@apex.test (apex-motors)" in message
    assert "Nothing has been changed" in message


def test_a_pending_invitation_without_one_stops_it_too():
    result = found()
    pending_dms(result, "kiran@apex.test")

    with pytest.raises(RuntimeError) as refused:
        run()

    assert "kiran@apex.test (apex-motors)" in str(refused.value)
    assert "Pending invitations:" in str(refused.value)


def test_an_accepted_invitation_is_not_looked_at():
    """Accepted, it became a grant -- that is what is checked."""
    result = found()
    invitation = pending_dms(result, "kiran@apex.test")
    invitation.accepted_at = timezone.now()
    invitation.save(update_fields=["accepted_at"])

    run()


def test_other_apps_are_not_its_business():
    result = found()
    user = User.objects.create_user(email="cr@apex.test", password="x")
    membership = Membership.objects.create(user=user, organization=result.organization)
    MembershipAppAccess.objects.create(membership=membership, app_id=AppCode.CRM)

    run()
