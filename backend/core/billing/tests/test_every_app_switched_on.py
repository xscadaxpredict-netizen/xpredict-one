"""
`billing/0004`: organizations that signed up while sign-up gave them DMS alone
get the other apps (the owner, 2026-12-26).

The function is called directly with today's models: with no organization in a
fresh test database, running the migration would prove nothing.
"""

from __future__ import annotations

from importlib import import_module

import pytest
from django.apps import apps

from core.billing.models import AppSubscription, SubscriptionStatus
from core.organizations.models import ActivationCode
from core.organizations.services import DEFAULT_SUBSCRIBED_APPS, sign_up
from core.permissions.models import AppCode

pytestmark = pytest.mark.django_db

migration = import_module("core.billing.migrations.0004_every_app_for_every_organization")


def found(code: str, *subscribed: str):
    ActivationCode.objects.create(code=code)
    return sign_up(
        activation_code=code,
        organization_name=f"Company {code}",
        email=f"owner@{code.lower()}.test",
        password="correct horse battery staple",
        subscribed_apps=subscribed,
    ).organization


def statuses(organization) -> dict[str, str]:
    return dict(
        AppSubscription.objects.filter(organization=organization).values_list("app_id", "status")
    )


def test_an_organization_with_dms_alone_gets_the_rest():
    organization = found("OLD", AppCode.DMS)

    migration.switch_on(apps, None)

    assert statuses(organization) == dict.fromkeys(
        DEFAULT_SUBSCRIBED_APPS, SubscriptionStatus.ACTIVE
    )


def test_a_cancelled_app_stays_cancelled():
    organization = found("CANCELLED", AppCode.DMS, AppCode.HR)
    AppSubscription.objects.filter(organization=organization, app_id=AppCode.HR).update(
        status=SubscriptionStatus.CANCELLED
    )

    migration.switch_on(apps, None)

    assert statuses(organization)[AppCode.HR] == SubscriptionStatus.CANCELLED


def test_running_it_again_changes_nothing():
    organization = found("TWICE", AppCode.DMS)
    migration.switch_on(apps, None)
    first = statuses(organization)

    migration.switch_on(apps, None)

    assert statuses(organization) == first
